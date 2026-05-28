import base64
import os

from openai import OpenAI
from utils.logger import get_logger

logger = get_logger(__name__)
_client = None


def get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    return _client

EXTRACTION_PROMPT = """
You are an expert at reading handwritten university exam answer sheets.

This image is one page of a handwritten answer sheet.
Your job is to carefully extract every answer written on this page.

Rules:
- Detect the question number EXACTLY as written on the page.
  Common formats: Q1A, Q1B, Q1C ... Q1H, Q2A, Q2B ... Q2H, Q3A, Q3B, etc.
  Sub-parts can be ANY letter A through Z (not just A, B, C).
  Also handle: 1(A), 1(H), Q.1(a), 2a, 2h, etc.
  PRESERVE the exact format — do NOT rewrite, merge, or normalize it.
- If a page continues an answer from the previous page with no new question label,
  use the same question number as the last seen label on this page.
- Copy the full answer text exactly as written, including theorem names,
  proofs, formulas, or mathematical notation.
- If the page has no answer content (blank or cover page), return exactly: NO_CONTENT

Output format — repeat this block for every answer found:
ANSWER_NUMBER: <exact label as written, e.g. Q1A or Q1H or Q2B>
ANSWER_TEXT: <complete answer text>
---

Do NOT add any extra commentary. Only output the blocks above.
"""


def extract_answers_from_image(image_bytes: bytes) -> str:
    """
    Send one page image to GPT-5.4 vision and return raw extraction text.
    """
    b64 = base64.b64encode(image_bytes).decode("utf-8")

    response = get_client().chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "gpt-5.4"),
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{b64}",
                            "detail": "high",   # use high-res mode for handwriting
                        },
                    },
                    {"type": "text", "text": EXTRACTION_PROMPT},
                ],
            }
        ],
        max_completion_tokens=3000,
        temperature=0,   # deterministic extraction
    )

    result = response.choices[0].message.content
    logger.debug(f"Vision extraction raw output:\n{result[:300]}...")
    return result
