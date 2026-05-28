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

    # Group by main number: "1A","1B" -> key "1"; "2A","2B" -> key "2"; "3" -> key "3"
    grouped: OrderedDict[str, list[tuple[str, QuestionItem]]] = OrderedDict()
    for item in questions:
        m = _re.match(r"^(\d+)([A-Za-z]?)$", item.number.strip())
        if m:
            main, sub = m.group(1), m.group(2).upper()
        else:
            main, sub = item.number.strip(), ""
        grouped.setdefault(main, []).append((sub, item))

    group_list = list(grouped.items())
    for g_idx, (main_num, parts) in enumerate(group_list):
        has_subparts = len(parts) > 1 or (len(parts) == 1 and parts[0][0] != "")

        if has_subparts:
            story.append(Paragraph(f"Q.{main_num}", styles["q_number"]))
            story.append(Spacer(1, 4))

            for sub_label, item in parts:
                label = f"({sub_label})" if sub_label else ""
                sub_num_para  = Paragraph(label, styles["q_number"])
                sub_text_para = Paragraph(item.question, styles["q_text"])

                sub_table = Table(
                    [[sub_num_para, sub_text_para]],
                    colWidths=[1.5 * cm, None],
                    hAlign="LEFT",
                )
                sub_table.setStyle(TableStyle([
                    ("VALIGN",       (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING",  (0, 0), (0, 0),  18),
                    ("LEFTPADDING",  (1, 0), (1, 0),  4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING",   (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING",(0, 0), (-1, -1), 6),
                ]))
                story.append(sub_table)
        else:
            _, item = parts[0]
            num_para  = Paragraph(f"Q.{main_num}", styles["q_number"])
            text_para = Paragraph(item.question, styles["q_text"])

            table = Table(
                [[num_para, text_para]],
                colWidths=[1.2 * cm, None],
                hAlign="LEFT",
            )
            table.setStyle(TableStyle([
                ("VALIGN",      (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING",(0, 0), (-1, -1), 0),
                ("TOPPADDING",  (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING",(0, 0), (-1, -1), 0),
            ]))
            story.append(table)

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
