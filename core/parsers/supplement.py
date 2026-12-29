"""Bounded, offline metadata readers. Never execute an evidence file."""
import ipaddress
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import dpkt
import yara

RULES = yara.compile(source=r"""
rule Antivirus_Test_Marker {
  strings:
    $marker = "EICAR-STANDARD-ANTIVIRUS-TEST-FILE"
  condition: $marker
}
rule Script_Download_Indicators {
  strings:
    $a = "powershell" ascii wide nocase
    $b = "downloadstring" ascii wide nocase
    $c = "frombase64string" ascii wide nocase
  condition: $a and any of ($b,$c)
}
rule Office_Autorun_With_Shell {
  strings:
    $a = "AutoOpen" ascii wide nocase
    $b = "Document_Open" ascii wide nocase
    $c = "Shell(" ascii wide nocase
  condition: ($a or $b) and $c
}
""")


def timestamp(x):
    try:
        if isinstance(x, str) and "T" in x:
            dt = datetime.fromisoformat(x)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        return datetime.fromtimestamp(float(x), timezone.utc) if x else None
    except (ValueError, OverflowError, TypeError, OSError):
        return None


def packets(path):
    with open(path, "rb") as src:
        fmt = dpkt.pcapng.Reader if src.read(4) == b"\x0a\x0d\x0d\x0a" else dpkt.pcap.Reader
        src.seek(0)
        reader = fmt(src)
        if reader.datalink() not in (1, 12, 101):
            raise ValueError("Expected Ethernet or raw IP capture.")
        for index, (ts, raw) in enumerate(reader):
            if index >= 200000:
                raise ValueError("Limit of 200,000 packets reached. Split the capture.")
            try:
                if reader.datalink() == 1:
                    ip = dpkt.ethernet.Ethernet(raw).data
                else:
                    ip = dpkt.ip6.IP6(raw) if raw[0] >> 4 == 6 else dpkt.ip.IP(raw)
                if not isinstance(ip, (dpkt.ip.IP, dpkt.ip6.IP6)):
                    continue
                packet = ip.data
                if not isinstance(packet, (dpkt.tcp.TCP, dpkt.udp.UDP)):
                    continue
                a, b = str(ipaddress.ip_address(ip.src)), str(ipaddress.ip_address(ip.dst))
                detail = f"{type(packet).__name__} {a}:{packet.sport} -> {b}:{packet.dport}"
                ports = {packet.sport, packet.dport}
                if 53 in ports and isinstance(packet, dpkt.udp.UDP):
                    dns = dpkt.dns.DNS(packet.data)
                    answers = [str(ipaddress.ip_address(rr.rdata)) for rr in dns.an if rr.type in (1, 28)]
                    for q in dns.qd:
                        yield "dns", q.name, detail + " " + ", ".join(answers), timestamp(ts)
                elif packet.dport == 80 and packet.data:
                    host = re.search(rb"(?im)^host:[ \t]*([a-z0-9:.~-]+)", packet.data[:8192])
                    if host:
                        yield "http", host[1].decode("ascii"), detail, timestamp(ts)
                elif ports & {80, 443, 8080, 8443} and (isinstance(packet, dpkt.udp.UDP) or packet.flags & 2):
                    yield "flow", b, detail, timestamp(ts)
            except (dpkt.UnpackError, ValueError, IndexError, AttributeError):
                continue


def prefix(path):
    with open(path, "rb") as fh:
        return fh.read(128).lstrip()[:1]


def read_rows(path, kind):
    if kind == "capture":
        yield from packets(path)
    elif kind == "sample":
        hits = RULES.match(filepath=str(path), timeout=8)
        yield "yara", ", ".join(m.rule for m in hits) or "No bundled rule matched", "Review independently", None
    elif kind == "netlog":
        with open(path, encoding="utf-8-sig") as src:
            for line in src:
                if len(line) > 65536:
                    raise ValueError("Network log record exceeds 64 KiB.")
                if not line.strip() or line.startswith("#"):
                    continue
                row = json.loads(line)
                host = row.get("query") or row.get("host") or row.get("domain") or row.get("id.resp_h")
                if host:
                    yield "network", host, str(row.get("id.orig_h", "")) + " -> " + str(row.get("id.resp_h", "")), timestamp(row.get("ts"))
    elif kind == "storage" and prefix(path) in (b"[", b"{"):
        with open(path, encoding="utf8") as src:
            doc = json.load(src)
        for entry in doc if isinstance(doc, list) else doc.get("entries", []):
            yield "storage", entry["origin"], entry["key"], None
    else:
        with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            tables = {x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if kind == "storage":
                if "webappsstore2" in tables:
                    rows = db.execute("SELECT originKey,key FROM webappsstore2 LIMIT 25001")
                else:
                    rows = db.execute("SELECT 'Per-origin database',key FROM data LIMIT 25001")
                for origin, key in rows:
                    yield "storage", origin, key, None
            elif kind == "autofill":
                if "autofill" in tables:
                    rows = db.execute("SELECT name,count,date_last_used FROM autofill LIMIT 25001")
                else:
                    rows = db.execute("SELECT fieldname,timesUsed,lastUsed/1000000 FROM moz_formhistory LIMIT 25001")
                for name, count, last in rows:
                    yield "autofill", name, f"{count} uses (values omitted)", timestamp(last)
            elif "keyword_search_terms" in tables:
                for term, url, t in db.execute("SELECT k.term,u.url,u.last_visit_time FROM keyword_search_terms k LEFT JOIN urls u ON k.url_id=u.id LIMIT 25001"):
                    yield "search", term, url, timestamp(t / 1000000 - 11644473600 if t else None)


def extra(evidence, path, kind):
    from recovery.models import StateItem
    if Path(path).stat().st_size > 128 * 1024**2:
        raise ValueError("Supplementary analysis supports files up to 128 MiB.")
    batch = []
    for category, name, value, when in read_rows(path, kind):
        if len(batch) >= 25000:
            raise ValueError("More than 25,000 results. Split the source before importing.")
        batch.append(StateItem(evidence=evidence, browser="import", category=category,
                               name=str(name)[:2048], value=str(value or "")[:2048],
                               timestamp=when, source_file=evidence.original_filename,
                               status="matched" if category == "yara" and not name.startswith("No ") else "present"))
    StateItem.objects.bulk_create(batch, batch_size=400)
    return len(batch)
