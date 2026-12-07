import pytest
from app.ml.assignment_evaluation import (
    AssignmentEvaluationEngine,
    AssignmentEvaluationInput,
    AttachmentContent,
)
from app.core.config import settings
from app.ml.assignment_evaluation.evaluator import AssignmentRubricEvaluator


@pytest.fixture(autouse=True)
def _no_gemini(monkeypatch):
    # These tests cover parsing and heuristic scoring; another test module
    # loading .env must not turn them into live Gemini calls.
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)


def test_assignment_engine_extracts_scores_and_flags_similarity():
    engine = AssignmentEvaluationEngine()

    request = AssignmentEvaluationInput(
        assignment_id="assignment-1",
        title="Photosynthesis summary",
        description="Explain photosynthesis, chlorophyll, sunlight, oxygen, and glucose.",
        instructions="Include the main steps and explain why sunlight is important.",
        submission_id="submission-1",
        student_id="student-1",
        student_comment="Here is my answer.",
        attachments=[
            AttachmentContent(
                file_name="answer.txt",
                mime_type="text/plain",
                file_bytes=(
                    b"Photosynthesis uses sunlight and chlorophyll to help "
                    b"plants make glucose and release oxygen. The process "
                    b"happens in leaves and supports plant growth."
                ),
            )
        ],
        peer_submissions=[
            (
                "submission-2",
                "student-2",
                (
                    "### Student Comment\nHere is my answer.\n\n"
                    "### Attached File: answer.txt\n"
                    "Photosynthesis uses sunlight and chlorophyll to help "
                    "plants make glucose and release oxygen. The process "
                    "happens in leaves and supports plant growth."
                ),
            )
        ],
    )

    output = engine.evaluate(request)

    assert "Photosynthesis uses sunlight" in output.processed_content
    assert output.total_marks == 100.0
    assert output.marks_obtained > 0
    assert output.summary
    assert output.improvement_suggestions
    assert output.similarity.is_flagged is True
    assert output.similarity.matches[0].submission_id == "submission-2"


def test_assignment_engine_flags_pdf_without_extractable_text():
    engine = AssignmentEvaluationEngine()

    request = AssignmentEvaluationInput(
        assignment_id="assignment-1",
        title="Python basics",
        description="Explain variables, loops, and functions.",
        instructions="Submit a complete written answer.",
        submission_id="submission-1",
        student_id="student-1",
        attachments=[
            AttachmentContent(
                file_name="answer.pdf",
                mime_type="application/pdf",
                extracted_text=(
                    "[No extractable text found in PDF. The file may be "
                    "scanned or image-only, so OCR is required before AI "
                    "evaluation can grade the answer accurately.]"
                ),
            )
        ],
    )

    output = engine.evaluate(request)

    assert output.marks_obtained == 0.0
    assert output.percentage == 0.0
    assert "could not be evaluated accurately" in output.summary
    assert output.incorrect_or_incomplete[0]["issue_type"] == "UNREADABLE_ATTACHMENT"


