import base64
import os
import re
from typing import Optional

from openai import OpenAI
from utils.logger import get_logger

logger = get_logger(__name__)

_client: Optional[OpenAI] = None


def get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    return _client


EXTRACTION_PROMPT = """
You are a handwritten answer-book extraction engine.

CRITICAL RULE:
Never invent answer numbers.
Only extract labels that are CLEARLY visible in handwriting.

VALID LABELS ONLY:
  Q.1  Q.2  Q.3  Q.4  Q.5
  A.   B.   C.   D.
  a)   b)   c)   d)

INVALID LABELS (never output these):
  Q.Q13B  Q.Q13  Q.Q3F  Q.h)  Q.B.2A  Q.(Q3A)  Q.(n.5)

If OCR confidence is low — DO NOT GUESS.
Use: ANSWER_NUMBER: CONTINUATION

NORMALIZATION RULES:
  Q1 / Q 1 / 1        → Q.1
  Q2 / Q 2 / 2        → Q.2
  Q3 / Q 3 / 3        → Q.3
  Q4 / Q 4 / 4        → Q.4
  Q5 / Q 5 / 5        → Q.5
  A  / A)             → A.
  B  / B)             → B.
  C  / C)             → C.
  D  / D)             → D.
  a  / a)             → a)
  b  / b)             → b)
  c  / c)             → c)
  d  / d)             → d)

If answer continues on next page with no new label:
  ANSWER_NUMBER: CONTINUATION

If page is blank or no handwritten content:
  NO_CONTENT

OUTPUT FORMAT — use EXACTLY this:

ANSWER_NUMBER: Q.1
ANSWER_TEXT:
<full answer text>

---

ANSWER_NUMBER: A.
ANSWER_TEXT:
<full answer text>

---

ANSWER_NUMBER: a)
ANSWER_TEXT:
<full answer text>

---

Do NOT add explanations, markdown, or code fences.
"""

# ── Post-processing validator ──────────────────────────────────────────────────

_MAX_Q = int(os.getenv("MAX_QUESTIONS", "5"))

_VALID_MAIN    = re.compile(r"^Q\.(\d+)$")
_VALID_SECTION = re.compile(r"^[A-D]\.$")
_VALID_SUB     = re.compile(r"^[a-d]\)$")


def normalize_label(raw: str) -> str:
    """
    Post-processing validator.
    Converts any OCR label to a clean standard form or CONTINUATION.

    Valid outputs: Q.1–Q.5, A., B., C., D., a), b), c), d), CONTINUATION
    """
    label = raw.strip()
    label = re.sub(r"\s+", "", label)  # remove all spaces

    if not label:
        return "CONTINUATION"

    if label.upper() == "CONTINUATION":
        return "CONTINUATION"

    # Safety filter: too many letters = noise (Q.Q13B, Q.B.2A, Q.h))
    if len(re.findall(r"[A-Za-z]", label)) > 2:
        return "CONTINUATION"

    # Safety filter: complex brackets = noise (Q.(n.5), Q.(Q3A))
    if re.search(r"[()[\]]", label) and not re.match(r"^[a-d]\)$", label):
        return "CONTINUATION"

    # Main question: Q1, Q.1, Q 1, 1, 2 ... 5
    m = re.match(r"^Q?\.?(\d+)$", label, re.IGNORECASE)
    if m:
        n = int(m.group(1))
        if 1 <= n <= _MAX_Q:
            return f"Q.{n}"
        return "CONTINUATION"  # out of range (page numbers etc.)

    # Section: A, A., A), B, B., B) → A., B., C., D.
    m = re.match(r"^([A-D])[.)]?$", label)
    if m:
        return m.group(1) + "."

    # Subpart: a, a), b, b) → a), b), c), d)
    m = re.match(r"^([a-d])[.)]?$", label)
    if m:
        return m.group(1) + ")"

    return "CONTINUATION"


def _post_process(raw_output: str) -> str:
    """
    Run normalize_label() on every ANSWER_NUMBER line in GPT output.
    Replaces invalid labels with CONTINUATION in-place.
    """
    lines = raw_output.splitlines()
    result = []
    for line in lines:
        m = re.match(r"^(ANSWER_NUMBER\s*:\s*)(.+)$", line, re.IGNORECASE)
        if m:
            prefix    = m.group(1)
            raw_label = m.group(2).strip()
            clean     = normalize_label(raw_label)
            if clean != raw_label:
                logger.debug(f"Label normalized: '{raw_label}' → '{clean}'")
            result.append(prefix + clean)
        else:
            result.append(line)
    return "\n".join(result)


def extract_answers_from_image(
    image_bytes: bytes,
    last_answer_number: Optional[str] = None,
) -> str:
    b64 = base64.b64encode(image_bytes).decode("utf-8")

    context = ""
    if last_answer_number:
        context = (
            f"\nCONTEXT: Previous page ended with: {last_answer_number}. "
            f"If this page has no new label, use CONTINUATION.\n"
        )

    try:
        response = get_client().chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4.1"),
            temperature=0,
            max_completion_tokens=4000,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a precise OCR extraction engine for "
                        "handwritten university answer books."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{b64}",
                                "detail": "high",
                            },
                        },
                        {"type": "text", "text": EXTRACTION_PROMPT + context},
                    ],
                },
            ],
        )

        result = response.choices[0].message.content
        if not result:
            logger.warning("Empty extraction result from vision model")
            return "NO_CONTENT"

        # Post-process: normalize all labels
        result = _post_process(result.strip())
        logger.debug(f"Vision extraction done, post-processed output length: {len(result)}")
        return result

    except Exception as e:
        logger.exception(f"Vision extraction failed: {e}")
        return "NO_CONTENT"
