import os
import time
from typing import Optional, Callable

from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

from models.schemas import QuestionItem, AnswerSheetItem
from utils.logger import get_logger

logger = get_logger(__name__)

BATCH_SIZE  = int(os.getenv("BATCH_SIZE", "10"))
RETRY_LIMIT = int(os.getenv("RETRY_LIMIT", "3"))
RETRY_DELAY = float(os.getenv("RETRY_DELAY", "2.0"))

ANSWER_PROMPT = ChatPromptTemplate.from_template(
    """You are an expert university exam answer writer.

Write a complete, well-structured answer for the following exam question:

Question Number: {number}
Question: {question}

STRICT formatting rules — follow the style of a university exam answer sheet:

1. Start with the question number and topic heading (underlined in text using ---).
2. Write the answer in POINT-WISE format using numbered points (i), ii), iii)...) or roman numerals.
3. If the question asks for a DEFINITION — give a clear 2-3 line definition first, then elaborate.
4. If the question asks for ADVANTAGES / DISADVANTAGES — use two clearly labeled sections.
5. If the question asks to COMPARE two things — use a point-by-point comparison.
6. If the question asks for CAUSES / EFFECTS / IMPACTS — use labeled sub-sections.
7. If the question asks for a DIAGRAM — write "[DIAGRAM: <describe what diagram shows>]" on its own line, then label the parts below it.
8. If the question asks to STATE AND PROVE a theorem — write Statement: first, then Proof: with steps.
9. If the question asks for EXAMPLES — give 2-3 concrete examples after the explanation.
10. Keep each point concise (1-3 lines). Do NOT write long paragraphs.
11. End with a brief concluding line if appropriate.

Write the answer now:"""
)


def _build_chain():
    llm = ChatOpenAI(
        model=os.getenv("ANSWER_MODEL", "o4-mini"),
        api_key=os.getenv("OPENAI_API_KEY"),
        temperature=1,        # o-series models require temperature=1
        max_completion_tokens=1500,
    )
    return ANSWER_PROMPT | llm | StrOutputParser()


def _generate_single(chain, number: str, question: str) -> str:
    for attempt in range(1, RETRY_LIMIT + 1):
        try:
            result = chain.invoke({"number": number, "question": question})
            answer = result.strip()
            if len(answer) > 20:
                return answer
            logger.warning(f"Short answer for {number}, retrying ({attempt})")
        except Exception as exc:
            logger.error(f"Error generating answer for {number} (attempt {attempt}): {exc}")
            if attempt < RETRY_LIMIT:
                time.sleep(RETRY_DELAY * attempt)
    return f"[Answer generation failed for {number}]"


def generate_all_answers(
    questions: list[QuestionItem],
    progress_callback: Optional[Callable[[int], None]] = None,
) -> list[AnswerSheetItem]:
    chain = _build_chain()
    results: list[AnswerSheetItem] = []

    for i in range(0, len(questions), BATCH_SIZE):
        batch = questions[i: i + BATCH_SIZE]
        logger.info(f"Generating answers batch {i // BATCH_SIZE + 1} ({len(batch)} questions)")

        for q in batch:
            answer_text = _generate_single(chain, q.number, q.question)
            results.append(AnswerSheetItem(
                number=q.number,
                question=q.question,
                answer=answer_text,
            ))
            logger.debug(f"Generated answer for {q.number}: {answer_text[:80]}")

        if progress_callback:
            progress_callback(len(results))

        if i + BATCH_SIZE < len(questions):
            time.sleep(1.0)

    logger.info(f"Answer generation complete: {len(results)} answers")
    return results
