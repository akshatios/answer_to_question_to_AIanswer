import os
import re
import shutil
from collections import OrderedDict
from pathlib import Path

from core.pdf_to_images import pdf_to_images
from core.vision_extractor import extract_answers_from_image
from core.answer_parser import parse_answers
from core.question.question_generator import generate_all_questions
from core.question.pdf_creator import create_question_pdf
from core.answer.answer_generator import generate_all_answers
from core.answer.answer_sheet_creator import create_answer_sheet_pdf
from models.schemas import AnswerItem, ProcessingStatus
from utils.job_store import job_store
from utils.logger import get_logger

logger = get_logger(__name__)


def _extract_answers_from_pdf(job_id: str, pdf_path: str, pdf_label: str) -> list[AnswerItem]:
    """Extract and parse all answers from a single PDF."""
    logger.info(f"[{job_id}] Processing {pdf_label}")
    images = pdf_to_images(pdf_path)
    logger.info(f"[{job_id}] {pdf_label}: {len(images)} pages")

    raw_texts = []
    last_answer_number = None
    for i, img_bytes in enumerate(images):
        job_store.update(job_id, message=f"[{pdf_label}] Extracting page {i+1}/{len(images)}...")
        raw = extract_answers_from_image(img_bytes, last_answer_number=last_answer_number)
        raw_texts.append(raw)
        page_answers = parse_answers(raw)
        if page_answers:
            last_answer_number = page_answers[-1].number

    all_answers = []
    for raw in raw_texts:
        all_answers.extend(parse_answers(raw))

    # Merge consecutive same-number answers (multi-page)
    merged: list[AnswerItem] = []
    for answer in all_answers:
        if merged and merged[-1].number == answer.number:
            merged[-1].text += "\n\n" + answer.text
            logger.info(f"[{job_id}] Merged continuation of {answer.number} in {pdf_label}")
        else:
            merged.append(answer)

    logger.info(f"[{job_id}] {pdf_label}: extracted {len(merged)} answers")
    return merged


def _natural_sort_key(number: str) -> tuple:
    """Sort '1A', '2B', '10A' correctly as numbers not strings."""
    parts = re.split(r"(\d+)", number)
    return tuple(int(p) if p.isdigit() else p.lower() for p in parts)


def _merge_across_pdfs(pdf_answers: list[list[AnswerItem]]) -> list[AnswerItem]:
    """
    Cross-PDF merge:
    - Collect all unique answer numbers across all PDFs.
    - Keep the BEST (longest) answer for each number.
    - Sort in natural order.
    """
    merged: dict[str, AnswerItem] = {}

    for pdf_idx, answers in enumerate(pdf_answers):
        for answer in answers:
            if answer.number not in merged:
                merged[answer.number] = answer
                logger.info(f"Answer {answer.number} found in PDF-{pdf_idx+1}")
            else:
                if len(answer.text) > len(merged[answer.number].text):
                    merged[answer.number] = answer
                    logger.info(f"Answer {answer.number} replaced with better version from PDF-{pdf_idx+1}")

    return sorted(merged.values(), key=lambda a: _natural_sort_key(a.number))


def _renumber_sequentially(answers: list[AnswerItem]) -> list[AnswerItem]:
    """
    Discard all OCR-derived labels and assign clean sequential numbers.
    Stops at MAX_QUESTIONS main questions (default 5).
    """
    if not answers:
        return []

    max_q = int(os.getenv("MAX_QUESTIONS", "5"))

    renumbered = []
    main_counter    = 0
    section_counter = 0
    subpart_counter = 0

    prev_main    = None
    prev_section = None

    for item in answers:
        num = item.number
        m = re.match(r"^(\d+)([A-Z]?)([a-z]?)$", num)
        if m:
            raw_main    = m.group(1)
            raw_section = m.group(2)
            raw_subpart = m.group(3)
        else:
            raw_main    = num
            raw_section = ""
            raw_subpart = ""

        if raw_main != prev_main:
            main_counter += 1
            section_counter = 0
            subpart_counter = 0
            prev_main    = raw_main
            prev_section = None

        # Stop if we exceed max allowed questions
        if main_counter > max_q:
            logger.info(f"Stopping at Q.{max_q} — skipping {item.number}")
            continue

        if raw_section and raw_section != prev_section:
            section_counter += 1
            subpart_counter = 0
            prev_section = raw_section

        if raw_subpart:
            subpart_counter += 1

        section_letter = chr(ord('A') + section_counter - 1) if section_counter > 0 else ""
        subpart_letter = chr(ord('a') + subpart_counter - 1) if subpart_counter > 0 else ""

        new_number = str(main_counter)
        if section_letter: new_number += section_letter
        if subpart_letter: new_number += subpart_letter

        renumbered.append(AnswerItem(number=new_number, text=item.text))
        logger.debug(f"Renumbered: {item.number!r} → {new_number!r}")

    logger.info(f"Sequential renumbering complete: {len(renumbered)} answers (max Q.{max_q})")
    return renumbered


