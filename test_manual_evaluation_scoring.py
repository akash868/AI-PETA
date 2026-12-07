"""Manual-review scoring: a fully-correct submission must not report 0 correct.

The reviewer's only per-question verdict is the marks awarded, so full marks
== correct. Regression: finalize_evaluation used to hardcode correct_answers=0
on the result row, so the student scorecard showed 0/3 for a 3/3 submission.

Run: python test_manual_evaluation_scoring.py
"""
from app.services.manual_evaluation_service import is_answer_correct


def test_full_marks_is_correct():
    assert is_answer_correct(5, 5) is True
    assert is_answer_correct(1, 1) is True


def test_partial_and_zero_are_incorrect():
    assert is_answer_correct(5, 4.5) is False
    assert is_answer_correct(5, 0) is False


def test_ungraded_is_unanswered():
    assert is_answer_correct(5, None) is None


def test_zero_mark_question_is_not_free_credit():
    # 0 >= 0 would otherwise mark an unscored question correct.
    assert is_answer_correct(0, 0) is False


def test_three_correct_answers_count_three():
    answers = [(2, 2), (3, 3), (5, 5)]
    correct = sum(1 for m, a in answers if is_answer_correct(m, a))
    assert correct == 3, f"expected 3 correct, got {correct}"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"ok: {name}")
    print("all manual-evaluation scoring checks passed")
