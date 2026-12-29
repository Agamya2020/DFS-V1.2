"""Case-scoped event projection and explainable, offline triage."""
from collections import Counter, defaultdict
from datetime import date, timezone
from time import monotonic
from urllib.parse import urlsplit, parse_qs
import re

import regex
from rest_framework.exceptions import ValidationError

from billing.access import has_feature
from evidence.models import CacheEntry, CookieEntry, DownloadEntry, HistoryEntry, LoginEntry
from recovery.models import DnsEntry, RecoveredRecord, StateItem


def domain_of(value):
    try:
        value = value.strip().lstrip(".")
        name = urlsplit(value if "://" in value else "//" + value).hostname or ""
        if name and "." in name and not re.search(r"\s", name):
            return name.lower().rstrip(".")
    except ValueError:
        pass
    return ""


def classify(kind, value, detail, metadata):
    """Heuristics are leads, never a verdict."""
    reasons = []
    if kind == "extension":
        grants = set(metadata.get("permissions", []))
        broad = grants.intersection({"<all_urls>", "*://*/*", "https://*/*", "http://*/*"})
        sensitive = grants.intersection({"cookies", "nativeMessaging", "debugger", "proxy",
                                         "webRequestBlocking", "management", "history", "downloads"})
        if broad:
            reasons.append("Broad site access")
        if sensitive:
            reasons.append("Sensitive grants: " + ", ".join(sorted(sensitive)))
        if metadata.get("from_webstore") is False:
            reasons.append("Outside web store")
    if kind == "download":
        if re.search(r"\.(pdf|docx?|jpg|txt)\.(exe|scr|js|lnk|bat)$", detail, re.I):
            reasons.append("Double extension")
        if re.search(r"\.(exe|msi|scr|bat|js|vbs|ps1|lnk|hta)$", detail, re.I):
            reasons.append("Executable download")
        if str(metadata.get("danger", "")).lower() not in ("", "0", "safe", "not_dangerous", "none"):
            reasons.append("Browser danger flag: " + str(metadata["danger"]))
    if kind == "yara" and metadata.get("matched"):
        reasons.append("YARA match")
    if metadata.get("severity") in ("alert", "warning"):
        reasons.append("DNS warning")
    if kind in ("history", "download", "bookmark", "session", "recovered", "http", "dns", "network"):
        host = domain_of(value)
        if "xn--" in host:
            reasons.append("Internationalized hostname")
        if re.search(r"^https?://[^/?#]*@", value, re.I):
            reasons.append("URL contains user information")
        if re.search(r"(sign-?in|verify|password|account|login)", value, re.I):
            if value.lower().startswith("http://") or re.fullmatch(r"[\d.]+", host):
                reasons.append("Potential phishing: insecure or numeric sign-in URL")
    level = "high" if len(reasons) > 1 or "YARA match" in reasons or metadata.get("severity") == "alert" else (
        "review" if reasons else "normal")
    return level, reasons


def records(case, items):
    keys = list(items)
    def rows(model):
        return model.objects.filter(evidence_id__in=keys).order_by("pk").iterator(chunk_size=500)
    for obj in rows(HistoryEntry):
        yield obj, "history", obj.url, obj.title, obj.last_visit_time, {}
        try:
            params = parse_qs(urlsplit(obj.url).query, max_num_fields=100)
        except ValueError:
            continue
        for field in ("q", "query", "search", "search_query", "p"):
            if params.get(field):
                yield obj, "query_hint", params[field][0], domain_of(obj.url), obj.last_visit_time, {}
                break
    for obj in rows(DownloadEntry):
        yield obj, "download", obj.source_url, obj.target_path, obj.start_time, {"danger": obj.danger_type}
    for obj in rows(LoginEntry):
        yield obj, "login", obj.site, obj.username, obj.date_created, {}
    for obj in rows(CookieEntry):
        yield obj, "cookie", obj.host, obj.name, obj.last_access_utc, {}
    for obj in rows(CacheEntry):
        yield obj, "cache", obj.name, obj.path, obj.modified, {}
    if has_feature(case.organization, "feature_data_recovery"):
        for obj in rows(RecoveredRecord):
            yield obj, "recovered", obj.primary, obj.secondary, obj.event_time, dict(
                source=obj.source, confidence=obj.confidence, status=obj.status)
        for obj in rows(StateItem):
            yield obj, obj.category, obj.name, obj.value, obj.timestamp, dict(
                obj.detail, matched=obj.status=="matched", status=obj.status)
    if has_feature(case.organization, "feature_dns_details"):
        for obj in DnsEntry.objects.filter(case=case).order_by("pk").iterator(chunk_size=500):
            if obj.evidence_id is None or obj.evidence_id in items:
                yield obj, "dns", obj.name, obj.value, obj.observed_at, dict(
                    severity=obj.severity, origin=obj.origin, time_basis="observation")