def _run_common_steps(job_id: str, all_answers: list[AnswerItem]):
    """Steps: question generation + PDF building — shared by both pipelines."""

    # Sequential renumber — discard all OCR labels
    job_store.update(job_id, message="Renumbering answers sequentially...")
    all_answers = _renumber_sequentially(all_answers)

    job_store.update(job_id, total_answers=len(all_answers),
        message=f"Found {len(all_answers)} answers. Generating questions...")

    # Generate questions
    job_store.update(job_id, status=ProcessingStatus.GENERATING)
    logger.info(f"[{job_id}] Generating {len(all_answers)} questions")

    def on_q_progress(done: int):
        job_store.update(job_id, questions_generated=done,
            message=f"Generated {done}/{len(all_answers)} questions...")

    questions = generate_all_questions(all_answers, progress_callback=on_q_progress)

    # Build question PDF
    job_store.update(job_id, status=ProcessingStatus.BUILDING,
        message="Building question paper PDF...")
    output_path = str(Path("output_files") / "question" / f"{job_id}_questions.pdf")
    create_question_pdf(questions, output_path)
    logger.info(f"[{job_id}] Question PDF saved")

    # Generate answers
    job_store.update(job_id, message="Generating answer sheet...")

    def on_a_progress(done: int):
        job_store.update(job_id, answers_generated=done,
            message=f"Generated {done}/{len(questions)} answers...")

    answers = generate_all_answers(questions, progress_callback=on_a_progress)

    # Build answer sheet PDF
    job_store.update(job_id, message="Building answer sheet PDF...")
    answer_path = str(Path("output_files") / "answer" / f"{job_id}_answers.pdf")
    create_answer_sheet_pdf(answers, answer_path)
    logger.info(f"[{job_id}] Answer sheet PDF saved")

    job_store.update(job_id,
        status=ProcessingStatus.DONE,
        questions_generated=len(questions),
        answers_generated=len(answers),
        message=f"Done! {len(questions)} questions and answers generated.")
    logger.info(f"[{job_id}] Pipeline complete")


def run_pipeline(job_id: str, pdf_path: str):
    """Single PDF pipeline."""
    try:
        job_store.update(job_id, status=ProcessingStatus.EXTRACTING,
            message="Converting PDF pages to images...")
        all_answers = _extract_answers_from_pdf(job_id, pdf_path, "PDF-1")

        if not all_answers:
            raise ValueError("No answers could be extracted from the PDF.")

        job_store.update(job_id, status=ProcessingStatus.PARSING,
            message="Parsing complete. Generating questions...")
        _run_common_steps(job_id, all_answers)

    except Exception as exc:
        logger.error(f"[{job_id}] Pipeline failed: {exc}", exc_info=True)
        job_store.update(job_id, status=ProcessingStatus.FAILED,
            message="Processing failed.", error=str(exc))
    finally:
        shutil.rmtree(Path("temp_files") / job_id, ignore_errors=True)


def run_multi_pipeline(job_id: str, pdf_paths: list[str]):
    """
    Multi-PDF pipeline:
    1. Extract answers from each PDF independently.
    2. Cross-PDF merge: fill missing answers from subsequent PDFs.
    3. Sequential renumber: discard all OCR labels, assign clean Q.1/A./a) numbers.
    4. Generate questions + PDFs.
    """
    try:
        job_store.update(job_id, status=ProcessingStatus.EXTRACTING,
            message=f"Processing {len(pdf_paths)} PDFs...")

        pdf_answers: list[list[AnswerItem]] = []
        for idx, pdf_path in enumerate(pdf_paths):
            label = f"PDF-{idx+1}"
            job_store.update(job_id, message=f"Extracting {label} of {len(pdf_paths)}...")
            answers = _extract_answers_from_pdf(job_id, pdf_path, label)
            pdf_answers.append(answers)
            logger.info(f"[{job_id}] {label} done: {len(answers)} answers extracted")

        job_store.update(job_id, status=ProcessingStatus.PARSING,
            message="Merging answers across all PDFs...")
        all_answers = _merge_across_pdfs(pdf_answers)
        logger.info(f"[{job_id}] Cross-PDF merge complete: {len(all_answers)} unique answers")

        if not all_answers:
            raise ValueError("No answers could be extracted from any of the PDFs.")

        _run_common_steps(job_id, all_answers)

    except Exception as exc:
        logger.error(f"[{job_id}] Multi-pipeline failed: {exc}", exc_info=True)
        job_store.update(job_id, status=ProcessingStatus.FAILED,
            message="Processing failed.", error=str(exc))
    finally:
        shutil.rmtree(Path("temp_files") / job_id, ignore_errors=True)
