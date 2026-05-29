import re
from collections import OrderedDict
from typing import Optional

from models.schemas import AnswerItem
from utils.logger import get_logger

logger = get_logger(__name__)

# After post-processing, only these labels arrive here
_MAIN_RE    = re.compile(r"^Q\.(\d+)$")
_SECTION_RE = re.compile(r"^([A-D])\.$")
_SUB_RE     = re.compile(r"^([a-d])\)$")
_CONT_RE    = re.compile(r"^CONTINUATION$", re.IGNORECASE)


def _classify(label: str) -> tuple[str, str]:
    """Returns (type, value): type in main/section/subpart/continuation/noise"""
    label = label.strip()
    m = _MAIN_RE.match(label)
    if m: return "main", m.group(1)
    m = _SECTION_RE.match(label)
    if m: return "section", m.group(1)
    m = _SUB_RE.match(label)
    if m: return "subpart", m.group(1)
    if _CONT_RE.match(label): return "continuation", ""
    return "noise", ""


def _key(main: str, section: str, subpart: str) -> str:
    k = main
    if section: k += section
    if subpart: k += subpart
    return k


def parse_answers(raw_text: str) -> list[AnswerItem]:
    if not raw_text or "NO_CONTENT" in raw_text.upper():
        return []

    raw_text = raw_text.replace("\r\n", "\n")
    blocks = re.split(r"\n\s*-{3,}\s*\n?", raw_text)

    answers: OrderedDict[str, str] = OrderedDict()
    cur_main: Optional[str] = None
    cur_sec:  Optional[str] = None
    cur_sub:  Optional[str] = None
    last_key: Optional[str] = None

    for idx, block in enumerate(blocks):
        block = block.strip()
        if not block:
            continue

        num_m  = re.search(r"ANSWER_NUMBER\s*:\s*(.+)", block, re.IGNORECASE)
        text_m = re.search(r"ANSWER_TEXT\s*:\s*([\s\S]+)", block, re.IGNORECASE)

        if not text_m:
            continue

        text = text_m.group(1).strip()
        if len(text) < 5:
            continue

        raw_label = num_m.group(1).strip() if num_m else ""
        ltype, lval = _classify(raw_label)

        if ltype == "main":
            cur_main = lval
            cur_sec  = None
            cur_sub  = None

        elif ltype == "section" and cur_main:
            cur_sec = lval
            cur_sub = None

        elif ltype == "subpart" and cur_main:
            cur_sub = lval

        elif ltype in ("continuation", "noise"):
            if last_key and last_key in answers:
                if text not in answers[last_key]:
                    answers[last_key] += "\n\n" + text
            else:
                logger.warning(f"Block #{idx} '{raw_label}' skipped — no prior answer")
            continue

        if not cur_main:
            logger.warning(f"Block #{idx} skipped — no main question seen yet")
            continue

        key = _key(cur_main, cur_sec or "", cur_sub or "")
        last_key = key

        if key in answers:
            if text not in answers[key]:
                answers[key] += "\n\n" + text
        else:
            answers[key] = text

    result = [AnswerItem(number=k, text=v.strip()) for k, v in answers.items()]
    logger.info(f"Parsed {len(result)} answers")
    return result
