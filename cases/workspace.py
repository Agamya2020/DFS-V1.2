"""Case-specific tools. Shared exports require clearance for every item."""
import json
from pathlib import Path

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import permissions
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from auditlog.utils import check_chain, log_action
from billing.access import has_feature, is_org_read_only
from core.permissions import (allowed_items, can_edit_case, has_restrictions, require_complete,
                              require_edit, require_view)
from core.utils import sha256_of_file
from .analysis import investigate
from .models import Case, Observation


def verify(item):
    if not item.stored_path:
        return {"status": "No original (demo)", "hashes": {}}
    hashes = {}
    status = "Verified"
    for suffix in ("", "-wal", "-journal"):
        path = Path(item.stored_path + suffix)
        expected = item.sha256 if suffix == "" else item.companion_hashes.get(suffix)
        if not expected and not path.exists():
            continue
        try:
            digest, size = sha256_of_file(path)
            hashes[suffix or "original"] = digest
            if digest != expected or (not suffix and size != item.size_bytes):
                status = "Mismatch or unregistered companion"
        except OSError:
            status = "Missing or unreadable"
    return dict(status=status, hashes=hashes)


def team(case):
    return get_user_model().objects.filter(profile__org=case.organization, is_active=True)


def text(data, key, limit=200, required=False):
    val = data.get(key, "")
    if not isinstance(val, str) or len(val) > limit or (required and not val.strip()):
        raise ValidationError(f"Invalid {key}. Maximum {limit} characters.")
    return val.strip()


def access(request, pk):
    case = get_object_or_404(Case.objects.select_related("organization__plan"), pk=pk)
    require_view(request.user, case)
    return case


def notes(case, items):
    return case.observations.filter(Q(evidence__isnull=True) | Q(evidence__in=items)).order_by(
        "-created").values("pk", "kind", "text", "tags", "created", "author__username", "reference", "evidence_id")


