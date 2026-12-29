"""Centralised, tiny permission rules for the suite's three roles:
  - admin    : sees and manages every case *within their own organization*
  - examiner : lead or collaborator on assigned cases
  - viewer   : read-only, subject to case and evidence restrictions

All access is additionally scoped to the caller's Organization (tenant) --
role does not grant cross-organization visibility.
"""
from django.conf import settings
from django.core.exceptions import PermissionDenied


def _same_org(user, case) -> bool:
    org_id = getattr(user.profile, "org_id", None)
    return org_id is not None and case.organization_id == org_id


def can_view_case(user, case) -> bool:
    if not user.is_authenticated:
        return False
    if not _same_org(user, case):
        return False
    profile = user.profile
    return (profile.is_admin_role or case.investigator_id == user.id
            or (profile.is_viewer_role and not case.team_only)
            or case.collaborators.filter(pk=user.pk).exists())


def can_edit_case(user, case) -> bool:
    if not user.is_authenticated:
        return False
    if not _same_org(user, case) or case.status == "archived":
        return False
    from billing.access import is_org_read_only
    if is_org_read_only(case.organization):
        return False
    profile = user.profile
    if profile.is_viewer_role:
        return False
    if profile.is_admin_role:
        return True
    return case.investigator_id == user.id or case.collaborators.filter(pk=user.pk).exists()


def can_upload_evidence(user, case) -> bool:
    """Uploads require edit rights by default. Archived cases remain read-only."""
    if not user.is_authenticated or case.status == "archived" or has_restrictions(user, case):
        return False
    if not can_view_case(user, case):
        return False
    from billing.access import is_org_read_only
    if is_org_read_only(case.organization):
        return False
    if getattr(settings, "EVIDENCE_UPLOAD_ALL_ROLES", False):
        return True
    return can_edit_case(user, case)


def require_view(user, case):
    if not can_view_case(user, case):
        raise PermissionDenied("You do not have access to this case.")


def require_edit(user, case):
    if not can_edit_case(user, case):
        raise PermissionDenied("You do not have permission to modify this case.")


def require_upload_evidence(user, case):
    if not can_upload_evidence(user, case):
        raise PermissionDenied("You do not have permission to upload evidence to this case.")


def visible_cases_qs(user, base_qs):
    profile = user.profile
    if not profile.org_id:
        return base_qs.none()
    qs = base_qs.filter(organization_id=profile.org_id)
    if profile.is_admin_role:
        return qs
    from django.db.models import Q
    access = Q(investigator=user) | Q(collaborators=user)
    if profile.is_viewer_role:
        access |= Q(team_only=False)
    return qs.filter(access).distinct()


def allowed_items(user, case):
    items = case.evidence_items.all()
    return items if user.profile.is_admin_role else items.filter(restricted=False)


def has_restrictions(user, case):
    return not user.profile.is_admin_role and case.evidence_items.filter(restricted=True).exists()


def require_complete(user, case):
    require_view(user, case)
    if has_restrictions(user, case):
        raise PermissionDenied("This combined view contains restricted evidence. Use the filtered investigation workspace.")


def visible_activity(user):
    from django.db.models import Q
    from cases.models import Case
    cases = visible_cases_qs(user, Case.objects.all())
    if not user.profile.is_admin_role:
        cases = cases.exclude(evidence_items__restricted=True)
    return Q(case__in=cases) | Q(case__isnull=True, user=user)
