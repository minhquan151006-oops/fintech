"""Bilingual English/Vietnamese lease document generation (DOCX and PDF)."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
import os

from lease_contract import LeaseContract


def _vnd(value) -> str:
    return f"{int(value):,} VND"


def _sections(contract: LeaseContract) -> list[tuple[str, str, str, str]]:
    schedule = "; ".join(
        f"{row['period']}: {_vnd(row['amount_due'])}"
        for row in contract.rent_breakdown()
    )
    return [
        (
            "1. Premises",
            "1. Nhà cho thuê",
            f"Address: {contract.property_address}. Description: {contract.property_description or 'Not provided'}.",
            f"Địa chỉ: {contract.property_address}. Mô tả: {contract.property_description or 'Chưa cung cấp'}.",
        ),
        (
            "2. Lease term",
            "2. Thời hạn thuê",
            f"The lease begins on {contract.start_date.isoformat()} and ends on {contract.end_date.isoformat()}. Partial months are prorated by occupied calendar days.",
            f"Thời hạn thuê bắt đầu ngày {contract.start_date.strftime('%d/%m/%Y')} và kết thúc ngày {contract.end_date.strftime('%d/%m/%Y')}. Tháng lẻ được tính theo số ngày thuê thực tế trong tháng.",
        ),
        (
            "3. Rent and payment",
            "3. Tiền thuê và thanh toán",
            f"Monthly rent: {_vnd(contract.monthly_rent)}. Estimated total for the stated term: {_vnd(contract.estimated_total_rent())}. Rent is due on day {contract.payment_day} of each month by {contract.payment_method}. Calendar-month schedule: {schedule}.",
            f"Tiền thuê hàng tháng: {_vnd(contract.monthly_rent)}. Tổng tiền thuê dự kiến trong thời hạn hợp đồng: {_vnd(contract.estimated_total_rent())}. Tiền thuê đến hạn vào ngày {contract.payment_day} hàng tháng bằng hình thức {contract.payment_method}. Lịch tiền thuê theo tháng dương lịch: {schedule}.",
        ),
        (
            "4. Security deposit",
            "4. Tiền đặt cọc",
            f"The agreed security deposit is {_vnd(contract.security_deposit)}. Any deduction or refund should be documented and handled in accordance with the agreement and applicable law.",
            f"Tiền đặt cọc đã thỏa thuận là {_vnd(contract.security_deposit)}. Mọi khoản khấu trừ hoặc hoàn trả cần được lập chứng từ và thực hiện theo thỏa thuận cùng quy định pháp luật áp dụng.",
        ),
        (
            "5. Utilities and services",
            "5. Điện, nước và dịch vụ",
            contract.utilities_included or "No utilities are included unless separately agreed in writing.",
            contract.utilities_included or "Không bao gồm tiện ích nào, trừ khi các bên có thỏa thuận khác bằng văn bản.",
        ),
        (
            "6. Maintenance",
            "6. Bảo trì và sửa chữa",
            contract.maintenance_responsibility or "Maintenance responsibilities must be agreed by the parties in writing.",
            contract.maintenance_responsibility or "Trách nhiệm bảo trì, sửa chữa do các bên thỏa thuận bằng văn bản.",
        ),
        (
            "7. Notice and termination",
            "7. Thông báo và chấm dứt hợp đồng",
            f"The agreed notice period is {contract.notice_days} days, subject to the agreement and applicable law.",
            f"Thời hạn thông báo đã thỏa thuận là {contract.notice_days} ngày, phù hợp với hợp đồng và quy định pháp luật áp dụng.",
        ),
        (
            "8. Additional terms",
            "8. Điều khoản bổ sung",
            contract.special_terms.strip() or "None.",
            contract.special_terms.strip() or "Không có.",
        ),
        (
            "9. Governing law",
            "9. Luật áp dụng",
            contract.governing_law,
            "Pháp luật áp dụng: " + contract.governing_law,
        ),
    ]


def _party_rows(contract: LeaseContract):
    return [
        ("Landlord / Bên cho thuê", contract.landlord_name, contract.landlord_id, contract.landlord_address),
        ("Tenant / Bên thuê", contract.tenant_name, contract.tenant_id, contract.tenant_address),
    ]


def build_bilingual_docx(contract: LeaseContract, document_version: dict | None = None) -> bytes:
    errors = contract.validate()
    if errors:
        raise ValueError("; ".join(errors))
    try:
        from docx import Document
        from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Inches, Pt, RGBColor
    except ImportError as exc:
        raise RuntimeError("DOCX export requires python-docx. Install the updated requirements.txt.") from exc

    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.65)
    section.bottom_margin = Inches(0.65)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)

    normal = document.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(9)
    normal.font.color.rgb = RGBColor(40, 54, 68)

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("RESIDENTIAL LEASE AGREEMENT\nHỢP ĐỒNG THUÊ NHÀ Ở")
    run.bold = True
    run.font.size = Pt(18)
    run.font.color.rgb = RGBColor(24, 48, 77)

    subtitle = document.add_paragraph("VIETNAMESE – ENGLISH BILINGUAL DRAFT · DỰ THẢO SONG NGỮ")
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.runs[0].italic = True
    subtitle.runs[0].font.size = Pt(8)

    if document_version:
        document.add_paragraph(
            f"Version / Phiên bản: {document_version.get('version', 1)}    "
            f"Commitment / Mã cam kết: {document_version.get('commitment', '')}"
        )
    else:
        document.add_paragraph(f"Off-chain SHA-256 / Mã băm ngoài chuỗi: {contract.document_hash()}")

    document.add_heading("PARTIES / CÁC BÊN", level=1)
    table = document.add_table(rows=1, cols=4)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Light Shading Accent 1"
    headers = ["Role / Vai trò", "Full name / Họ tên", "ID / Giấy tờ", "Address / Địa chỉ"]
    for cell, value in zip(table.rows[0].cells, headers):
        cell.text = value
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        for run in cell.paragraphs[0].runs:
            run.bold = True
    for row in _party_rows(contract):
        cells = table.add_row().cells
        for cell, value in zip(cells, row):
            cell.text = value or "—"
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

    document.add_heading("LEASE TERMS / ĐIỀU KHOẢN THUÊ", level=1)
    for en_title, vi_title, en_body, vi_body in _sections(contract):
        document.add_heading(f"{en_title} / {vi_title}", level=2)
        paragraph = document.add_paragraph(en_body)
        paragraph.paragraph_format.space_after = Pt(2)
        vietnamese = document.add_paragraph(vi_body)
        vietnamese.paragraph_format.space_after = Pt(8)
        if vietnamese.runs:
            vietnamese.runs[0].italic = True

    document.add_heading("ACKNOWLEDGEMENT AND SIGNATURES / XÁC NHẬN VÀ CHỮ KÝ", level=1)
    document.add_paragraph(
        "The parties confirm that they have reviewed this version of the agreement. "
        "The parties should use an appropriate electronic-signature process or sign the final copy."
    )
    document.add_paragraph(
        "Các bên xác nhận đã xem xét phiên bản hợp đồng này. "
        "Các bên nên sử dụng quy trình chữ ký điện tử phù hợp hoặc ký trên bản hợp đồng cuối cùng."
    )
    signatures = document.add_table(rows=2, cols=2)
    signatures.alignment = WD_TABLE_ALIGNMENT.CENTER
    signatures.cell(0, 0).text = "LANDLORD / BÊN CHO THUÊ"
    signatures.cell(0, 1).text = "TENANT / BÊN THUÊ"
    signatures.cell(1, 0).text = "\n\nSignature / Chữ ký: ____________________\nDate / Ngày: ____________________"
    signatures.cell(1, 1).text = "\n\nSignature / Chữ ký: ____________________\nDate / Ngày: ____________________"

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.add_run(
        "Draft for review · Dự thảo để rà soát · Not legal advice · Không phải tư vấn pháp lý"
    ).font.size = Pt(8)

    output = BytesIO()
    document.save(output)
    return output.getvalue()


def _find_unicode_font() -> tuple[str, str]:
    candidates = [
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
         "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
         "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"),
        ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ]
    for regular, bold in candidates:
        if Path(regular).is_file():
            return regular, bold if Path(bold).is_file() else regular
    for root in ("/usr/share/fonts", "/usr/local/share/fonts"):
        base = Path(root)
        if base.exists():
            regular_files = list(base.rglob("DejaVuSans.ttf")) + list(base.rglob("NotoSans-Regular.ttf"))
            if regular_files:
                regular = regular_files[0]
                bold_candidates = list(regular.parent.glob("DejaVuSans-Bold.ttf")) + list(regular.parent.glob("NotoSans-Bold.ttf"))
                return str(regular), str(bold_candidates[0] if bold_candidates else regular)
    raise RuntimeError(
        "PDF export needs a Unicode font with Vietnamese glyphs. Install DejaVu Sans "
        "or Noto Sans on the host; DOCX export remains available."
    )


def build_bilingual_pdf(contract: LeaseContract, document_version: dict | None = None) -> bytes:
    errors = contract.validate()
    if errors:
        raise ValueError("; ".join(errors))
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError as exc:
        raise RuntimeError("PDF export requires reportlab. Install the updated requirements.txt.") from exc

    regular_path, bold_path = _find_unicode_font()
    if "LeaseUnicode" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("LeaseUnicode", regular_path))
    if "LeaseUnicode-Bold" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("LeaseUnicode-Bold", bold_path))

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "LeaseTitle", parent=styles["Title"], fontName="LeaseUnicode-Bold",
        fontSize=16, leading=20, alignment=TA_CENTER, textColor=colors.HexColor("#18304d"),
        spaceAfter=5,
    )
    sub_style = ParagraphStyle(
        "LeaseSub", parent=styles["Normal"], fontName="LeaseUnicode",
        fontSize=8, leading=11, alignment=TA_CENTER, textColor=colors.HexColor("#52677c"),
        spaceAfter=10,
    )
    heading_style = ParagraphStyle(
        "LeaseHeading", parent=styles["Heading2"], fontName="LeaseUnicode-Bold",
        fontSize=10, leading=13, textColor=colors.HexColor("#2f6796"), spaceBefore=10, spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "LeaseBody", parent=styles["BodyText"], fontName="LeaseUnicode",
        fontSize=8.5, leading=12, spaceAfter=3,
    )
    italic_style = ParagraphStyle(
        "LeaseVietnamese", parent=body_style, fontName="LeaseUnicode",
        textColor=colors.HexColor("#465a6d"), spaceAfter=8,
    )
    small_style = ParagraphStyle(
        "LeaseSmall", parent=body_style, fontSize=7, leading=9, alignment=TA_CENTER,
    )

    def para(value: str, style=body_style):
        return Paragraph(escape(str(value or "—")).replace("\n", "<br/>"), style)

    story = [
        para("RESIDENTIAL LEASE AGREEMENT\nHỢP ĐỒNG THUÊ NHÀ Ở", title_style),
        para("VIETNAMESE – ENGLISH BILINGUAL DRAFT · DỰ THẢO SONG NGỮ", sub_style),
    ]
    if document_version:
        story.append(para(
            f"Version / Phiên bản: {document_version.get('version', 1)} · "
            f"Commitment / Mã cam kết: {document_version.get('commitment', '')}",
            small_style,
        ))
    else:
        story.append(para(f"Off-chain SHA-256 / Mã băm ngoài chuỗi: {contract.document_hash()}", small_style))
    story += [Spacer(1, 5), para("PARTIES / CÁC BÊN", heading_style)]

    party_data = [[
        para("Role / Vai trò", small_style), para("Full name / Họ tên", small_style),
        para("ID / Giấy tờ", small_style), para("Address / Địa chỉ", small_style),
    ]]
    for row in _party_rows(contract):
        party_data.append([para(x) for x in row])
    party_table = Table(party_data, colWidths=[32*mm, 42*mm, 35*mm, 78*mm], repeatRows=1)
    party_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf1f6")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5e0e9")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [party_table, Spacer(1, 8), para("LEASE TERMS / ĐIỀU KHOẢN THUÊ", heading_style)]

    for en_title, vi_title, en_body, vi_body in _sections(contract):
        story.append(para(f"{en_title} / {vi_title}", heading_style))
        story.append(para(en_body, body_style))
        story.append(para(vi_body, italic_style))

    story.append(para("ACKNOWLEDGEMENT AND SIGNATURES / XÁC NHẬN VÀ CHỮ KÝ", heading_style))
    story.append(para(
        "The parties confirm that they have reviewed this version of the agreement. "
        "Các bên xác nhận đã xem xét phiên bản hợp đồng này.",
        body_style,
    ))
    signature_data = [[
        Paragraph(
            "LANDLORD / BÊN CHO THUÊ<br/><br/><br/>"
            "Signature / Chữ ký: ____________________<br/>"
            "<font color='#FFFFFF' size='1'>{{Landlord Signature;role=Landlord;type=signature}}</font><br/>"
            "Date / Ngày: ____________________",
            body_style,
        ),
        Paragraph(
            "TENANT / BÊN THUÊ<br/><br/><br/>"
            "Signature / Chữ ký: ____________________<br/>"
            "<font color='#FFFFFF' size='1'>{{Tenant Signature;role=Tenant;type=signature}}</font><br/>"
            "Date / Ngày: ____________________",
            body_style,
        ),
    ]]
    signature_table = Table(signature_data, colWidths=[93*mm, 93*mm], rowHeights=[37*mm])
    signature_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d5e0e9")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.extend([signature_table, Spacer(1, 10), para(
        "Draft for review · Dự thảo để rà soát · Not legal advice · Không phải tư vấn pháp lý",
        small_style,
    )])

    output = BytesIO()
    doc = SimpleDocTemplate(
        output, pagesize=A4, rightMargin=12*mm, leftMargin=12*mm,
        topMargin=13*mm, bottomMargin=13*mm, title="Bilingual Residential Lease Agreement",
        author="LEASE SMART",
    )
    doc.build(story)
    return output.getvalue()
