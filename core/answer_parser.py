import re
from models.schemas import AnswerItem
from utils.logger import get_logger

logger = get_logger(__name__)

# Matches: Q1A, Q1B, Q2A, Q1(A), 1(A), 1A, Q.1(a), 2a, 2b, etc.
# Groups: (main_num, sub_part)
NUMBER_RE = re.compile(
    r"^[Qq]\.?\s*(\d+)\s*[.(\[]?\s*([A-Za-z])\]?\)?$"  # Q1A, Q1B, Q2A, Q1(A)
    r"|^(\d+)\s*[.(\[]?\s*([A-Za-z])\]?\)?$"            # 1A, 1(A), 1B
    r"|^[Qq]\.?\s*(\d+)$"                                # Q1, Q2 (no sub-part)
    r"|^(\d+)\.?$",                                       # 1., 2.
    re.IGNORECASE,
)


def normalize_number(raw: str) -> tuple[str, str]:
    """
    Returns (main, sub) e.g. ("1", "A"), ("2", "B"), ("3", "").
    """
    raw = raw.strip()
    m = NUMBER_RE.match(raw)
    if m:
        g = m.groups()
        # Q1A / Q1(A)
        if g[0] and g[1]:
            return g[0], g[1].upper()
        # 1A / 1(A)
        if g[2] and g[3]:
            return g[2], g[3].upper()
        # Q1 (no sub)
        if g[4]:
            return g[4], ""
        # 1.
        if g[5]:
            return g[5], ""
    # fallback: return raw as main, no sub
    return raw, ""


def parse_answers(raw_text: str) -> list[AnswerItem]:
    if not raw_text or "NO_CONTENT" in raw_text:
        return []

    answers: list[AnswerItem] = []
    blocks = re.split(r"\n\s*---+\s*\n?", raw_text.strip())

    for block in blocks:
        block = block.strip()
        if not block:
            continue

        num_match  = re.search(r"ANSWER_NUMBER\s*:\s*(.+)", block, re.IGNORECASE)
        text_match = re.search(
            r"ANSWER_TEXT\s*:\s*([\s\S]+?)(?:\nANSWER_NUMBER|\Z)", block, re.IGNORECASE
        )

        if not num_match or not text_match:
            logger.warning(f"Could not parse block:\n{block[:120]}")
            continue

        raw_number = num_match.group(1).strip()
        text       = text_match.group(1).strip()

        if len(text) < 10:
            logger.warning(f"Answer text too short for {raw_number}, skipping.")
            continue

        main, sub = normalize_number(raw_number)
        # Store normalized as "1A", "1B", "2A" etc. for easy grouping
        normalized = f"{main}{sub}" if sub else main
        answers.append(AnswerItem(number=normalized, text=text))

    logger.info(f"Parsed {len(answers)} answers from raw text")
    return answers
