import io
import json
import socket
import sqlite3
import struct
import tempfile
from pathlib import Path

import dpkt
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from billing.models import Organization, Plan
from core.recovery.sqlite_carver import _index_wal, carve_database
from evidence.models import EvidenceItem
from recovery.tests import make_history
from .models import Case
from .analysis import classify


class InvestigationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_plans", verbosity=0)
        User = get_user_model()
        cls.owner = User.objects.create_user("owner")
        cls.org = Organization.objects.create(name="A", owner=cls.owner, plan=Plan.objects.get(key="pro"))
        for name, role in (("owner","admin"), ("reviewer","admin"), ("viewer","viewer"), ("examiner","examiner")):
            user, _ = User.objects.get_or_create(username=name)
            profile = user.profile
            profile.org = cls.org
            profile.role = role
            profile.save()
            setattr(cls, name, user)
        cls.case = Case.objects.create(name="Audit", investigator=cls.owner, organization=cls.org)
        cls.url = f"/api/cases/{cls.case.pk}/workspace/"

    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.folder = Path(root.name)
        settings = override_settings(EVIDENCE_STORAGE_ROOT=self.folder)
        settings.enable()
        self.addCleanup(settings.disable)
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def change(self, action, status=200, **kwargs):
        r = self.client.post(self.url, dict(action=action, **kwargs), format="json")
        self.assertEqual(r.status_code, status, r.content)
        return r.json()

    def upload(self, name="log.jsonl", data=b'{"query":"a.example.org","ts":1700000000}', kind=None):
        payload = dict(file=SimpleUploadedFile(name,data))
        if kind:
            payload["evidence_type"] = kind
        r = self.client.post(f"/api/evidence/case/{self.case.pk}/upload/", payload, format="multipart")
        self.assertEqual(r.status_code,201,r.content)
        result = r.json()["results"][0]
        self.assertFalse(result.get("parse_warning"), result)
        return result["id"]

    def events(self, **params):
        r = self.client.get(self.url, dict(view="events", **params))
        self.assertEqual(r.status_code,200,r.content)
        return r.json()

    def test_integrity_custody_and_duplicates(self):
        item = self.upload()
        self.upload()
        self.assertEqual(self.client.get(self.url).json()["files"][1]["duplicate"],item)
        self.change("transfer",item=item,recipient="Vault 1",purpose="archive")
        self.assertTrue(self.client.get(self.url,{"view":"ledger"}).json()["valid"])
        Path(EvidenceItem.objects.get(pk=item).stored_path).write_bytes(b"changed")
        self.assertIn("Mismatch",self.change("verify",item=item)["status"])
        self.assertEqual(self.client.post(f"/api/evidence/{item}/reparse/").status_code,400)
        self.change("transfer",400,item=item,recipient="Vault",purpose="hold")
        self.case.ledger.order_by("pk").first().delete()
        self.assertFalse(self.client.get(self.url,{"view":"ledger"}).json()["valid"])

    def test_scope_and_workflow(self):
        item = self.upload()
        self.change("note",item=item,kind="annotation",text="Confidential")
        self.change("restrict",item=item,restricted=True)
        self.client.force_authenticate(self.viewer)
        result = self.client.get(self.url).json()
        self.assertEqual(result["files"],[])
        self.assertEqual(result["notes"],[])
        self.assertFalse(self.events()["events"])
        self.change("note",403,kind="finding",text="x")
        self.assertEqual(self.client.get(f"/api/cases/{self.case.pk}/report/").status_code,403)
        self.assertEqual(self.client.get(f"/api/recovery/case/{self.case.pk}/summary/").status_code,403)
        self.client.force_authenticate(self.owner)
        other = get_user_model().objects.create_user("other")
        self.change("team",400,investigator=self.owner.pk,collaborators=[other.pk],teamOnly=True)
        self.change("team",investigator=self.owner.pk,collaborators=[self.examiner.pk],teamOnly=True)
        self.client.force_authenticate(self.viewer)
        self.assertEqual(self.client.get(self.url).status_code,403)
        self.client.force_authenticate(self.examiner)
        self.change("note",kind="finding",text="review this")
        self.client.force_authenticate(self.owner)
        self.change("submit")
        self.change("approve",403)
        self.client.force_authenticate(self.reviewer)
        self.change("approve")
        self.change("archive")
        self.case.refresh_from_db()
        self.assertEqual(self.case.status, "archived")
        self.change("note",403,kind="note",text="locked")
        self.change("reopen")
        self.change("note",kind="note",text="reopened")

    def test_restricted_history_hidden_on_bfs_dashboard(self):
        db = self.folder / "History"
        conn, _ = make_history(db)
        conn.close()
        item = self.upload("History", db.read_bytes())
        self.change("restrict", item=item, restricted=True)
        self.assertEqual(self.client.get("/api/dashboard/recovery-overview/").json()["eligible_files"],1)
        self.client.force_authenticate(self.viewer)
        self.assertEqual(self.client.get("/api/dashboard/recovery-overview/").json()["recent_files"],[])
        self.assertEqual(self.client.get("/api/dashboard/browser-coverage/").json()["collected_count"],0)
        self.assertEqual(self.client.get("/api/dashboard/stats/").json()["stats"]["total_evidence"],0)
        self.assertEqual(self.client.get(f"/api/cases/{self.case.pk}/").json()["evidence_items"],[])

    def test_reports_and_correlation(self):
        for source in ("Chrome","Edge"):
            self.change("label",item=self.upload(),profile=source,device="device "+source)
        data=self.events(q=r"^a\.example",regex="1",domain="example.org",to="2023-12-01")
        self.assertEqual(data["total"],2)
        self.assertEqual(data["links"][0]["count"],2)
        self.assertEqual(sum(data["hours"].values()),2)
        self.assertEqual(self.events(to="2000-01-01")["total"],0)
        self.assertEqual(self.client.get(self.url,dict(view="events",regex="1",q="[")).status_code,400)
        self.change("note",kind="bookmark",text="A < B & C",reference="test")
        r=self.client.post(self.url.replace("workspace","dossier"),dict(
            sections=["notes","inventory","timeline","certificate","custody"]),format="json")
        self.assertTrue(r.content.startswith(b"%PDF"),r.content[:100])

    def test_static_triage_and_storage(self):
        self.upload("example.bin",b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE","sample")
        self.upload("entries.json",b'[{"origin":"app.example.org","key":"theme","value":"omitted-secret"}]',"storage")
        self.assertNotIn("omitted-secret",json.dumps(self.events()))
        self.assertEqual(self.events(risk="high")["events"][0]["kind"],"yara")
        self.assertEqual(classify("extension","","",{"permissions":["cookies","<all_urls>"]})[0],"high")
        self.assertEqual(classify("download","", "document.pdf.exe",{})[0],"high")
        self.assertEqual(classify("history","http://example.org/login","",{})[0],"review")

    def test_network(self):
        data=io.BytesIO()
        dns=dpkt.dns.DNS(qd=[dpkt.dns.DNS.Q(name="fixture.example.org")])
        udp=dpkt.udp.UDP(sport=40000,dport=53,data=bytes(dns))
        udp.ulen=len(udp)
        ip=dpkt.ip.IP(src=socket.inet_aton("192.0.2.1"),dst=socket.inet_aton("192.0.2.2"),p=17,data=udp)
        pkt=dpkt.ethernet.Ethernet(data=ip,type=dpkt.ethernet.ETH_TYPE_IP)
        dpkt.pcap.Writer(data).writepkt(bytes(pkt))
        self.upload("sample.pcap",data.getvalue())
        self.assertEqual(self.events(kind="dns")["events"][0]["value"],"fixture.example.org")

    def test_metadata(self):
        p=self.folder/"input"
        db=sqlite3.connect(p)
        db.executescript("CREATE TABLE autofill(name,count,date_last_used,value); INSERT INTO autofill VALUES('field',2,1700000000,'omitted-secret');"
                         "CREATE TABLE urls(id,url,last_visit_time); INSERT INTO urls VALUES(1,'https://example.org',0);"
                         "CREATE TABLE keyword_search_terms(url_id,term); INSERT INTO keyword_search_terms VALUES(1,'search words');")
        db.close()
        self.upload("Web Data",p.read_bytes())
        self.upload("queries",p.read_bytes(),"search")
        self.assertEqual(self.events(kind="search")["total"],1)
        self.assertEqual(self.events(kind="autofill")["total"],1)
        self.assertNotIn("omitted-secret",json.dumps(self.events()))

    def test_rollback_and_wal_validation(self):
        p=self.folder/"History"
        conn,rows=make_history(p)
        ps=conn.execute("pragma page_size").fetchone()[0]
        old=p.read_bytes()
        conn.execute("DELETE FROM urls WHERE id BETWEEN 25 AND 335")
        conn.commit()
        conn.execute("VACUUM")
        conn.close()
        count=len(old)//ps
        journal=self.folder/"old.journal"
        with journal.open("wb") as out:
            out.write(bytes.fromhex("d9d505f920a163d7")+struct.pack(">5I",count,73,count,512,ps)+bytes(484))
            for i in range(count):
                page=old[i*ps:i*ps+ps]
                out.write(struct.pack(">I",i+1)+page+struct.pack(">I",73+sum(page[ps-200:0:-200])))
        result=carve_database(p,journal_path=journal)
        self.assertEqual(result.stats["journal_pages"],count)
        self.assertTrue(any(r.source=="journal" and r.status=="older_version" for r in result.records))
        raw=bytearray(journal.read_bytes())
        raw[-1]^=1
        journal.write_bytes(raw)
        self.assertEqual(carve_database(p,journal_path=journal).stats["journal_pages"],count-1)
        conn,_=make_history(p,wal=True)
        try:
            wal=Path(str(p)+"-wal")
            original=_index_wal(wal,[])[1]
            self.assertTrue(original)
            raw=bytearray(wal.read_bytes())
            raw[-1]^=1
            bad=self.folder/"damaged"
            bad.write_bytes(raw)
            self.assertEqual(len(_index_wal(bad,[])[1]),len(original)-1)
        finally:
            conn.close()
