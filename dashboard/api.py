from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from auditlog.models import AuditLogEntry
from billing.access import limit_status, org_of
from cases.models import Case
from cases.serializers import CaseListSerializer
from core.permissions import visible_cases_qs, visible_activity


def visible_items(user, cases):
    items = EvidenceItem.objects.filter(case__in=cases)
    return items if user.profile.is_admin_role else items.filter(restricted=False)
from evidence.models import EvidenceItem


class DashboardStatsAPI(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        cases_qs = visible_cases_qs(request.user, Case.objects.all())
        org = org_of(request.user)

        stats = {
            "total_cases": cases_qs.count(),
            "open_cases": cases_qs.filter(status=Case.Status.OPEN).count(),
            "closed_cases": cases_qs.filter(status=Case.Status.CLOSED).count(),
            "total_evidence": visible_items(request.user, cases_qs).count(),
            "parsed_evidence": visible_items(request.user, cases_qs).filter(status=EvidenceItem.Status.PARSED).count(),
        }

        type_breakdown = list(
            visible_items(request.user, cases_qs)
            .values("evidence_type").annotate(n=Count("id")).order_by("-n")
        )

        recent_cases = cases_qs.select_related("investigator").order_by("-updated_at")[:6]

        org_entries = AuditLogEntry.objects.filter(
            visible_activity(request.user)
        )
        profile = request.user.profile
        if profile.is_admin_role or profile.is_viewer_role:
            recent_activity_qs = org_entries.select_related("user", "case").order_by("-timestamp")[:12]
        else:
            recent_activity_qs = org_entries.filter(user=request.user).select_related("case").order_by("-timestamp")[:12]

        week_ago = timezone.now() - timedelta(days=7)
        activity_filter = {} if (profile.is_admin_role or profile.is_viewer_role) else {"user": request.user}
        activity_last_week = org_entries.filter(timestamp__gte=week_ago, **activity_filter).count()

        from auditlog.serializers import AuditLogEntrySerializer

        return Response({
            "stats": stats,
            "type_breakdown": type_breakdown,
            "recent_cases": CaseListSerializer(recent_cases, many=True).data,
            "recent_activity": AuditLogEntrySerializer(recent_activity_qs, many=True).data,
            "activity_last_week": activity_last_week,
            "case_usage": limit_status(org, "cases"),
        })


# ---------------------------------------------------------------------------
# Browser coverage
# ---------------------------------------------------------------------------
KNOWN_BROWSERS = ["Chrome", "Edge", "Brave", "Opera", "Firefox", "Safari"]


def _browser_of(item):
    """Best-effort browser name for one evidence item: the local scan records
    it in the note ("Auto-detected: Chrome (Default)"); otherwise the file
    type tells us the family (Firefox / Safari are unambiguous, Chromium
    files could be any Chromium browser)."""
    note = item["note"] or ""
    if note.startswith("Auto-detected: ") and " (" in note:
        name = note.removeprefix("Auto-detected: ").split(" (", 1)[0]
        return name if name in KNOWN_BROWSERS else "Other"
    etype = item["evidence_type"]
    if etype.startswith("firefox_"):
        return "Firefox"
    if etype.startswith("safari_"):
        return "Safari"
    if etype.startswith("chromium_"):
        return "Chromium (browser not identified)"
    return None


class BrowserCoverageAPI(APIView):
    """GET /api/dashboard/browser-coverage/ -- which browsers the collected
    evidence came from, and (on a local desktop deployment with local scan
    enabled) which browsers are installed on this computer but have not been
    collected yet. Existence-only check; no file contents are read."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from django.conf import settings

        cases_qs = visible_cases_qs(request.user, Case.objects.all())
        items = visible_items(request.user, cases_qs).values("evidence_type", "note", "case_id")

        unidentified_count = 0
        per_browser = {}
        for it in items:
            b = _browser_of(it)
            if not b:
                continue
            if b == "Chromium (browser not identified)":
                unidentified_count += 1
                b = "Other"
            d = per_browser.setdefault(b, {"files": 0, "cases": set()})
            d["files"] += 1
            d["cases"].add(it["case_id"])

        local_scan = bool(getattr(settings, "ENABLE_LOCAL_BROWSER_SCAN", False))
        installed = None
        if local_scan:
            from core.browser_detect import detect_all
            installed = {}
            for prof in detect_all():
                name = prof.browser if prof.browser in KNOWN_BROWSERS else "Other"
                installed[name] = installed.get(name, 0) + 1

        browsers = []
        for name in [*KNOWN_BROWSERS, "Other"]:
            d = per_browser.get(name)
            browsers.append({
                "name": name,
                "collected": bool(d),
                "files": d["files"] if d else 0,
                "cases": len(d["cases"]) if d else 0,
                "installed": (name in installed) if installed is not None else None,
                "profiles": installed.get(name, 0) if installed is not None else None,
            })

        collected = [b["name"] for b in browsers if b["collected"]]
        pending = [b["name"] for b in browsers if b["installed"] and not b["collected"]]
        return Response({
            "browsers": browsers,
            "collected_count": len(collected),
            "total_known": len(browsers),
            "local_scan_enabled": local_scan,
            "installed_count": sum(1 for b in browsers if b["installed"]) if installed is not None else None,
            "pending": pending,
            "unidentified_chromium_files": unidentified_count,
        })


# ---------------------------------------------------------------------------
# Deleted-history recovery overview
# ---------------------------------------------------------------------------
class RecoveryOverviewAPI(APIView):
    """GET /api/dashboard/recovery-overview/ -- how much deleted browser data
    has been recovered across the caller's cases, and which evidence files
    are eligible for a recovery run but haven't had one yet."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from billing.access import has_feature, is_org_read_only
        from recovery.models import RecoveredRecord, RecoveryRun
        from recovery.services import CARVABLE_TYPES

        org = org_of(request.user)
        cases_qs = visible_cases_qs(request.user, Case.objects.all())
        items = visible_items(request.user, cases_qs)
        records = RecoveredRecord.objects.filter(evidence__in=items)

        by_kind = {r["kind"]: r["n"] for r in records.values("kind").annotate(n=Count("id"))}
        by_conf = {r["confidence"]: r["n"] for r in records.values("confidence").annotate(n=Count("id"))}

        eligible = items.filter(evidence_type__in=CARVABLE_TYPES)
        run_ids = set(RecoveryRun.objects.filter(evidence__in=items).values_list("evidence_id", flat=True))
        not_run = eligible.exclude(id__in=run_ids).select_related("case").order_by("-uploaded_at")[:5]

        cases_with = list(
            records.values("evidence__case_id", "evidence__case__case_number", "evidence__case__name")
            .annotate(n=Count("id")).order_by("-n")[:5]
        )

        return Response({
            "feature_enabled": has_feature(org, "feature_data_recovery"),
            "read_only_plan": is_org_read_only(org),
            "total_recovered": records.count(),
            "history_recovered": by_kind.get("history", 0),
            "by_kind": by_kind,
            "by_confidence": by_conf,
            "eligible_files": eligible.count(),
            "files_not_scanned": eligible.exclude(id__in=run_ids).count(),
            "top_cases": [
                {"id": c["evidence__case_id"], "case_number": c["evidence__case__case_number"],
                 "name": c["evidence__case__name"], "records": c["n"]} for c in cases_with
            ],
            "recent_files": [
                {"id": e.id, "filename": e.original_filename, "case_id": e.case_id,
                 "case_number": e.case.case_number, "case_name": e.case.name,
                 "uploaded_at": e.uploaded_at, "scanned": e.id in run_ids}
                for e in eligible.select_related("case").order_by("-uploaded_at", "-id")[:20]
            ],
            "next_to_scan": [
                {"evidence_id": e.id, "filename": e.original_filename, "case_id": e.case_id,
                 "case_number": e.case.case_number} for e in not_run
            ],
        })
