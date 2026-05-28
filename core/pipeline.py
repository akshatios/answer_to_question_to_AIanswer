import shutil
from pathlib import Path

from core.pdf_to_images import pdf_to_images
from core.vision_extractor import extract_answers_from_image
from core.answer_parser import parse_answers
from core.question.question_generator import generate_all_questions
from core.question.pdf_creator import create_question_pdf
from core.answer.answer_generator import generate_all_answers
from core.answer.answer_sheet_creator import create_answer_sheet_pdf
from models.schemas import ProcessingStatus
from utils.job_store import job_store
from utils.logger import get_logger

logger = get_logger(__name__)


def run_pipeline(job_id: str, pdf_path: str):
    """
    Full pipeline:
      PDF → Images → Vision OCR → Parse Answers → Generate Questions → Output PDF
    """
    try:
        # ── Step 1: PDF → images ──────────────────────────────────────────────
        job_store.update(job_id,
            status=ProcessingStatus.EXTRACTING,
            message="Converting PDF pages to images...")
        logger.info(f"[{job_id}] Converting PDF to images")
        images = pdf_to_images(pdf_path)
        logger.info(f"[{job_id}] {len(images)} pages found")

        # ── Step 2: Stateful Vision OCR per page ──────────────────────────
        raw_texts = []
        last_answer_number = None
        for i, img_bytes in enumerate(images):
            logger.info(f"[{job_id}] OCR on page {i+1}/{len(images)}")
            job_store.update(job_id,
                message=f"Extracting handwriting from page {i+1}/{len(images)}...")
            raw = extract_answers_from_image(img_bytes, last_answer_number=last_answer_number)
            raw_texts.append(raw)
            # Update state: track last seen answer number for next page context
            page_answers = parse_answers(raw)
            if page_answers:
                last_answer_number = page_answers[-1].number

        # ── Step 3: Parse & merge multi-page answers ──────────────────────
        job_store.update(job_id,
            status=ProcessingStatus.PARSING,
            message="Parsing answer numbers and text...")
        logger.info(f"[{job_id}] Parsing answers")

        all_answers = []
        for raw in raw_texts:
            all_answers.extend(parse_answers(raw))

        # Merge consecutive answers with the same number (multi-page answers)
        merged = []
        for answer in all_answers:
            if merged and merged[-1].number == answer.number:
                merged[-1].text += "\n" + answer.text
                logger.info(f"Merged continuation page into {answer.number}")
            else:
                merged.append(answer)
        all_answers = merged

        if not all_answers:
            raise ValueError("No answers could be extracted from the PDF.")

        job_store.update(job_id, total_answers=len(all_answers),
            message=f"Found {len(all_answers)} answers. Generating questions...")

        # ── Step 4: Generate questions ────────────────────────────────────────
        job_store.update(job_id, status=ProcessingStatus.GENERATING)
        logger.info(f"[{job_id}] Generating {len(all_answers)} questions")

        def on_progress(done: int):
            job_store.update(job_id,
                questions_generated=done,
                message=f"Generated {done}/{len(all_answers)} questions...")

        questions = generate_all_questions(all_answers, progress_callback=on_progress)

        # ── Step 5: Build question PDF ─────────────────────────────────────
        job_store.update(job_id,
            status=ProcessingStatus.BUILDING,
            message="Building question paper PDF...")
        logger.info(f"[{job_id}] Building question PDF")

        output_path = str(Path("output_files") / "question" / f"{job_id}_questions.pdf")
        create_question_pdf(questions, output_path)

        # ── Step 6: Generate answers ──────────────────────────────────────────
        job_store.update(job_id, message="Generating answer sheet...")
        logger.info(f"[{job_id}] Generating answers for {len(questions)} questions")

        def on_answer_progress(done: int):
            job_store.update(job_id,
                answers_generated=done,
                message=f"Generated {done}/{len(questions)} answers...")

        answers = generate_all_answers(questions, progress_callback=on_answer_progress)

        # ── Step 7: Build answer sheet PDF ────────────────────────────────────
        job_store.update(job_id, message="Building answer sheet PDF...")
        logger.info(f"[{job_id}] Building answer sheet PDF")

        answer_path = str(Path("output_files") / "answer" / f"{job_id}_answers.pdf")
        create_answer_sheet_pdf(answers, answer_path)

        # ── Done ──────────────────────────────────────────────────────────────
        job_store.update(job_id,
            status=ProcessingStatus.DONE,
            questions_generated=len(questions),
            answers_generated=len(answers),
            message=f"Done! {len(questions)} questions and answers generated.")
        logger.info(f"[{job_id}] Pipeline complete")

    except Exception as exc:
        logger.error(f"[{job_id}] Pipeline failed: {exc}", exc_info=True)
        job_store.update(job_id,
            status=ProcessingStatus.FAILED,
            message="Processing failed.",
            error=str(exc))
    finally:
        # Clean up temp files
        temp_dir = Path("temp_files") / job_id
        if temp_dir.exists():
            shutil.rmtree(temp_dir, ignore_errors=True)
