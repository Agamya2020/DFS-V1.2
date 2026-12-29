"""Configurable report and unsigned certificate preparation worksheet."""
from io import BytesIO
from xml.sax.saxutils import escape

from django.http import HttpResponse
from django.utils import timezone
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated

from auditlog.utils import check_chain, log_action
from billing.access import has_feature
from core.permissions import require_complete
from .workspace import access, investigate, notes, text


class Dossier(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        case = access(request, pk)
        require_complete(request.user, case)
        if not has_feature(case.organization, "feature_pdf_reports"):
            raise PermissionDenied("PDF reporting is not enabled.")
        data = request.data
        sections = data.get("sections")
        if not isinstance(sections, list) or not sections or any(k not in (
                "inventory","notes","timeline","custody","certificate") for k in sections):
            raise ValidationError("Choose report sections.")
        if "custody" in sections and not has_feature(case.organization, "feature_audit_log"):
            raise PermissionDenied("Custody history requires audit access.")
        styles = getSampleStyleSheet()
        story = []
        def add(value, style="BodyText"):
            story.append(Paragraph(escape(str(value)).replace("\n","<br/>"), styles[style]))
        add(text(data, "title", 120) or "Investigation report", "Title")
        add(f"{case.case_number}   |   {case.name}", "Heading2")
        add(f"Prepared by {request.user.get_username()} on {timezone.now().isoformat()} · Review: {case.review}")
        add(text(data, "summary", 4000))
        files = case.evidence_items.order_by("pk")
        if "inventory" in sections or "certificate" in sections:
            add("Evidence register and SHA-256 report", "Heading2")
            for e in files:
                add(f"#{e.pk}   {e.original_filename}   |   {e.size_bytes} bytes   |   {e.uploaded_at.isoformat()}", "Heading3")
                add(f"{e.device_label} {e.profile_label}   {e.note}")
                add(e.sha256 if e.stored_path else "Demo item without original", "Code")
                for suffix, digest in e.companion_hashes.items():
                    add(f"{suffix} {digest}", "Code")
            add("Digests recorded at collection. Refer to custody entries for subsequent verification.")
        if "notes" in sections:
            add("Findings and annotations", "Heading2")
            for n in notes(case, files):
                add(f"{n['kind']} | {n['author__username']} | {n['created'].isoformat()} | item {n['evidence_id'] or '-'} | {n['reference']}", "Heading3")
                add(n["text"])
                add(n["tags"])
        if "timeline" in sections:
            params = data.get("filters", {})
            if not isinstance(params, dict) or any(not isinstance(v, str) for v in params.values()):
                raise ValidationError("Invalid filters.")
            rows = investigate(case, files, dict(params, page="1"), limit=500)
            add("Filtered activity in UTC", "Heading2")
            add(f"Filters: {params}. Showing {len(rows['events'])} of {rows['total']} matches. Undated rows follow dated activity.")
            if rows["truncated"]:
                add("Partial scan. Search limit reached.")
            for row in rows["events"]:
                add(f"{row['time'] or 'Undated'} | {row['kind']} | {row['source']} | {row['reference']}", "Heading3")
                add(row["value"][:500] + "   " + row["detail"][:300])
                add("Review indicators: " + ", ".join(row["reasons"]) if row["reasons"] else "No rule matched")
        if "custody" in sections:
            valid, events = check_chain(case)
            add("Custody history", "Heading2")
            add(("Chain verified" if valid else "Verification failed. Only verified prefix shown.") +
                " · Coverage starts when signed logging was installed.")
            add("Head " + case.custody_head, "Code")
            for row in events:
                add(f"{row['at']}   {row['actor']}   {row['action']}", "Heading3")
                add(row["detail"])
                add(row["signature"], "Code")
        if "certificate" in sections:
            story.append(PageBreak())
            add("Section 63 preparation worksheet", "Title")
            add("Bharatiya Sakshya Adhiniyam, 2023 · Schedule · Unsigned draft for review", "Heading2")
            add("Check against the official form before filing. No declaration, signature or legal conclusion is generated. Attach the evidence register and independent hash report.")
            for person in ("Part A · Party responsible for the record", "Part B · Expert"):
                add(person, "Heading2")
                for label in ("Identity, capacity, address", "Record IDs and source device, model, identifiers",
                              "Collection or production method, tools, date and time (IST)",
                              "Lawful control, routine use, operation and effect of interruptions" if person.startswith("Part A")
                              else "Independent examination procedure and digest comparison",
                              "Hash algorithm, values and attached report references", "Place, date, time and signature"):
                    add(label + "   _________________________________________")
                    story.append(Spacer(1, 10))
            add("Official reference: India Code, Act 47 of 2023, section 63(4)(c) and Schedule.")
        buf = BytesIO()
        def footer(canvas, doc):
            canvas.setFont("Helvetica", 9)
            canvas.drawString(54, 32, f"DFS    {case.case_number}     /     {doc.page}")
        SimpleDocTemplate(buf, pagesize=A4, leftMargin=54, rightMargin=54,
                          topMargin=54, bottomMargin=55).build(story, onFirstPage=footer, onLaterPages=footer)
        log_action(request, "case.dossier", ", ".join(sections), case=case)
        response = HttpResponse(buf.getvalue(), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{case.case_number}-investigation.pdf"'
        response["Cache-Control"] = "no-store"
        return response
