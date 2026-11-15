"""Service tokens and the /internal routes other services call (app/core/service_tokens.py,
app/routes/internal/)."""

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from sqlalchemy import select

from app.core import service_tokens
from app.core.config import settings
from app.models.application import Application
from app.services.job import ResumeCriteriaInput
from tests.job_helpers import RECRUITER, approve, as_user, make_job, submit, world  # noqa: F401  (fixture)
from tests.test_application_intake import consume, mail_event
from tests.conftest import run_seed_files

URL = "/internal/v1/applications/{}/screening-input"

SCREENING_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
REPORTING_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)  # a second trusted service
COMMS_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)      # the comms_and_voice service
STRANGER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)   # trusted by nobody


def jwks(key, kid):
    return {"keys": [{**RSAAlgorithm.to_jwk(key.public_key(), as_dict=True), "kid": kid, "use": "sig", "alg": "RS256"}]}


class FakeJwks:
    def __init__(self, key, kid):
        self.document, self.calls = jwks(key, kid), 0

    def __call__(self):
        self.calls += 1
        return self.document


@pytest.fixture
def screening_jwks():
    """Trust "screening" (key s1), "comms_and_voice" (c1) and "reporting" (r1), as
    SERVICE_TOKEN_ISSUERS would."""
    fake = FakeJwks(SCREENING_KEY, "s1")
    service_tokens.set_verifier(service_tokens.ServiceTokenVerifier(
        {
            "screening": service_tokens.RemoteKeySet("screening", "test://s", 300, 30, fetch=fake),
            "comms_and_voice": service_tokens.RemoteKeySet("comms_and_voice", "test://c", 300, 30,
                                                           fetch=lambda: jwks(COMMS_KEY, "c1")),
            "reporting": service_tokens.RemoteKeySet("reporting", "test://r", 300, 30, fetch=lambda: jwks(REPORTING_KEY, "r1")),
        },
        audience=settings.JWT_ISSUER,
    ))
    yield fake
    service_tokens.set_verifier(None)


def service_token(key=SCREENING_KEY, kid="s1", iss="screening", sub=None, aud="hr-recruitment",
                  type_="service", lifetime=60, issued=0, algorithm="RS256"):
    now = datetime.now(timezone.utc) + timedelta(seconds=issued)
    claims = {"iss": iss, "sub": sub or iss, "aud": aud, "type": type_, "jti": uuid.uuid4().hex,
              "iat": now, "exp": now + timedelta(seconds=lifetime)}
    return jwt.encode(claims, key, algorithm=algorithm, headers={"kid": kid})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def application(db, world):  # noqa: F811
    """A published job with resume criteria and a pass mark, and one application to it."""
    run_seed_files("application")
    job = make_job(world, resume_criteria_group_id=world.resume_group.id, resume_pass_mark=60)
    world.jobs.set_resume_criteria(job.id, [
        ResumeCriteriaInput(world.r_skills.id, weightage=50, expected_answer="Django"),
        ResumeCriteriaInput(world.r_projects.id, weightage=30),
        ResumeCriteriaInput(world.r_years.id, expected_min=Decimal(2), expected_max=Decimal(6), weightage=20),
    ])
    submit(world, job)
    approve(world, job)
    with as_user(RECRUITER):
        world.jobs.publish(job.id)
    assert consume(db, mail_event(job.job_code)) == "processed"
    return db.scalar(select(Application))


# ---------- The route ----------

def test_screening_gets_the_criteria_with_a_service_token(client, application, screening_jwks):
    response = client.get(URL.format(application.id), headers=bearer(service_token()))
    assert response.status_code == 200, response.json()
    data = response.json()["data"]

    assert (data["application_id"], data["cv_key"], data["cv_filename"]) == (
        application.id, "CV/inbound/1.pdf", "Asha_Rao_CV.pdf")
    assert data["job"] == {"id": application.job_id, "job_code": application.job_code, "version": 1,
                           "title": "Backend Engineer", "resume_pass_mark": 60}
    assert [(c["question"], c["type"], c["weightage"], c["expected_answer"]) for c in data["criteria"]] == [
        ("Python on resume", "WEIGHTED", 50, "Django"),
        ("Shipped projects", "WEIGHTED", 30, None),
        ("Years of experience", "RANGE", 20, None),
    ]
    assert (data["criteria"][2]["expected_min"], data["criteria"][2]["expected_max"]) == ("2.00", "6.00")
    assert data["candidate"] == {"first_name": "Asha", "last_name": "Rao", "email": "asha.rao@example.com",
                                 "phone": "+919820011111"}

    # The keys were fetched once and then cached.
    client.get(URL.format(application.id), headers=bearer(service_token()))
    assert screening_jwks.calls == 1


def test_an_unknown_application_is_a_404(client, screening_jwks):
    response = client.get(URL.format(999), headers=bearer(service_token()))
    assert response.status_code == 404


def test_another_trusted_service_may_not_call_screenings_route(client, application, screening_jwks):
    token = service_token(key=REPORTING_KEY, kid="r1", iss="reporting")
    assert client.get(URL.format(application.id), headers=bearer(token)).status_code == 403


# ---------- Tokens that are refused ----------