class Workspace(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        user = request.user
        case = access(request, pk)
        items = allowed_items(user, case)
        mode = request.GET.get("view", "summary")
        if mode == "events":
            result = investigate(case, items, request.GET)
        elif mode == "ledger":
            require_complete(user, case)
            if not has_feature(case.organization, "feature_audit_log"):
                raise PermissionDenied("Audit log access required.")
            log_action(request, 'workspace.view', 'ledger', case=case)
            valid, events = check_chain(case)
            result = dict(valid=valid, head=case.custody_head, events=events[::-1])
        else:
            files, seen = [], {}
            for e in items.order_by("pk"):
                duplicate = seen.setdefault(e.sha256, e.pk) if e.stored_path else e.pk
                files.append(dict(id=e.pk, name=e.original_filename, type=e.get_evidence_type_display(),
                                  hash=e.sha256 if e.stored_path else "", companions=e.companion_hashes,
                                  duplicate=duplicate if duplicate != e.pk else None,
                                  device=e.device_label, profile=e.profile_label, restricted=e.restricted,
                                  note=e.note, status=e.status, warning=e.parse_error))
            admin = user.profile.is_admin_role
            result = dict(name=case.name, number=case.case_number, review=case.review, status=case.status,
                          canReopen=admin and case.status=="archived" and not is_org_read_only(case.organization),
                          admin=admin, edit=can_edit_case(user, case), limited=has_restrictions(user, case),
                          investigator=case.investigator_id, teamOnly=case.team_only,
                          collaborators=list(case.collaborators.values_list("pk", flat=True)) if admin else [],
                          people=list(team(case).values("id","username","profile__role")) if admin else [],
                          notes=list(notes(case, items)), files=files)
        if mode != "ledger":
            log_action(request, "workspace.view", mode[:30], case=case)
        return Response(result, headers={"Cache-Control":"no-store"})

    @transaction.atomic
    def post(self, request, pk):
        case = access(request, pk)
        user, data = request.user, request.data
        if not isinstance(data, dict):
            raise ValidationError("Expected JSON object.")
        action = text(data, "action", required=True)
        admin = user.profile.is_admin_role
        if action == "reopen":
            if not admin or case.status != "archived" or is_org_read_only(case.organization):
                raise PermissionDenied("Only a case administrator on a writable plan can reopen an archive.")
            case.status, case.review, case.closed_at = "open", "draft", None
            case.save(update_fields=["status", "review", "closed_at", "updated_at"])
            log_action(request, "workspace.reopen", text(data,"comment",500), case=case)
            return Response({})
        require_edit(user, case)
        if action in ("team", "restrict", "approve", "return", "archive") and not admin:
            raise PermissionDenied("Organization administrator required.")
        item = None
        if data.get("item") is not None:
            if type(data["item"]) is not int:
                raise ValidationError("Invalid evidence number.")
            item = get_object_or_404(allowed_items(user, case), pk=data["item"])
        if action in ("verify","transfer","label","restrict") and not item:
            raise ValidationError("Choose an evidence file.")
        detail = f"Item {item.pk}" if item else ""
        result = {}
        if action == "verify":
            result = verify(item)
            detail += " " + json.dumps(result)
        elif action == "transfer":
            result = verify(item)
            if result["status"] != "Verified":
                raise ValidationError("Verify the original before recording a transfer.")
            detail += " " + json.dumps(dict(recipient=text(data,"recipient",required=True),
                        purpose=text(data,"purpose",500,True), hashes=result["hashes"]))
        elif action == "note":
            kind = text(data, "kind")
            if kind not in ("note","annotation","bookmark","finding"):
                raise ValidationError("Unknown note type.")
            note = Observation.objects.create(case=case, author=user, evidence=item, kind=kind,
                       text=text(data,"text",4000,True), reference=text(data,"reference"),
                       tags=text(data,"tags",300))
            detail += f" {kind} #{note.pk}"
        elif action == "restrict":
            if not isinstance(data.get("restricted"), bool):
                raise ValidationError("Choose a visibility.")
            item.restricted = data["restricted"]
            item.save(update_fields=["restricted"])
            detail += f" admin only={item.restricted}"
        elif action == "label":
            item.profile_label = text(data,"profile",150)
            item.device_label = text(data,"device",100)
            item.save(update_fields=["device_label","profile_label"])
            detail += f" device={item.device_label}, profile={item.profile_label}"
        elif action == "team":
            ids = data.get("collaborators")
            owner = data.get("investigator")
            if (not isinstance(ids, list) or type(owner) is not int or
                    any(type(i) is not int for i in ids) or not isinstance(data.get("teamOnly"),bool)):
                raise ValidationError("Invalid team.")
            users = team(case)
            if users.filter(pk__in=ids).count() != len(set(ids)):
                raise ValidationError("Every member must be active in this organization.")
            lead = get_object_or_404(users, pk=owner)
            if lead.profile.is_viewer_role:
                raise ValidationError("Choose an examiner or administrator.")
            case.investigator = lead
            case.team_only = data["teamOnly"]
            case.collaborators.set(ids)
            case.save(update_fields=["investigator","team_only","updated_at"])
            detail = f"Investigator {owner}, collaborators {ids}, team only {case.team_only}"
        elif action in ("submit", "approve", "return", "archive"):
            require_complete(user, case)
            required = {"submit":"draft","approve":"pending","return":"pending","archive":"approved"}
            if case.review != required[action]:
                raise ValidationError("Review state changed. Refresh the case.")
            if action == "submit":
                case.submitted_by_id = user.pk
            if action == "approve" and case.submitted_by_id == user.pk:
                raise PermissionDenied("A different administrator must approve.")
            if action == "archive":
                case.status = Case.Status.ARCHIVED
            case.review = {"submit":"pending", "approve":"approved", "return":"draft", "archive":"archived"}[action]
            case.save(update_fields=["review","submitted_by_id","status","updated_at"])
            detail = text(data,"comment",500)
        else:
            raise ValidationError("Unknown action.")
        log_action(request, "workspace." + action, detail, case=case)
        return Response(result)