def test_assignment_engine_evaluates_pdf_question_answers_only():
    engine = AssignmentEvaluationEngine()

    request = AssignmentEvaluationInput(
        assignment_id="assignment-1",
        title="Basics of python",
        description="Answer Python basics questions.",
        instructions="Answer all questions and include code where required.",
        submission_id="submission-1",
        student_id="student-1",
        attachments=[
            AttachmentContent(
                file_name="python-assignment.pdf",
                mime_type="application/pdf",
                extracted_text=(
                    "--- Page 1 ---\n"
                    "BASIC PYTHON ASSIGNMENT\n"
                    "Student Submission Format\n"
                    "Student Name\n"
                    "Student ID\n"
                    "Total Marks: 50\n"
                    "Instructions\n"
                    "1. Answer all questions.\n"
                    "2. For programming questions, provide valid Python code.\n\n"
                    "1. What is a Python variable? [5 Marks]\n"
                    "Answer: A variable stores a value in memory. Python can infer "
                    "the type when a value is assigned, such as name = 'Avi'.\n\n"
                    "2. Write a Python program to print numbers from 1 to 3. [5 Marks]\n"
                    "Answer:\n"
                    "for number in range(1, 4):\n"
                    "    print(number)\n"
                ),
            )
        ],
    )

    output = engine.evaluate(request)

    assert output.total_marks == 50.0
    assert output.marks_obtained <= 50.0
    assert len(output.criteria_scores) == 2
    assert output.criteria_scores[0].criterion_name == (
        "1. What is a Python variable? [5 Marks]"
    )
    assert output.criteria_scores[0].max_score == 5.0
    assert "variable stores a value" in output.criteria_scores[0].student_answer
    assert "BASIC PYTHON ASSIGNMENT" not in output.criteria_scores[0].student_answer
    assert output.criteria_scores[1].criterion_name == (
        "2. Write a Python program to print numbers from 1 to 3. [5 Marks]"
    )
    assert output.criteria_scores[1].max_score == 5.0
    assert "for number in range" in output.criteria_scores[1].student_answer
    assert output.summary.startswith("The PDF submission included 2 submitted answer")


def test_assignment_engine_grades_unlabelled_and_labelled_pdf_answers():
    engine = AssignmentEvaluationEngine()

    request = AssignmentEvaluationInput(
        assignment_id="assignment-1",
        title="Basics of python",
        description="Answer Python basics questions.",
        instructions="Answer all questions.",
        submission_id="submission-1",
        student_id="student-1",
        attachments=[
            AttachmentContent(
                file_name="python-assignment.pdf",
                mime_type="application/pdf",
                extracted_text=(
                    "1. What is Python? Mention any two important features of Python. [5 Marks]\n"
                    "Python is a programming language. It is readable and portable.\n\n"
                    "2. What is a list in Python? [5 Marks]\n"
                    "Answer\n"
                    "A list is an ordered mutable collection in Python.\n"
                ),
            )
        ],
    )

    output = engine.evaluate(request)

    # An answer written without an "Answer" label is still graded.
    assert len(output.criteria_scores) == 2
    assert "programming language" in output.criteria_scores[0].student_answer
    assert output.criteria_scores[1].criterion_name == "2. What is a list in Python? [5 Marks]"
    assert "ordered mutable collection" in output.criteria_scores[1].student_answer
    assert "programming language" not in output.criteria_scores[1].student_answer


QUESTION_PDF_TEXT = (
    "1. What is a list in Python? [4 Marks]\n"
    "Answer: A list is an ordered, mutable collection such as [1, 2, 3].\n\n"
    "2. What is a tuple in Python? [6 Marks]\n"
    "Answer: A tuple is an ordered, immutable collection.\n"
)


def _question_request(extracted_text: str) -> AssignmentEvaluationInput:
    return AssignmentEvaluationInput(
        assignment_id="assignment-1",
        title="Python collections",
        description="Answer the questions.",
        instructions="Answer all questions.",
        submission_id="submission-1",
        student_id="student-1",
        attachments=[
            AttachmentContent(
                file_name="answers.pdf",
                mime_type="application/pdf",
                extracted_text=extracted_text,
            )
        ],
    )


def test_question_marks_define_total_without_declared_total():
    output = AssignmentEvaluationEngine().evaluate(
        _question_request(QUESTION_PDF_TEXT)
    )

    assert output.total_marks == 10.0
    assert [item.max_score for item in output.criteria_scores] == [4.0, 6.0]
    assert output.marks_obtained <= 10.0


def test_unmarked_questions_share_remaining_declared_marks():
    evaluator = AssignmentRubricEvaluator()

    marks, total = evaluator._allocate_question_marks(
        question_answers=[
            {"question": "1. A [4 Marks]", "answer": "x", "marks": "4"},
            {"question": "2. B", "answer": "x", "marks": ""},
            {"question": "3. C", "answer": "x", "marks": ""},
        ],
        declared_total=20.0,
        fallback_total=100.0,
    )

    assert marks == [4.0, 8.0, 8.0]
    assert total == 20.0


