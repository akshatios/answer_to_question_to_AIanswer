import os
import time
from typing import Callable, Optional

from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

from models.schemas import AnswerItem, QuestionItem
from utils.logger import get_logger

logger = get_logger(__name__)

BATCH_SIZE  = int(os.getenv("BATCH_SIZE", "10"))
RETRY_LIMIT = int(os.getenv("RETRY_LIMIT", "3"))
RETRY_DELAY = float(os.getenv("RETRY_DELAY", "2.0"))


QUESTION_PROMPT = ChatPromptTemplate.from_template(
    """You are an expert university exam question setter.

A student has written the following answer for question {number}:

\"\"\"
{answer_text}
\"\"\"

Task:
- Read the answer carefully and understand the academic concept it addresses.
- Write ONE precise exam question that this answer perfectly and completely answers.
- Match the academic level and subject domain of the answer.
- If the answer contains a theorem statement and proof, the question must ask to
  "State and prove the [theorem name]."
- If the answer contains a definition plus examples, ask to "Define [concept] with examples."
- Do NOT include the answer in the question.
- Return ONLY the question text. No preamble, no numbering, no extra lines.
"""
)


def _build_chain() -> object:
    llm = ChatOpenAI(
        model=os.getenv("QUESTION_MODEL", os.getenv("OPENAI_MODEL", "gpt-4o")),
        api_key=os.getenv("OPENAI_API_KEY"),
        temperature=0.3,
        max_completion_tokens=300,
    )
    return QUESTION_PROMPT | llm | StrOutputParser()


def _generate_single(
    chain, number: str, answer_text: str
) -> str:
    """Generate one question with retry logic."""
    for attempt in range(1, RETRY_LIMIT + 1):
        try:
            result = chain.invoke({
                "number": number,
                "answer_text": answer_text,
            })
            question = result.strip()
            if len(question) > 10:
                return question
            logger.warning(f"Short question for {number}, retrying ({attempt})")
        except Exception as exc:
            logger.error(f"Error generating Q for {number} (attempt {attempt}): {exc}")
            if attempt < RETRY_LIMIT:
                time.sleep(RETRY_DELAY * attempt)
    return f"[Generation failed for answer {number}]"


def generate_all_questions(
    answers: list[AnswerItem],
    progress_callback: Optional[Callable[[int], None]] = None,
) -> list[QuestionItem]:
    """
    Generate questions for all answers.
    Processes in BATCH_SIZE chunks; calls progress_callback after each chunk.
    """
    chain = _build_chain()
    results: list[QuestionItem] = []

    for i in range(0, len(answers), BATCH_SIZE):
        batch = answers[i : i + BATCH_SIZE]
        logger.info(
            f"Processing batch {i//BATCH_SIZE + 1} "
            f"({len(batch)} answers, total so far: {i})"
        )

        for answer in batch:
            question_text = _generate_single(chain, answer.number, answer.text)
            results.append(QuestionItem(
                number=answer.number,
                question=question_text,
                original_answer=answer.text,
            ))
            logger.debug(f"Generated Q for {answer.number}: {question_text[:80]}")

        if progress_callback:
            progress_callback(len(results))

        # Small cooldown between batches to respect rate limits
        if i + BATCH_SIZE < len(answers):
            time.sleep(1.0)

    logger.info(f"Question generation complete: {len(results)} questions")
    return results
