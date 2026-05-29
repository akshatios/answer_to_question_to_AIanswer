import re
from datetime import datetime
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, HRFlowable, Table, TableStyle,
)

from models.schemas import AnswerSheetItem
from utils.logger import get_logger

logger = get_logger(__name__)


def _build_styles() -> dict:
    base = getSampleStyleSheet()

    return {
        "title": ParagraphStyle("ASTitle", parent=base["Title"],
            fontSize=18, leading=24, spaceAfter=4,
            textColor=colors.HexColor("#1a1a2e")),

        "subtitle": ParagraphStyle("ASSubtitle", parent=base["Normal"],
            fontSize=10, leading=14, spaceAfter=2,
            textColor=colors.HexColor("#555555"), alignment=1),

        "instruction": ParagraphStyle("ASInstr", parent=base["Normal"],
            fontSize=9, leading=14, spaceAfter=0,
            textColor=colors.HexColor("#444444"),
            borderColor=colors.HexColor("#cccccc"), borderWidth=0.5,
            borderPadding=6, backColor=colors.HexColor("#f8f9fa")),

        "q_label": ParagraphStyle("ASQLabel", parent=base["Normal"],
            fontSize=11, leading=16, fontName="Helvetica-Bold",
            textColor=colors.HexColor("#1a1a2e")),

        "q_text": ParagraphStyle("ASQText", parent=base["Normal"],
            fontSize=10, leading=15, spaceAfter=4,
            textColor=colors.HexColor("#555555"),
            leftIndent=28, fontName="Helvetica-Oblique"),

        "ans_heading": ParagraphStyle("ASAnsHead", parent=base["Normal"],
            fontSize=11, leading=16, fontName="Helvetica-Bold",
            textColor=colors.HexColor("#0d3b66"), spaceAfter=4,
            leftIndent=28),

        "ans_body": ParagraphStyle("ASAnsBody", parent=base["Normal"],
            fontSize=11, leading=18, spaceAfter=2,
            textColor=colors.HexColor("#222222"), leftIndent=36),

        "diagram": ParagraphStyle("ASDiagram", parent=base["Normal"],
            fontSize=10, leading=15, spaceAfter=6,
            textColor=colors.HexColor("#555555"),
            leftIndent=36, fontName="Helvetica-Oblique",
            borderColor=colors.HexColor("#aaaaaa"), borderWidth=0.5,
            borderPadding=8, backColor=colors.HexColor("#f0f4f8")),
    }


def _render_answer_lines(answer_text: str, styles: dict) -> list:
    """Convert answer text into ReportLab flowables."""
    flowables = []
    lines = answer_text.strip().splitlines()

    for line in lines:
        line = line.strip()
        if not line:
            flowables.append(Spacer(1, 4))
            continue

        # Diagram placeholder
        if line.startswith("[DIAGRAM:") and line.endswith("]"):
            flowables.append(Paragraph(line, styles["diagram"]))
            continue

        # Section headings: lines ending with : or all-caps short lines or underlined (---)
        is_heading = (
            re.match(r"^[A-Z][A-Za-z\s/&-]{2,40}:$", line) or
            re.match(r"^(Statement|Proof|Definition|Advantages|Disadvantages|"
                     r"Causes|Effects|Impacts|Examples?|Note|Conclusion)\s*:", line, re.I) or
            re.match(r"^-{3,}$", line)
        )
        if is_heading and not re.match(r"^-{3,}$", line):
            flowables.append(Paragraph(f"<u>{line}</u>", styles["ans_heading"]))
            continue
        if re.match(r"^-{3,}$", line):
            flowables.append(HRFlowable(width="80%", thickness=0.5,
                color=colors.HexColor("#cccccc"), spaceBefore=2, spaceAfter=2,
                hAlign="LEFT"))
            continue

        # Regular answer line — escape XML special chars
        safe = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        flowables.append(Paragraph(safe, styles["ans_body"]))

    return flowables