def test_llm_scores_are_mapped_to_exact_questions_and_clamped():
    evaluator = AssignmentRubricEvaluator()
    request = _question_request(QUESTION_PDF_TEXT)
    baseline = evaluator._evaluate_question_answers(
        request=request,
        question_answers=evaluator._extract_question_answers(
            QUESTION_PDF_TEXT
        ),
        extraction_problem=False,
    )

    result = evaluator._merge_llm_question_scores(
        {
            "questions": [
                {
                    "question_number": 1,
                    "score_awarded": 9,
                    "correct_answer": "An ordered mutable sequence.",
                    "feedback": "Correct.",
                },
                {
                    "question_number": 2,
                    "score_awarded": 2.5,
                    "feedback": "Missing an example.",
                },
            ],
            "summary": "Good grasp of lists.",
        },
        baseline,
    )

    first, second = result["criteria_scores"]
    assert first.criterion_name == "1. What is a list in Python? [4 Marks]"
    assert first.score_awarded == 4.0
    assert first.correct_answer == "An ordered mutable sequence."
    assert "ordered, mutable collection" in first.student_answer
    assert second.score_awarded == 2.5
    assert second.max_score == 6.0
    assert result["marks_obtained"] == 6.5
    assert result["total_marks"] == 10.0
    assert result["percentage"] == 65.0
    assert result["summary"].startswith("The submission scored 6.5/10 (65%)")
    assert [item["question_or_section"] for item in result["incorrect_or_incomplete"]] == [
        second.criterion_name
    ]


TEACHER_TEMPLATE_TEXT = (
    "--- Page 1 ---\n"
    "PYTHON COLLECTIONS ASSIGNMENT\n"
    "Student Name:\n"
    "Total Marks: 15\n"
    "1. What is a list in Python? [5 Marks]\n"
    "Answer: ____________\n"
    "2. What is a tuple in Python? [5 Marks]\n"
    "3. What is a dictionary in Python? [5 Marks]\n"
    "Answer: ____________\n"
    "Page 1 of 1\n"
)


def _template_request(student_text: str) -> AssignmentEvaluationInput:
    request = _question_request(student_text)
    request.template_attachments = [
        AttachmentContent(
            file_name="questions.pdf",
            mime_type="application/pdf",
            extracted_text=TEACHER_TEMPLATE_TEXT,
        )
    ]
    return request


def test_unanswered_template_questions_get_zero_marks():
    student_text = (
        "--- Page 1 ---\n"
        "PYTHON COLLECTIONS ASSIGNMENT\n"
        "Student Name: Avi\n"
        "Total Marks: 15\n"
        "1. What is a list in Python? [5 Marks]\n"
        "Answer: A list is an ordered, mutable collection such as [1, 2, 3].\n"
        "2. What is a tuple in Python? [5 Marks]\n"
        "A tuple is an ordered, immutable collection like (1, 2).\n"
        "--- Page 2 ---\n"
        "Page 1 of 1\n"
        "3. What is a dictionary in Python? [5 Marks]\n"
        "Answer: ____________\n"
    )

    output = AssignmentEvaluationEngine().evaluate(
        _template_request(student_text)
    )

    first, second, third = output.criteria_scores
    assert output.total_marks == 15.0
    assert "ordered, mutable collection" in first.student_answer
    assert first.score_awarded > 0
    # Unlabeled answer typed under the question is still picked up.
    assert "immutable collection" in second.student_answer
    assert "Page 1 of 1" not in second.student_answer
    assert second.score_awarded > 0
    assert third.student_answer == ""
    assert third.score_awarded == 0.0
    assert third.max_score == 5.0
    assert any(
        item["issue_type"] == "NOT_ANSWERED"
        and item["question_or_section"] == third.criterion_name
        for item in output.incorrect_or_incomplete
    )
    assert "1 question(s) were not answered" in output.summary


