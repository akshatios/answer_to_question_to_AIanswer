import base64
import os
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
You are an expert handwritten answer-sheet extraction engine.

The image is ONE PAGE from a university or school examination answer booklet.
The subject may be ANYTHING: maths, physics, chemistry, biology, engineering,
law, management, english, programming, statistics, or any other subject.

Your task is to extract ALL handwritten answer content from this page with maximum accuracy.

IMPORTANT RULES:

1. Detect answer/question numbers EXACTLY as written.
   Possible formats include:
   Q1, Q1A, Q.1(a), 1(A), 2b, 3., 4), A1, B2, Section-A Q1,
   (i), (ii), (iii), 1(a)(i), PART-B Q2, roman numerals, etc.
   Preserve the ORIGINAL format exactly. Do NOT normalize labels.

2. If the page continues an answer from the previous page and NO NEW LABEL is written:
   - Use the LAST SEEN answer number provided in context below.
   - If no context and no label exists anywhere on the page, output:
     ANSWER_NUMBER: CONTINUATION

3. Ignore ALL printed template content:
   headers, footers, page numbers, watermarks, barcodes,
   supervisor sections, ruled margins, blank answer lines.

4. Extract ALL handwritten content including:
   paragraphs, bullet points, numbered lists,
   equations, formulas, derivations, matrices, determinants,
   diagrams (describe briefly), graphs, tables,
   code snippets, symbols, chemical structures,
   mathematical notation, vectors, logic gates, circuits, flowcharts.

5. If a diagram/graph/figure exists:
   - Preserve all nearby labels and text.
   - Add a brief description: [DIAGRAM: <what it shows>]

6. Preserve original answer order. Do NOT summarize. Do NOT correct grammar.
   Do NOT rewrite equations. NEVER invent missing text.

7. If the page is blank or contains no handwritten answer, return exactly:
   NO_CONTENT

OUTPUT FORMAT — use EXACTLY this, no deviation:

ANSWER_NUMBER: <label>
ANSWER_TEXT:
<full answer text>

---

Repeat for every answer found on the page.
Do NOT add explanations, markdown, or code fences.
"""


def extract_answers_from_image(
    image_bytes: bytes,
    last_answer_number: Optional[str] = None,
) -> str:
    """
    Extract answers from one handwritten answer-sheet page.
    Passes last_answer_number as context for continuation pages.
    """
    b64 = base64.b64encode(image_bytes).decode("utf-8")

    # Build stateful context hint
    context = ""
    if last_answer_number:
        context = (
            f"\nCONTEXT: The previous page ended with answer number: {last_answer_number}. "
            f"If this page has no new label, continue using: {last_answer_number}\n"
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
                        "You are a precise OCR extraction engine specialized in "
                        "handwritten university answer books across ALL subjects."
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

        logger.debug(f"Vision extraction raw output:\\n{result[:300]}...")
        return result.strip()

    except Exception as e:
        logger.exception(f"Vision extraction failed: {e}")
        return "NO_CONTENT"
