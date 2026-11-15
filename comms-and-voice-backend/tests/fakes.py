"""Stand-ins for the services comms_and_voice calls."""

from datetime import datetime

from app.clients.recruitment import RecruitmentError

NOW = datetime(2026, 11, 12, 9, 0)


def call_input(application_id=10, questions=True, criteria=True):
    return {
        "application_id": application_id,
        "job": {"id": 22, "job_code": "JOB-2026-0002", "version": 3, "title": "Senior Backend Engineer",
                "work_mode": "HYBRID", "location": "Pune", "working_days": 5},
        "selection_criteria": [
            {"selection_criteria_id": 11, "question": "Total years of experience", "type": "RANGE",
             "expected_min": "5.00", "expected_max": "10.00", "expected_yes_no": None, "expected_answer": None,
             "weightage": 15},
        ] if criteria else [],
        "questions": [
            {"question_id": 6, "question": "What is your expected annual CTC?", "category": "Compensation",
             "job_answer": "18 to 30 LPA"},
        ] if questions else [],
        "candidate": {"first_name": "Asha", "last_name": "Rao", "email": "asha.rao@example.com", "phone": "+919820011111"},
    }


class FakeRecruitment:
    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.calls = answer if answer is not None else call_input(), error, 0

    def call_input(self, application_id):
        self.calls += 1
        if self.error:
            raise self.error
        return {**self.answer, "application_id": application_id}


def down():
    return RecruitmentError("Recruitment could not be reached")


def not_found():
    return RecruitmentError("Recruitment answered 404: Application 99 not found", 404)


class Clock:
    def __init__(self, now=NOW):
        self.now = now

    def __call__(self):
        return self.now
