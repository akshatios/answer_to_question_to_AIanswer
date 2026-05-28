"""
Run with:  pytest tests/ -v
"""
import pytest
from unittest.mock import MagicMock, patch

from core.answer_parser import parse_answers
from core.pdf_creator import create_question_pdf
from models.schemas import AnswerItem, QuestionItem


# ── Answer Parser ─────────────────────────────────────────────────────────────

class TestAnswerParser:
    def test_parses_single_answer(self):
        raw = """ANSWER_NUMBER: a)
ANSWER_TEXT: Every bounded infinite set in R has a cluster point. This is proved by bisecting the interval repeatedly.
---"""
        answers = parse_answers(raw)
        assert len(answers) == 1
        assert answers[0].number == "a)"
        assert "bounded" in answers[0].text

    def test_parses_multiple_answers(self):
        raw = """ANSWER_NUMBER: a)
ANSWER_TEXT: First answer text here.
---
ANSWER_NUMBER: b)
ANSWER_TEXT: Second answer text here with more content.
---"""
        answers = parse_answers(raw)
        assert len(answers) == 2
        assert answers[1].number == "b)"

    def test_returns_empty_on_no_content(self):
        assert parse_answers("NO_CONTENT") == []
        assert parse_answers("") == []

    def test_skips_short_text(self):
        raw = """ANSWER_NUMBER: a)
ANSWER_TEXT: ok
---"""
        answers = parse_answers(raw)
        assert len(answers) == 0


# ── PDF Creator ───────────────────────────────────────────────────────────────

class TestPdfCreator:
    def test_creates_pdf_file(self, tmp_path):
        questions = [
            QuestionItem(number="a)", question="State and prove the Bolzano-Weierstrass theorem.", original_answer="dummy"),
            QuestionItem(number="b)", question="Define a cluster point with examples.", original_answer="dummy"),
        ]
        out = str(tmp_path / "test_output.pdf")
        result = create_question_pdf(questions, out)

        import os
        assert os.path.exists(result)
        assert os.path.getsize(result) > 1000   # non-trivial file


# ── Question Generator (mocked) ───────────────────────────────────────────────

class TestQuestionGenerator:
    @patch("core.question_generator.ChatOpenAI")
    def test_generates_questions(self, mock_llm_cls):
        mock_chain_result = MagicMock()
        mock_chain_result.content = "State and prove the Bolzano-Weierstrass theorem."

        mock_llm = MagicMock()
        mock_llm.__or__ = MagicMock(return_value=mock_llm)
        mock_llm.invoke = MagicMock(return_value=mock_chain_result)
        mock_llm_cls.return_value = mock_llm

        from core.question_generator import generate_all_questions
        answers = [AnswerItem(number="a)", text="Every bounded infinite set in R has a cluster point.")]

        # Patch the chain invoke directly
        with patch("core.question_generator._generate_single",
                   return_value="State and prove the Bolzano-Weierstrass theorem."):
            results = generate_all_questions(answers)

        assert len(results) == 1
        assert "Bolzano" in results[0].question