def investigate(case, evidence, params, limit=100):
    items = {x.pk: x for x in evidence}
    if params.get("item"):
        items = {k:v for k,v in items.items() if str(k) == params["item"]}
    query = params.get("q", "").strip()
    domain = params.get("domain", "").lower().strip(". ")
    if len(query) > 200:
        raise ValidationError("Search is limited to 200 characters.")
    try:
        start, end = [date.fromisoformat(params[k]) if params.get(k) else None for k in ("from","to")]
        if start and end and end < start:
            raise ValueError()
        pattern = regex.compile(query, regex.I) if query and params.get("regex") == "1" else None
        offset = max(0, int(params.get("page", "1")) - 1) * limit
    except (ValueError, regex.error, OverflowError, RecursionError):
        raise ValidationError("Invalid date range, page or regular expression.")
    matches, hours, kinds, risks = [], Counter(), Counter(), Counter()
    links = defaultdict(Counter)
    deadline = monotonic() + 12
    truncated = False
    for index, (obj, kind, value, detail, at, meta) in enumerate(records(case, items)):
        if index >= 100000 or monotonic() > deadline:
            truncated = True
            break
        item = items.get(obj.evidence_id)
        if params.get("item") and str(obj.evidence_id) != params["item"]:
            continue
        if params.get("kind") and kind != params["kind"]:
            continue
        if (start and (not at or at.date() < start)) or (end and (not at or at.date() > end)):
            continue
        value, detail = str(value or "")[:8192], str(detail or "")[:4096]
        host = domain_of(detail if kind in ("search", "query_hint") else value) if kind not in ("cache","extension","preference","yara","autofill") else ""
        if domain and not (host == domain or host.endswith("." + domain)):
            continue
        risk, why = classify(kind, value, detail, meta)
        if params.get("risk") and params["risk"] != risk:
            continue
        source = " / ".join(filter(None, [item.device_label, item.profile_label or item.source_browser_hint or
                        item.original_filename, "#" + str(item.pk)])) if item else "Workstation DNS"
        at = at.astimezone(timezone.utc) if at else None
        if query:
            fields = (kind, value, detail, source, str(meta), " ".join(why))
            try:
                if not any(pattern.search(field, timeout=.015) if pattern else query.casefold() in field.casefold() for field in fields):
                    continue
            except TimeoutError:
                raise ValidationError("Regex time limit reached. Simplify the expression.")
        if at:
            hours[f"{at.weekday()}-{at.hour}"] += 1
        kinds[kind] += 1
        risks[risk] += 1
        if host:
            links[host][source] += 1
        matches.append((at.isoformat() if at else "", obj, kind, value, detail, host, meta, risk, why, source))
    matches.sort(key=lambda r:r[0], reverse=True)
    events = [dict(time=t, item=o.evidence_id, reference=f"{o._meta.model_name}:{o.pk}:{k}",
                   kind=k, value=v, detail=d, host=h, metadata=m, risk=r, reasons=w, source=s)
              for t,o,k,v,d,h,m,r,w,s in matches[offset:offset+limit]]
    graph = sorted(links.items(), key=lambda pair:(len(pair[1]), sum(pair[1].values())), reverse=True)
    return dict(total=len(matches), truncated=truncated, events=events, hours=hours, kinds=kinds,
                risks=risks, links=[dict(domain=h, sources=dict(counts.most_common(12)), count=len(counts))
                                    for h,counts in graph[:30]])
