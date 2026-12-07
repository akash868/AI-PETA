from app.services import ai_tutor_service as service


def test_learning_interest_question_returns_selected_subjects(monkeypatch):
    monkeypatch.setattr(
        service,
        "_get_selected_subject_names",
        lambda db, student_profile_id: {"Computer Science", "Gen AI"},
    )

    reply, follow_ups = service._get_direct_student_reply(
        db=None,
        student_profile_id="student-1",
        question="what are my learning interests",
    )

    assert "Your learning interests are:" in reply
    assert "Computer Science" in reply
    assert "Gen AI" in reply
    assert follow_ups


def test_learning_interest_question_handles_empty_selection(monkeypatch):
    monkeypatch.setattr(
        service,
        "_get_selected_subject_names",
        lambda db, student_profile_id: set(),
    )

    reply, _ = service._get_direct_student_reply(
        db=None,
        student_profile_id="student-1",
        question="show my interests",
    )

    assert reply == "You have not selected any learning interests yet."


def test_scope_redirect_includes_learning_interests_and_enrolled_courses(monkeypatch):
    monkeypatch.setattr(
        service,
        "get_assigned_course_summaries",
        lambda db, student_profile_id: [
            {
                "title": "GEN AI",
                "progress_percentage": 20,
                "completed_lessons": 1,
                "total_lessons": 5,
            },
            {
                "title": "Science",
                "progress_percentage": 50,
                "completed_lessons": 2,
                "total_lessons": 4,
            },
        ],
    )

    reply = service._format_scope_redirect_reply(
        db=None,
        student_profile_id="student-1",
        selected_subjects={"Computer Science", "English"},
    )

    assert "Your Learning Interests:" in reply
    assert "Computer Science" in reply
    assert "English" in reply
    assert "Your Enrolled Courses:" in reply
    assert "GEN AI - 20% complete (1/5 lessons)" in reply
    assert "Science - 50% complete (2/4 lessons)" in reply