def test_question_deleted_from_template_gets_zero_marks():
    student_text = (
        "1. What is a list in Python? [5 Marks]\n"
        "Answer: A list is an ordered, mutable collection.\n"
        "3. What is a dictionary in Python? [5 Marks]\n"
        "Answer: A dictionary maps keys to values.\n"
    )

    output = AssignmentEvaluationEngine().evaluate(
        _template_request(student_text)
    )

    scores = [item.score_awarded for item in output.criteria_scores]
    assert len(scores) == 3
    assert scores[0] > 0
    assert scores[1] == 0.0
    assert scores[2] > 0
    assert "maps keys to values" in output.criteria_scores[2].student_answer


def test_llm_cannot_award_marks_to_unanswered_question():
    evaluator = AssignmentRubricEvaluator()
    request = _template_request(
        "1. What is a list in Python? [5 Marks]\n"
        "Answer: A list is an ordered, mutable collection.\n"
    )
    request.template_content = TEACHER_TEMPLATE_TEXT
    baseline = evaluator._evaluate_question_answers(
        request=request,
        question_answers=evaluator.question_answers_for(
            request,
            "1. What is a list in Python? [5 Marks]\n"
            "Answer: A list is an ordered, mutable collection.\n",
        ),
        extraction_problem=False,
        total_marks=15.0,
    )

    result = evaluator._merge_llm_question_scores(
        {
            "questions": [
                {"question_number": 1, "score_awarded": 5, "feedback": "Good."},
                {"question_number": 2, "score_awarded": 5, "feedback": "Good."},
                {"question_number": 3, "score_awarded": 5, "feedback": "Good."},
            ]
        },
        baseline,
    )

    assert [item.score_awarded for item in result["criteria_scores"]] == [
        5.0,
        0.0,
        0.0,
    ]
    assert result["marks_obtained"] == 5.0


def test_placeholder_answers_are_not_answered():
    output = AssignmentEvaluationEngine().evaluate(
        _question_request(
            "1. What is a list in Python? [4 Marks]\n"
            "Answer: A list is an ordered, mutable collection.\n\n"
            "2. What is a tuple in Python? [6 Marks]\n"
            "Answer: ______ ...\n"
        )
    )

    first, second = output.criteria_scores
    assert first.score_awarded > 0
    assert second.score_awarded == 0.0
    assert second.feedback.startswith("Not Answered")
    assert output.marks_obtained == first.score_awarded
    assert output.total_marks == 10.0


def test_rubric_llm_totals_are_summed_from_questions():
    evaluator = AssignmentRubricEvaluator()
    request = _question_request("")

    result = evaluator._normalize_llm_output(
        {
            "marks_obtained": 18,
            "total_marks": 30,
            "percentage": 90,
            "criteria_scores": [
                {
                    "criterion_name": "1. What is a list? [5 Marks]",
                    "student_answer": "An ordered, mutable collection.",
                    "score_awarded": 4,
                    "max_score": 5,
                },
                {
                    "criterion_name": "2. What is a tuple? [5 Marks]",
                    "student_answer": "   ",
                    "score_awarded": 3,
                    "max_score": 5,
                },
            ],
        },
        request,
        evaluator.default_rubric(10.0),
    )

    assert [item.score_awarded for item in result["criteria_scores"]] == [
        4.0,
        0.0,
    ]
    assert result["criteria_scores"][1].feedback.startswith("Not Answered")
    assert result["marks_obtained"] == 4.0
    assert result["total_marks"] == 10.0
    assert result["percentage"] == 40.0


def test_shared_template_text_is_not_flagged_as_similar():
    student_text = (
        TEACHER_TEMPLATE_TEXT
        + "Lists hold items in order and can be changed after creation.\n"
    )
    peer_text = (
        TEACHER_TEMPLATE_TEXT
        + "Dictionaries store key value pairs for fast lookups by key.\n"
    )
    request = _template_request(student_text)
    request.peer_submissions = [("submission-2", "student-2", peer_text)]

    output = AssignmentEvaluationEngine().evaluate(request)

    assert output.similarity.is_flagged is False


