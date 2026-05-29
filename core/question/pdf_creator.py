from datetime import datetime
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import inch, cm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    HRFlowable,
    Table,
    TableStyle,
)

from models.schemas import QuestionItem
from utils.logger import get_logger

logger = get_logger(__name__)

PAGE_W, PAGE_H = A4


def _build_styles() -> dict:
    base = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "ExamTitle",
        parent=base["Title"],
        fontSize=18,
        leading=24,
        spaceAfter=4,
        textColor=colors.HexColor("#1a1a2e"),
    )
    subtitle_style = ParagraphStyle(
        "ExamSubtitle",
        parent=base["Normal"],
        fontSize=10,
        leading=14,
        spaceAfter=2,
        textColor=colors.HexColor("#555555"),
        alignment=1,  # center
    )
    instruction_style = ParagraphStyle(
        "Instructions",
        parent=base["Normal"],
        fontSize=9,
        leading=14,
        spaceAfter=0,
        textColor=colors.HexColor("#444444"),
        borderColor=colors.HexColor("#cccccc"),
        borderWidth=0.5,
        borderPadding=6,
        backColor=colors.HexColor("#f8f9fa"),
    )
    question_number_style = ParagraphStyle(
        "QNumber",
        parent=base["Normal"],
        fontSize=11,
        leading=16,
        fontName="Helvetica-Bold",
        textColor=colors.HexColor("#1a1a2e"),
    )
    question_text_style = ParagraphStyle(
        "QText",
        parent=base["Normal"],
        fontSize=11,
        leading=18,
        spaceAfter=14,
        textColor=colors.HexColor("#222222"),
        leftIndent=28,
    )

    return {
        "title": title_style,
        "subtitle": subtitle_style,
        "instruction": instruction_style,
        "q_number": question_number_style,
        "q_text": question_text_style,
    }


def create_question_pdf(questions: list[QuestionItem], output_path: str) -> str:
    """
    Build a formatted A4 question paper PDF from a list of QuestionItem objects.
    Returns output_path on success.
    """
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        rightMargin=2.5 * cm,
        leftMargin=2.5 * cm,
        topMargin=2.5 * cm,
        bottomMargin=2.5 * cm,
        title="Generated Question Paper",
        author="Answer-to-Question AI",
    )

    styles = _build_styles()
    story = []

    # ── Header ────────────────────────────────────────────────────────────────
    story.append(Paragraph("QUESTION PAPER", styles["title"]))
    story.append(Paragraph(
        f"AI-Generated · {datetime.now().strftime('%B %d, %Y')} · "
        f"Total Questions: {len(questions)}",
        styles["subtitle"],
    ))
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=1.5,
                             color=colors.HexColor("#1a1a2e"), spaceAfter=8))

    # ── Instructions ──────────────────────────────────────────────────────────
    instructions = (
        "<b>Instructions:</b>  "
        "Attempt ALL questions. &nbsp;|&nbsp; "
        "Write your answers neatly. &nbsp;|&nbsp; "
        "State all theorems before proving them."
    )
    story.append(Paragraph(instructions, styles["instruction"]))
    story.append(Spacer(1, 16))
    story.append(HRFlowable(width="100%", thickness=0.5,
                             color=colors.HexColor("#cccccc"), spaceAfter=16))

    # ── Questions ─────────────────────────────────────────────────────────────
    import re as _re
    from collections import OrderedDict

    # Parse number into (main, sub, subsub): "1Aa" → ("1","A","a"), "1A" → ("1","A",""), "1" → ("1","","")
    def split_levels(num: str):
        m = _re.match(r"^(\d+)([A-Z]?)([a-z]?)$", num.strip())
        if m:
            return m.group(1), m.group(2), m.group(3)
        return num, "", ""

    # Build 3-level nested structure: {main: {sub: [(subsub, item)]}}
    grouped: OrderedDict[str, OrderedDict[str, list]] = OrderedDict()
    for item in questions:
        main, sub, subsub = split_levels(item.number)
        grouped.setdefault(main, OrderedDict())
        grouped[main].setdefault(sub, []).append((subsub, item))

    group_list = list(grouped.items())
    for g_idx, (main_num, sub_dict) in enumerate(group_list):
        # Q.1
        story.append(Paragraph(f"Q.{main_num}", styles["q_number"]))
        story.append(Spacer(1, 4))

        for sub_label, subsub_list in sub_dict.items():
            if sub_label:
                # Q.1 A
                story.append(Paragraph(
                    f"&nbsp;&nbsp;&nbsp;&nbsp;{sub_label}",
                    styles["q_number"],
                ))
                story.append(Spacer(1, 2))

            for subsub_label, item in subsub_list:
                q_safe = item.question.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
                if subsub_label:
                    # Q.1 A a
                    label_str = f"&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;{subsub_label})"
                    indent = 3.5 * cm
                elif sub_label:
                    label_str = ""
                    indent = 2.0 * cm
                else:
                    label_str = ""
                    indent = 0.5 * cm

                num_para  = Paragraph(label_str, styles["q_number"])
                text_para = Paragraph(q_safe, ParagraphStyle(
                    "QTextDyn", parent=styles["q_text"], leftIndent=indent
                ))
                tbl = Table([[num_para, text_para]],
                    colWidths=[indent, None], hAlign="LEFT")
                tbl.setStyle(TableStyle([
                    ("VALIGN",       (0,0),(-1,-1),"TOP"),
                    ("LEFTPADDING",  (0,0),(-1,-1), 0),
                    ("RIGHTPADDING", (0,0),(-1,-1), 0),
                    ("TOPPADDING",   (0,0),(-1,-1), 0),
                    ("BOTTOMPADDING",(0,0),(-1,-1), 6),
                ]))
                story.append(tbl)

        if g_idx < len(group_list) - 1:
            story.append(HRFlowable(
                width="100%", thickness=0.3,
                color=colors.HexColor("#e0e0e0"),
                spaceBefore=6, spaceAfter=10,
            ))

    # ── Footer note ───────────────────────────────────────────────────────────
    story.append(Spacer(1, 20))
    story.append(HRFlowable(width="100%", thickness=0.5,
                             color=colors.HexColor("#cccccc"), spaceAfter=6))
    story.append(Paragraph(
        "— End of Question Paper —",
        ParagraphStyle("Footer", fontSize=9, alignment=1,
                       textColor=colors.HexColor("#888888")),
    ))

    doc.build(story)
    logger.info(f"PDF created at: {output_path}")
    return output_path