def create_answer_sheet_pdf(answers: list[AnswerSheetItem], output_path: str) -> str:
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        rightMargin=2.5 * cm, leftMargin=2.5 * cm,
        topMargin=2.5 * cm, bottomMargin=2.5 * cm,
        title="Generated Answer Sheet",
        author="Answer-to-Question AI",
    )

    styles = _build_styles()
    story = []

    # Header
    story.append(Paragraph("ANSWER SHEET", styles["title"]))
    story.append(Paragraph(
        f"AI-Generated · {datetime.now().strftime('%B %d, %Y')} · "
        f"Total Answers: {len(answers)}",
        styles["subtitle"],
    ))
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=1.5,
        color=colors.HexColor("#1a1a2e"), spaceAfter=8))
    story.append(Paragraph(
        "<b>Note:</b> This answer sheet is AI-generated based on the extracted questions.",
        styles["instruction"],
    ))
    story.append(Spacer(1, 16))
    story.append(HRFlowable(width="100%", thickness=0.5,
        color=colors.HexColor("#cccccc"), spaceAfter=16))

    # Group by 3 levels: "1Aa" → main="1", sub="A", subsub="a"
    from collections import OrderedDict

    def split_levels(num: str):
        m = re.match(r"^(\d+)([A-Z]?)([a-z]?)$", num.strip())
        if m:
            return m.group(1), m.group(2), m.group(3)
        return num, "", ""

    grouped: OrderedDict[str, OrderedDict[str, list]] = OrderedDict()
    for item in answers:
        main, sub, subsub = split_levels(item.number)
        grouped.setdefault(main, OrderedDict())
        grouped[main].setdefault(sub, []).append((subsub, item))

    group_list = list(grouped.items())
    for g_idx, (main_num, sub_dict) in enumerate(group_list):
        story.append(Paragraph(f"Q.{main_num}", styles["q_label"]))
        story.append(Spacer(1, 4))

        for sub_label, subsub_list in sub_dict.items():
            if sub_label:
                story.append(Paragraph(
                    f"&nbsp;&nbsp;&nbsp;&nbsp;{sub_label}",
                    styles["q_label"],
                ))
                story.append(Spacer(1, 2))

            for subsub_label, item in subsub_list:
                q_safe = item.question.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")

                if subsub_label:
                    label_str = f"&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;{subsub_label})"
                    indent = 3.5 * cm
                elif sub_label:
                    label_str = ""
                    indent = 2.0 * cm
                else:
                    label_str = ""
                    indent = 0.5 * cm

                num_para = Paragraph(label_str, styles["q_label"])
                q_para   = Paragraph(q_safe, ParagraphStyle(
                    "ASQTextDyn", parent=styles["q_text"], leftIndent=indent
                ))
                tbl = Table([[num_para, q_para]], colWidths=[indent, None], hAlign="LEFT")
                tbl.setStyle(TableStyle([
                    ("VALIGN",       (0,0),(-1,-1),"TOP"),
                    ("LEFTPADDING",  (0,0),(-1,-1), 0),
                    ("RIGHTPADDING", (0,0),(-1,-1), 0),
                    ("TOPPADDING",   (0,0),(-1,-1), 0),
                    ("BOTTOMPADDING",(0,0),(-1,-1), 2),
                ]))
                story.append(tbl)
                story.extend(_render_answer_lines(item.answer, styles))
                story.append(Spacer(1, 8))

        if g_idx < len(group_list) - 1:
            story.append(HRFlowable(width="100%", thickness=0.5,
                color=colors.HexColor("#cccccc"), spaceBefore=8, spaceAfter=12))

    # Footer
    story.append(Spacer(1, 20))
    story.append(HRFlowable(width="100%", thickness=0.5,
        color=colors.HexColor("#cccccc"), spaceAfter=6))
    story.append(Paragraph("— End of Answer Sheet —",
        ParagraphStyle("Footer", fontSize=9, alignment=1,
            textColor=colors.HexColor("#888888"))))

    doc.build(story)
    logger.info(f"Answer sheet PDF created at: {output_path}")
    return output_path