@pytest.mark.parametrize("token", [
    pytest.param("not-a-jwt", id="garbage"),
    pytest.param(service_token(lifetime=-10), id="expired"),
    pytest.param(service_token(aud="notification"), id="meant for another service"),
    pytest.param(service_token(key=STRANGER_KEY, iss="stranger"), id="issuer not trusted"),
    pytest.param(service_token(key=STRANGER_KEY), id="right kid, wrong key"),
    pytest.param(service_token(kid="s9"), id="unknown kid"),
    pytest.param(service_token(type_="access"), id="not a service token"),
    pytest.param(service_token(sub="screening-admin"), id="sub is not the issuer"),
    pytest.param(service_token(lifetime=3600), id="lives too long"),
    pytest.param(jwt.encode({"iss": "screening", "sub": "screening", "aud": "hr-recruitment", "type": "service"},
                            None, algorithm="none", headers={"kid": "s1"}), id="unsigned (alg none)"),
])
def test_bad_service_tokens_are_refused(client, application, screening_jwks, token):
    response = client.get(URL.format(application.id), headers=bearer(token))
    assert response.status_code == 401
    assert response.json()["message"] == "Invalid or expired service token"


def test_no_token_is_refused(client, screening_jwks):
    assert client.get(URL.format(1)).status_code == 401


def test_employee_tokens_are_not_accepted_on_internal_routes(client, admin_headers, application, screening_jwks):
    response = client.get(URL.format(application.id), headers=admin_headers)
    assert response.status_code == 401


def test_service_tokens_are_not_accepted_on_the_api(client, application, screening_jwks):
    response = client.get(f"/api/v1/applications/{application.id}", headers=bearer(service_token()))
    assert response.status_code == 401


def test_no_service_is_trusted_unless_configured(client, application):
    service_tokens.set_verifier(None)  # built from settings: SERVICE_TOKEN_ISSUERS is empty in tests
    assert settings.SERVICE_TOKEN_ISSUERS == {}
    assert client.get(URL.format(application.id), headers=bearer(service_token())).status_code == 401


# ---------- The screening call's input ----------

CALL_URL = "/internal/v1/applications/{}/call-input"


@pytest.fixture
def call_application(db, world):  # noqa: F811
    """A published job with selection criteria, a question group and one of the job's own
    answers, and one application to it."""
    from app.models.job import JobQuestionAnswer
    from app.services.job import CriteriaInput
    from tests.job_helpers import audited

    run_seed_files("application")
    job = make_job(world, question_group_id=world.group.id)
    world.jobs.set_selection_criteria(job.id, [
        CriteriaInput(world.design.id, weightage=50, expected_answer="Can design a multi-service system"),
        CriteriaInput(world.years.id, expected_min=Decimal(5), expected_max=Decimal(10), weightage=40),
        CriteriaInput(world.notice.id, expected_yes_no=True, weightage=10),
    ])
    db.add(audited(JobQuestionAnswer(job_id=job.id, question_id=world.q1.id, answer="Relocation support of 50,000 INR")))
    db.commit()
    submit(world, job)
    approve(world, job)
    with as_user(RECRUITER):
        world.jobs.publish(job.id)
    assert consume(db, mail_event(job.job_code)) == "processed"
    return db.scalar(select(Application))


def comms_token(**overrides):
    return service_token(key=COMMS_KEY, kid="c1", iss="comms_and_voice", **overrides)


def test_comms_and_voice_gets_everything_the_call_needs(client, call_application, screening_jwks):
    response = client.get(CALL_URL.format(call_application.id), headers=bearer(comms_token()))
    assert response.status_code == 200, response.json()
    data = response.json()["data"]

    assert data["application_id"] == call_application.id
    assert {k: data["job"][k] for k in ("title", "version", "work_mode", "location", "working_days")} == {
        "title": "Backend Engineer", "version": 1, "work_mode": "HYBRID", "location": "Pune", "working_days": 5}
    # Every selection criterion, with its expected answer and weightage.
    assert [(c["question"], c["type"], c["expected_min"], c["expected_max"], c["expected_yes_no"],
             c["expected_answer"], c["weightage"]) for c in data["selection_criteria"]] == [
        ("System design", "WEIGHTED", None, None, None, "Can design a multi-service system", 50),
        ("Years of Python", "RANGE", "5.00", "10.00", None, None, 40),
        ("Can join in 30 days?", "YES_NO", None, None, True, None, 10),
    ]
    # Every question of the group, in order, with the job's own answer where it has one.
    assert [(q["question"], q["category"], q["job_answer"]) for q in data["questions"]] == [
        ("Is relocation offered?", "Logistics", "Relocation support of 50,000 INR"),
        ("Is there a notice buyout?", "Logistics", None),
    ]
    assert data["candidate"] == {"first_name": "Asha", "last_name": "Rao", "email": "asha.rao@example.com",
                                 "phone": "+919820011111"}


def test_screening_gets_it_too_but_no_other_service(client, call_application, screening_jwks):
    url = CALL_URL.format(call_application.id)
    assert client.get(url, headers=bearer(service_token())).status_code == 200  # screening: analyses the transcript
    reporting = service_token(key=REPORTING_KEY, kid="r1", iss="reporting")
    response = client.get(url, headers=bearer(reporting))
    assert response.status_code == 403
    assert response.json()["message"] == "Only the comms_and_voice or screening service may call this"


def test_comms_and_voice_may_not_read_the_screening_input(client, call_application, screening_jwks):
    """Each route names its callers: a second trusted service doesn't open every internal route."""
    assert client.get(URL.format(call_application.id), headers=bearer(comms_token())).status_code == 403


def test_a_job_without_a_question_group_gives_no_questions(client, application, screening_jwks):
    data = client.get(CALL_URL.format(application.id), headers=bearer(comms_token())).json()["data"]
    assert (data["questions"], data["selection_criteria"]) == ([], [])


def test_call_input_needs_a_service_token(client, admin_headers, call_application, screening_jwks):
    url = CALL_URL.format(call_application.id)
    assert client.get(url).status_code == 401
    assert client.get(url, headers=admin_headers).status_code == 401  # an employee token isn't one
    assert client.get(url, headers=bearer(comms_token(lifetime=-10))).status_code == 401
    assert client.get(CALL_URL.format(999), headers=bearer(comms_token())).status_code == 404
