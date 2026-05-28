import re
from collections import OrderedDict
from typing import Optional

from models.schemas import AnswerItem
from utils.logger import get_logger

logger = get_logger(__name__)

# ── Number normalization ───────────────────────────────────────────────────────
# Handles all formats:
#   Q1, Q1A, Q.1(a), 1A, 1(A), 4.(A), Section-A Q1,
#   PART-B Q2, (i), (ii), roman numerals, 1(a)(i), A1, B2

# Roman numeral map
ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5,
         "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10}

# Primary: Q1A, Q1(A), Q.1(a), 1A, 1(A), 4.(A), 1(a)(i)
PRIMARY_RE = re.compile(
    r"^(?:(?:section|part)[\s\-:]*[a-z][\s\-:]*)??"   # optional Section-A / Part-B
    r"(?:Q(?:uestion)?[\s.\-:]*)?"                      # optional Q/Question
    r"(\d+)"                                            # main number
    r"[\s.()\[\]-]*"                                    # separators
    r"([A-Za-z])?"                                      # optional sub-part letter
    r"[\s.()\[\]-]*"                                    # separators
    r"([ivxIVX]+)?",                                    # optional roman sub-sub
    re.IGNORECASE,
)

# Section-style: "Section A", "Part B", "SECTION-A Q1"
SECTION_RE = re.compile(
    r"^(?:section|part)[\s\-:]*([A-Za-z\d]+)",
    re.IGNORECASE,
)

# Sub-part only: (a), (b), (i), (ii), a), b)
SUB_ONLY_RE = re.compile(
    r"^[\(\[]?\s*([A-Za-z]|i{1,3}|iv|vi{0,3}|ix|x)\s*[\)\]]?$",
    re.IGNORECASE,
)

# A1, B2 style
ALPHA_NUM_RE = re.compile(r"^([A-Za-z])(\d+)$")


def normalize_number(raw: str, last_main: Optional[str] = None) -> tuple[str, str]:
    """
    Returns (main, sub) normalized.
    Examples:
        "Q1A"        → ("1", "A")
        "1(a)(i)"    → ("1", "A")
        "Section-A"  → ("A", "")
        "(ii)"       → (last_main, "II") if last_main else ("ii", "")
        "A1"         → ("A1", "")
        "CONTINUATION" → ("CONTINUATION", "")
    """
    raw = raw.strip()

    # clean OCR noise
    raw = re.sub(r"[|;'\u2019\u2018]", "", raw).strip()

    if not raw:
        return last_main or "?", ""

    if raw.upper() == "CONTINUATION":
        return last_main or "CONTINUATION", ""

    # Sub-part only: (a), (b), (i), (ii)
    sub_m = SUB_ONLY_RE.match(raw)
    if sub_m and last_main:
        sub = sub_m.group(1).upper()
        # convert roman to letter if needed
        if sub.lower() in ROMAN:
            sub = str(ROMAN[sub.lower()])
        return last_main, sub

    # Section/Part style
    sec_m = SECTION_RE.match(raw)
    if sec_m:
        return sec_m.group(1).upper(), ""

    # A1, B2 style
    an_m = ALPHA_NUM_RE.match(raw)
    if an_m:
        return raw.upper(), ""

    # Primary pattern
    p_m = PRIMARY_RE.match(raw)
    if p_m:
        main = p_m.group(1) or ""
        sub  = (p_m.group(2) or "").upper()
        return main, sub

    return raw, ""


def build_normalized(main: str, sub: str) -> str:
    return f"{main}{sub}" if sub else main


# ── Parser ─────────────────────────────────────────────────────────────────────

def parse_answers(raw_text: str) -> list[AnswerItem]:
    """
    Universal subject-agnostic parser.

    Handles:
    - All question number formats
    - Section/Part based numbering
    - Roman numerals
    - Nested numbering 1(a)(i)
    - Continuation pages
    - Duplicate/multi-page merging
    - OCR noise cleanup
    """
    if not raw_text:
        return []

    if "NO_CONTENT" in raw_text.upper():
        return []

    raw_text = raw_text.replace("\r\n", "\n")

    blocks = re.split(r"\n\s*-{3,}\s*\n?", raw_text)

    # OrderedDict to preserve order and merge duplicates
    answers: OrderedDict[str, str] = OrderedDict()

    last_main: Optional[str] = None
    last_full: Optional[str] = None

    for idx, block in enumerate(blocks):
        block = block.strip()
        if not block:
            continue

        num_match  = re.search(r"ANSWER_NUMBER\s*:\s*(.+)", block, re.IGNORECASE)
        text_match = re.search(r"ANSWER_TEXT\s*:\s*([\s\S]+)", block, re.IGNORECASE)

        if not text_match:
            logger.warning(f"Missing ANSWER_TEXT in block #{idx}: {block[:80]}")
            continue

        text = text_match.group(1).strip()

        if len(text) < 5:
            logger.warning(f"Skipping short fragment in block #{idx}: {text[:40]}")
            continue

        raw_number = num_match.group(1).strip() if num_match else ""

        main, sub = normalize_number(raw_number, last_main)

        if not main:
            logger.warning(f"Could not normalize number: '{raw_number}', using last: {last_full}")
            if last_full:
                normalized = last_full
            else:
                continue
        else:
            normalized = build_normalized(main, sub)

        last_main = main
        last_full = normalized

        # Merge duplicates (multi-page continuation)
        if normalized in answers:
            if text not in answers[normalized]:
                answers[normalized] += "\n\n" + text
        else:
            answers[normalized] = text

    result = [AnswerItem(number=k, text=v.strip()) for k, v in answers.items()]
    logger.info(f"Parsed {len(result)} answers from raw text")
    return result