def test_docx_tables_keep_document_order():
    import io

    import docx

    from app.ml.assignment_evaluation.content_extractor import (
        AssignmentContentExtractor,
    )

    document = docx.Document()
    document.add_paragraph("1. What is a list? [5 Marks]")
    document.add_table(rows=1, cols=1).cell(0, 0).text = "Answer: ordered"
    document.add_paragraph("2. What is a tuple? [5 Marks]")
    buffer = io.BytesIO()
    document.save(buffer)

    text = AssignmentContentExtractor._extract_docx(buffer.getvalue())

    assert text.splitlines() == [
        "1. What is a list? [5 Marks]",
        "Answer: ordered",
        "2. What is a tuple? [5 Marks]",
    ]


def test_marks_summary_table_is_not_parsed_as_questions():
    evaluator = AssignmentRubricEvaluator()
    table = "Question\nMarks\nQ1\n5\nQ2\n10\nTotal\n15"
    template = (
        "Total Marks: 15\n"
        "1. What is a list? Give one example for\n"
        "each. [5 Marks]\n"
        "2. What is a tuple? [10\n"
        "Marks]\n" + table
    )
    submission = template.replace(
        "each. [5 Marks]\n",
        "each. [5 Marks]\n"
        "Answer: An ordered, mutable collection such as [1, 2].\n",
    )
    request = _question_request(submission)
    request.template_content = template

    answers = evaluator.question_answers_for(request, submission)

    assert [item["marks"] for item in answers] == ["5", "10"]
    assert answers[0]["question"].endswith("each. [5 Marks]")
    assert answers[0]["answer"].startswith("An ordered")
    assert evaluator.is_unanswered(answers[1]["answer"])


def test_numbered_list_inside_answer_is_not_a_new_question():
    evaluator = AssignmentRubricEvaluator()
    content = (
        "Instructions: Answer all questions.\n"
        "1. What is Generative AI? Explain it in your own words and give "
        "one example. [5 Marks]\n"
        "Answer: Generative AI creates new content such as text.\n"
        "Examples:\n"
        "1. ChatGPT writes text\n"
        "2. DALL-E draws images\n"
        "2. List two applications of machine learning. [5 Marks]\n"
        "Answer: Spam filtering and recommendations.\n"
    )

    answers = evaluator._extract_question_answers(content)

    assert [item["marks"] for item in answers] == ["5", "5"]
    assert "2. DALL-E draws images" in answers[0]["answer"]
    assert answers[1]["answer"] == "Spam filtering and recommendations."


def test_template_answer_is_only_text_after_answer_label():
    evaluator = AssignmentRubricEvaluator()
    template = (
        "1. What is Generative AI? Explain it in your own words and give "
        "one example. [5 Marks]\n"
        "Answer:\n"
    )
    submission = (
        "1. What is Generative AI? Explain it in your own words and give "
        "one example. [5 Marks]\n"
        "rough note before the label\n"
        "Answer: Generative AI creates new content, e.g. ChatGPT.\n"
    )

    answers = evaluator._align_answers_with_template(
        submission,
        evaluator._extract_template_questions(template),
    )

    assert answers[0]["answer"] == (
        "Generative AI creates new content, e.g. ChatGPT."
    )


def test_rewrapped_question_tail_is_not_an_answer():
    evaluator = AssignmentRubricEvaluator()
    template = (
        "6. Mention any four responsible practices a student should "
        "follow when using Generative AI for\n"
        "learning. [10 Marks]\n"
    )
    submission = (
        "6. Mention any four responsible practices a student should "
        "follow when using Generative\n"
        "AI for learning. [10 Marks]\n"
    )
    request = _question_request(submission)
    request.template_content = template

    answers = evaluator.question_answers_for(request, submission)

    assert answers[0]["answer"] == ""
    result = evaluator._evaluate_question_answers(
        request=request,
        question_answers=answers,
        extraction_problem=False,
    )
    criterion = result["criteria_scores"][0]
    assert criterion.score_awarded == 0
    assert criterion.feedback.startswith("Not Answered")


