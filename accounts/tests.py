from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from billing.models import Organization, Plan
from cases.models import Case
from evidence.models import EvidenceItem

User = get_user_model()
GOOD_PW = "Str0ng-Pass-9271"


def make_admin(name="boss"):
    user = User.objects.create_user(name, f"{name}@x.test", GOOD_PW)
    plan, _ = Plan.objects.get_or_create(key=Plan.Key.ENTERPRISE, defaults={"name": "Enterprise", "feature_data_recovery": True})
    org = Organization.objects.create(name="Acme", owner=user, plan=plan)
    p = user.profile
    p.org, p.is_org_owner, p.role, p.organization = org, True, "admin", "Acme"
    p.save()
    return user


class AdminOnlyAccountsTests(TestCase):
    def test_signup_closed_once_accounts_exist(self):
        make_admin()
        r = APIClient().post("/api/accounts/signup/", {
            "username": "x", "email": "x@x.test", "password1": GOOD_PW, "password2": GOOD_PW,
            "organization": "O"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_first_run_signup_is_closed(self):
        r = APIClient().post("/api/accounts/signup/", {
            "username": "first", "email": "f@x.test", "password1": GOOD_PW, "password2": GOOD_PW,
            "organization": "O", "role": "viewer"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertFalse(User.objects.exists())

    def test_admin_creates_examiner_in_same_org(self):
        boss = make_admin()
        c = APIClient(); c.force_authenticate(boss)
        r = c.post("/api/accounts/users/", {
            "username": "newbie", "email": "n@x.test", "password1": GOOD_PW, "password2": GOOD_PW,
            "role": "admin", "first_name": "New", "last_name": "Bie"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        n = User.objects.get(username="newbie").profile
        self.assertEqual(n.role, "examiner")
        self.assertEqual(n.org_id, boss.profile.org_id)
        self.assertFalse(n.is_org_owner)
        self.assertEqual(len(c.get("/api/accounts/users/").json()["results"]), 2)

    def test_legacy_non_admin_cannot_create(self):
        boss = make_admin()
        legacy = User.objects.create_user("exam", "e@x.test", GOOD_PW)
        p = legacy.profile; p.role, p.org = "examiner", boss.profile.org; p.save()
        c = APIClient(); c.force_authenticate(legacy)
        r = c.post("/api/accounts/users/", {"username": "z", "email": "z@x.test",
                   "password1": GOOD_PW, "password2": GOOD_PW}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_assign_case(self):
        boss = make_admin()
        other = User.objects.create_user("o", "o@x.test", GOOD_PW)
        op = other.profile; op.org, op.role = boss.profile.org, "admin"; op.save()
        outsider = make_admin("outsider")
        case = Case.objects.create(name="C", investigator=boss, organization=boss.profile.org)
        c = APIClient(); c.force_authenticate(boss)
        r = c.post(f"/api/cases/{case.id}/assign/", {"user_id": other.id}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        case.refresh_from_db(); self.assertEqual(case.investigator_id, other.id)
        r = c.post(f"/api/cases/{case.id}/assign/", {"user_id": outsider.id}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_dashboard_sections(self):
        boss = make_admin()
        case = Case.objects.create(name="C", investigator=boss, organization=boss.profile.org)
        EvidenceItem.objects.create(case=case, evidence_type="chromium_history", original_filename="History",
                                    stored_path="", uploaded_by=boss, note="Auto-detected: Chrome (Default)")
        EvidenceItem.objects.create(case=case, evidence_type="firefox_history", original_filename="places.sqlite",
                                    stored_path="", uploaded_by=boss)
        item = EvidenceItem.objects.create(case=case, evidence_type="chromium_history", original_filename="History",
                                           stored_path="", uploaded_by=boss, note="Auto-detected: Vivaldi (Default)")
        c = APIClient(); c.force_authenticate(boss)
        cov = c.get("/api/dashboard/browser-coverage/").json()
        got = {b["name"]: b["collected"] for b in cov["browsers"]}
        self.assertTrue(got["Chrome"]); self.assertTrue(got["Firefox"]); self.assertFalse(got["Edge"])
        self.assertTrue(got["Other"])
        self.assertEqual(cov["collected_count"], 3)
        rec = c.get("/api/dashboard/recovery-overview/").json()
        self.assertEqual(rec["recent_files"][0]["id"], item.id)
        self.assertEqual(rec["eligible_files"], 3)
        self.assertEqual(rec["files_not_scanned"], 3)

    def test_recent_activity(self):
        from datetime import timedelta
        from django.test import RequestFactory
        from django.utils import timezone
        from recovery.api import deleted_qs
        from recovery.models import RecoveredRecord, RecoveryRun

        boss = make_admin()
        case = Case.objects.create(name="C", investigator=boss, organization=boss.profile.org)
        item = EvidenceItem.objects.create(case=case, evidence_type="chromium_history", original_filename="History",
                                           stored_path="", uploaded_by=boss)
        run = RecoveryRun.objects.create(case=case, evidence=item)
        now = timezone.now()
        for t in (now, None, now - timedelta(days=8), now + timedelta(days=1)):
            RecoveredRecord.objects.create(evidence=item, run=run, event_time=t)
        qs, _ = deleted_qs(RequestFactory().get("/", {"days": "7"}), case)
        self.assertEqual(qs.get().event_time, now)
