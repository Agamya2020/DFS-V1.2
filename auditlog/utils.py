"""Case events are sealed at write time. Keep the signing secret stable."""
import hmac
import json

from django.conf import settings
from django.db import transaction
from django.utils.crypto import salted_hmac

from .models import AuditLogEntry


def seal(previous, payload):
    data = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return salted_hmac("dfs.custody.v1", previous + data, secret=settings.SECRET_KEY,
                       algorithm="sha256").hexdigest()


def check_chain(case):
    previous = ""
    events = []
    for row in case.ledger.order_by("pk"):
        if (row.previous != previous or row.payload.get("case") != case.pk
                or not hmac.compare_digest(row.signature, seal(previous, row.payload))):
            return False, events
        previous = row.signature
        events.append(dict(row.payload, signature=previous))
    return previous == case.custody_head, events


@transaction.atomic
def log_action(request, action: str, detail: str = "", case=None):
    user = getattr(request, "user", None)
    authenticated = bool(user and user.is_authenticated)
    entry = AuditLogEntry.objects.create(
        user=user if authenticated else None,
        username_snapshot=user.get_username() if authenticated else "anonymous",
        action=action, detail=detail, case=case,
        ip_address=request.META.get("REMOTE_ADDR"), path=request.path[:300])
    if case is None:
        return
    from cases.models import Case, Custody
    current = Case.objects.select_for_update().get(pk=case.pk)
    payload = dict(case=case.pk, number=case.case_number, actor=entry.username_snapshot,
                   user=entry.user_id, action=action, detail=detail, at=entry.timestamp.isoformat(),
                   path=entry.path, audit=entry.pk)
    if (current.review in ("approved", "pending") and
            (action in ("case.assign","case.update","case.status_change","workspace.note","workspace.label","workspace.team",
                        "workspace.restrict","recovery.carve","recovery.dns_local","recovery.dns_lookup",
                        "recovery.dns_clear_lookups") or action.startswith(("evidence.upload","evidence.delete","evidence.reparse")))):
        Case.objects.filter(pk=case.pk).update(review="draft")
        case.review = "draft"
    previous = current.custody_head
    signature = seal(previous, payload)
    Custody.objects.create(case=case, payload=payload, previous=previous, signature=signature)
    Case.objects.filter(pk=case.pk).update(custody_head=signature)
    case.custody_head = signature