def test_correct_answer_is_not_penalised_for_question_boilerplate():
    evaluator = AssignmentRubricEvaluator()
    question = (
        "1. What is Generative AI? Explain it in your own words and give "
        "one example. [5 Marks]"
    )
    answer = (
        "Generative AI is a type of artificial intelligence that can create "
        "new content such as text, images, audio, video, or computer code "
        "based on patterns it has learned from data. For example, a "
        "Generative AI system can create a short story when a user gives it "
        "a topic or instruction."
    )

    quality, missing_terms = evaluator._answer_quality(question, answer, 5)

    assert missing_terms == []
    assert quality >= 0.7


if __name__ == "__main__":
    test_correct_answer_is_not_penalised_for_question_boilerplate()
    test_rewrapped_question_tail_is_not_an_answer()
    test_numbered_list_inside_answer_is_not_a_new_question()
    test_template_answer_is_only_text_after_answer_label()
    test_unanswered_template_questions_get_zero_marks()
    test_question_deleted_from_template_gets_zero_marks()
    test_llm_cannot_award_marks_to_unanswered_question()
    test_placeholder_answers_are_not_answered()
    test_rubric_llm_totals_are_summed_from_questions()
    test_shared_template_text_is_not_flagged_as_similar()
    test_docx_tables_keep_document_order()
    test_question_marks_define_total_without_declared_total()
    test_unmarked_questions_share_remaining_declared_marks()
    test_llm_scores_are_mapped_to_exact_questions_and_clamped()
    test_assignment_engine_extracts_scores_and_flags_similarity()
    test_assignment_engine_flags_pdf_without_extractable_text()
    test_assignment_engine_evaluates_pdf_question_answers_only()
    test_assignment_engine_requires_answer_label_for_pdf_answers()
    print("OK")


def test_numbered_answers_without_question_text_match_template_questions():
    # The student answered by number only; with a teacher template these
    # used to be dropped and every question scored 0 as "Not Answered".
    request = AssignmentEvaluationInput(
        assignment_id="assignment-1",
        title="Python basics",
        description="Answer the questions.",
        instructions="",
        submission_id="submission-1",
        student_id="student-1",
        template_content=(
            "1. What is Python? [5 Marks]\n"
            "2. What is a list? [5 Marks]\n"
        ),
    )

    answers = AssignmentRubricEvaluator().question_answers_for(
        request,
        "1. Python is a programming language.\n"
        "2. A list is an ordered collection.\n",
    )

    assert [item["answer"] for item in answers] == [
        "Python is a programming language.",
        "A list is an ordered collection.",
    ]


def test_configured_gemini_failure_falls_back_to_heuristic_grades(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("503 UNAVAILABLE")

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(AssignmentRubricEvaluator, "_generate_with_retry", fail)

    request = AssignmentEvaluationInput(
        assignment_id="assignment-1",
        title="Python basics",
        description="Answer the questions.",
        instructions="",
        submission_id="submission-1",
        student_id="student-1",
    )

    result = AssignmentRubricEvaluator().evaluate(
        request,
        "1. What is Python? [5 Marks]\nAnswer: A language.",
    )

    assert result["marks_obtained"] > 0
    assert result["criteria_scores"][0].student_answer == "A language."


def test_configured_gemini_quota_error_has_actionable_message(monkeypatch):
    import pytest

    from app.ml.assignment_evaluation.evaluator import AIEvaluationUnavailable

    def fail(*args, **kwargs):
        raise RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded")

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(AssignmentRubricEvaluator, "_generate_with_retry", fail)

    request = AssignmentEvaluationInput(
        assignment_id="assignment-1",
        title="Python basics",
        description="Answer the questions.",
        instructions="",
        submission_id="submission-1",
        student_id="student-1",
    )

    with pytest.raises(AIEvaluationUnavailable) as exc_info:
        AssignmentRubricEvaluator()._evaluate_with_gemini(
            request,
            "1. What is Python? [5 Marks]\nAnswer: A language.",
        )

    assert "quota is exhausted" in str(exc_info.value)
