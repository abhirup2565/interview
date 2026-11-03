"""Load demo data for showing the app: users, roles, approvers, question bank,
resume criteria, candidates and jobs in every status.

Everything goes through the services, so approvals, job history, versions and
JD files come out exactly as if someone had used the app.

Run once from the `recruitment-backend` folder, with the API's tables and the seeds in place:

    python -m seed.demo.load_demo_data

It stops without changing anything if the demo data is already there.
Every demo user signs in with the password in DEMO_PASSWORD.
"""

import io
import sys
from decimal import Decimal

from sqlalchemy import select

from app.core.context import request_context
from app.core.database import SessionLocal
from app.events import OutboxDispatcher, logging_observer
from app.models.job import JobQuestionAnswer, WorkMode
from app.models.question_bank import SelectionCriteriaType as T
from app.schemas.candidate.candidate import CandidateCreate
from app.services.authorisation import (
    AuthorisationRequestService,
    AuthorisationTemplateService,
    AuthoriserGroupService,
    AuthoriserService,
)
from app.services.candidate.candidate_service import CandidateService
from app.services.job import JobApprovalObserver, JobService
from app.services.job.inputs import CriteriaInput, ResumeCriteriaInput
from app.services.question_bank import (
    QuestionCategoryService,
    QuestionGroupService,
    QuestionService,
    SelectionCriteriaService,
)
from app.services.resume_criteria import (
    ResumeCriteriaCategoryService,
    ResumeCriteriaGroupService,
    ResumeCriteriaService,
)
from app.services.role_access.action_service import ActionService
from app.services.role_access.resource_service import ResourceService
from app.services.role_access.role_service import RoleService
from app.services.user.user_service import UserService

DEMO_PASSWORD = "demo@123"
ADMIN = "EMP001"

# employee id, name, department (None = not an approver), roles
USERS = [
    ("EMP002", "Priya Sharma", "HR", ["HR_MANAGER"]),
    ("EMP003", "Rahul Verma", "Finance", ["FINANCE_MANAGER"]),
    ("EMP004", "Anita Desai", "PMO", ["HR_MANAGER"]),
    ("EMP005", "Vikram Singh", None, ["HR_RECRUITER"]),
    ("EMP006", "Neha Kapoor", None, ["HR_RECRUITER"]),
    ("EMP007", "Arjun Mehta", "Engineering", ["HIRING_MANAGER"]),
    ("EMP008", "Kavya Iyer", "Engineering", ["HIRING_MANAGER"]),
    ("EMP009", "Sanjay Rao", "Leadership", ["HIRING_MANAGER"]),
]

QUESTION_BANK_READ = ["QUESTION", "QUESTION_CATEGORY", "QUESTION_GROUP", "SELECTION_CRITERIA",
                      "RESUME_CRITERIA", "RESUME_CRITERIA_CATEGORY", "RESUME_CRITERIA_GROUP"]
# role: [(action, resource), ...]
ROLES = {
    "HR_MANAGER": [("READ", "JOB"), ("UPDATE", "JOB"), ("PUBLISH", "JOB"), ("READ", "AUTHORISATION_REQUEST")]
    + [("READ", r) for r in QUESTION_BANK_READ],
    "FINANCE_MANAGER": [("READ", "JOB"), ("READ", "AUTHORISATION_REQUEST")],
    "HIRING_MANAGER": [("READ", "JOB"), ("READ", "AUTHORISATION_REQUEST")] + [("READ", r) for r in QUESTION_BANK_READ],
}

# group code: (description, members). The three seeded groups only get members.
GROUPS = {
    "HR_MANAGERS": (None, ["EMP002", ADMIN]),  # the admin is in here so approvals can be shown as EMP001
    "FINANCE_MANAGERS": (None, ["EMP003"]),
    "PMO": (None, ["EMP004"]),
    "HIRING_MANAGERS": ("Engineering hiring managers (any one can approve)", ["EMP007", "EMP008"]),
    "LEADERSHIP": ("Leadership team, for senior roles", ["EMP009"]),
}

# template code: (description, steps). A step is a group code, or ("person", employee id).
TEMPLATES = {
    "JOB_STANDARD": ("HR managers, then the hiring manager", ["HR_MANAGERS", "HIRING_MANAGERS"]),
    "JOB_SENIOR": ("Senior roles: HR, finance, then leadership", ["HR_MANAGERS", "FINANCE_MANAGERS", "LEADERSHIP"]),
    "JOB_FAST_TRACK": ("Urgent roles: Priya Sharma alone", [("person", "EMP002")]),
}

QUESTION_CATEGORIES = ["Logistics", "Compensation", "Availability", "Culture fit", "Communication"]
# key: (category, question). Experience and Techincal are categories that already exist.
QUESTIONS = {
    "py_years": ("Experience", "How many years have you worked with Python in production?"),
    "big_system": ("Experience", "Describe the largest system you have owned end to end."),
    "quota": ("Experience", "What was your sales quota last year, and did you meet it?"),
    "databases": ("Techincal", "Which databases have you designed schemas for?"),
    "testing": ("Techincal", "How do you approach writing automated tests?"),
    "frontend": ("Techincal", "Which frontend frameworks have you shipped production apps with?"),
    "cloud": ("Techincal", "Which cloud platforms have you deployed to?"),
    "relocate": ("Logistics", "Are you willing to relocate to the job location?"),
    "permit": ("Logistics", "Do you have a valid work permit for India?"),
    "current_ctc": ("Compensation", "What is your current annual CTC?"),
    "expected_ctc": ("Compensation", "What is your expected annual CTC?"),
    "notice": ("Availability", "What is your notice period?"),
    "join_30": ("Availability", "Can you join within 30 days?"),
    "why_us": ("Culture fit", "Why do you want to join us?"),
    "disagree": ("Culture fit", "How do you handle disagreements within a team?"),
    "explain": ("Communication", "Describe a time you explained a technical topic to a non-technical audience."),
}
QUESTION_GROUPS = {
    "BACKEND_SCREEN": ("Backend engineering screening", ["py_years", "big_system", "databases", "testing", "notice", "expected_ctc"]),
    "FRONTEND_SCREEN": ("Frontend engineering screening", ["frontend", "testing", "explain", "notice", "expected_ctc"]),
    "DATA_SCREEN": ("Data and analytics screening", ["py_years", "databases", "cloud", "explain", "join_30"]),
    "SALES_SCREEN": ("Sales screening", ["quota", "explain", "relocate", "current_ctc", "expected_ctc"]),
    "GENERAL_SCREEN": ("Questions for any role", ["why_us", "disagree", "relocate", "permit", "notice", "join_30"]),
}

SELECTION_CRITERIA = {
    "tech_score": ("Technical interview score", T.WEIGHTED),
    "design": ("System design round", T.WEIGHTED),
    "communication": ("Communication skills", T.WEIGHTED),
    "culture": ("Culture fit", T.WEIGHTED),
    "problem": ("Problem solving", T.WEIGHTED),
    "domain": ("Domain knowledge", T.WEIGHTED),
    "total_years": ("Total years of experience", T.RANGE),
    "notice_days": ("Notice period (days)", T.RANGE),
    "relocate": ("Willing to relocate", T.YES_NO),
    "shifts": ("Can work rotational shifts", T.YES_NO),
    "bgv": ("Background check cleared", T.YES_NO),
}

RESUME_CATEGORIES = ["Skills", "Experience", "Education", "Certifications", "Projects"]
RESUME_CRITERIA = {
    "python": ("Skills", "Python used in production", T.WEIGHTED),
    "react": ("Skills", "React or another modern JS framework", T.WEIGHTED),
    "sql": ("Skills", "SQL and data modelling", T.WEIGHTED),
    "cloud": ("Skills", "Cloud platform experience (AWS, GCP or Azure)", T.WEIGHTED),
    "crm": ("Skills", "B2B sales and CRM tools", T.WEIGHTED),
    "years": ("Experience", "Years of relevant experience", T.RANGE),
    "led_team": ("Experience", "Has led a team", T.YES_NO),
    "product_co": ("Experience", "Has worked at a product company", T.YES_NO),
    "degree": ("Education", "Bachelor's degree in computer science or related", T.YES_NO),
    "grad_year": ("Education", "Graduation year", T.RANGE),
    "cloud_cert": ("Certifications", "Holds a cloud certification", T.YES_NO),
    "data_cert": ("Certifications", "Holds a data or analytics certification", T.YES_NO),
    "portfolio": ("Projects", "Public portfolio or open source work", T.WEIGHTED),
    "shipped": ("Projects", "Shipped a project end to end", T.WEIGHTED),
    "num_projects": ("Projects", "Number of shipped projects", T.RANGE),
}
RESUME_GROUPS = {
    "BACKEND_RESUME": ("Backend engineers", ["python", "sql", "shipped", "years", "degree"]),
    "FRONTEND_RESUME": ("Frontend engineers", ["react", "portfolio", "years", "product_co"]),
    "DATA_RESUME": ("Data analysts and ML engineers", ["sql", "python", "cloud", "data_cert", "years"]),
    "SALES_RESUME": ("Sales roles", ["crm", "years", "led_team"]),
    "FRESHER_RESUME": ("Graduates and freshers", ["portfolio", "shipped", "grad_year", "degree"]),
}

CANDIDATES = [
    ("Aditya Kulkarni", "aditya.kulkarni@example.com", "+91 98200 11111", "Senior Backend Engineer"),
    ("Sneha Patil", "sneha.patil@example.com", "+91 98200 22222", "Senior Backend Engineer"),
    ("Rohan Gupta", "rohan.gupta@example.com", "+91 98200 33333", "Frontend Developer (React)"),
    ("Meera Nair", "meera.nair@example.com", "+91 98200 44444", "Frontend Developer (React)"),
    ("Karan Malhotra", "karan.malhotra@example.com", "+91 98200 55555", "Graduate Software Engineer"),
    ("Pooja Reddy", "pooja.reddy@example.com", "+91 98200 66666", "Graduate Software Engineer"),
    ("Imran Sheikh", "imran.sheikh@example.com", "+91 98200 77777", "Data Analyst"),
    ("Divya Joshi", "divya.joshi@example.com", "+91 98200 88888", "Enterprise Sales Manager"),
]


def as_user(employee_id):
    return request_context(employee_id, "demo-" + employee_id)


def jd_pdf(title: str, lines: list[str]) -> bytes:
    """A small one-page PDF job description."""

    def esc(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    body = ["BT", "/F1 18 Tf", "72 760 Td", f"({esc(title)}) Tj", "/F1 11 Tf", "0 -30 Td"]
    for line in lines:
        body += [f"({esc(line)}) Tj", "0 -18 Td"]
    body.append("ET")
    stream = "\n".join(body).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


class Demo:
    def __init__(self, db):
        self.db = db
        self.jobs = JobService(db)
        self.requests = AuthorisationRequestService(db)
        self.dispatcher = OutboxDispatcher(SessionLocal)
        self.dispatcher.subscribe(logging_observer)
        self.dispatcher.subscribe(JobApprovalObserver(SessionLocal))
        self.ids: dict[str, dict[str, int]] = {}

    # ---------- People and approvals ----------

    def people(self):
        users, roles, actions, resources = UserService(self.db), RoleService(self.db), ActionService(self.db), ResourceService(self.db)
        role_ids = {}
        for role_name, permissions in ROLES.items():
            role = roles.get_role_by_name(role_name) or roles.create_role(role_name)
            role_ids[role_name] = role.id
            for action, resource in permissions:
                roles.create_permission(role.id, actions.get_by_code(action).id, resources.get_by_code(resource).id)
        role_ids["HR_RECRUITER"] = roles.get_role_by_name("HR_RECRUITER").id

        authorisers = AuthoriserService(self.db)
        admin = authorisers.find_by_employee(ADMIN) or authorisers.create_authoriser(ADMIN, "Admin")
        authoriser_ids = {ADMIN: admin.id}
        for employee_id, name, department, user_roles in USERS:
            users.create_user(name, employee_id, DEMO_PASSWORD)
            roles.set_user_roles(employee_id, [role_ids[r] for r in user_roles])
            if department:
                authoriser_ids[employee_id] = authorisers.create_authoriser(employee_id, department).id

        groups = AuthoriserGroupService(self.db)
        group_ids = {}
        for code, (description, members) in GROUPS.items():
            group = groups.get_by_code(code) or groups.create_group(code, description)
            group_ids[code] = group.id
            for employee_id in members:
                groups.add_member(group.id, authoriser_ids[employee_id])

        templates = AuthorisationTemplateService(self.db)
        for code, (description, steps) in TEMPLATES.items():
            template = templates.create_template(code, description)
            for step in steps:
                if isinstance(step, tuple):
                    templates.add_step(template.id, is_group=False, authoriser_id=authoriser_ids[step[1]])
                else:
                    templates.add_step(template.id, is_group=True, authoriser_group_id=group_ids[step])

    # ---------- Question bank and resume criteria ----------

    def question_bank(self):
        categories = QuestionCategoryService(self.db)
        category_ids = {c.category: c.id for c in categories.list_categories()}
        for name in QUESTION_CATEGORIES + ["Experience", "Techincal"]:
            if name not in category_ids:
                category_ids[name] = categories.create_category(name).id

        questions = QuestionService(self.db)
        q = {key: questions.create_question(text, category_ids[cat]).id for key, (cat, text) in QUESTIONS.items()}
        self.ids["question"] = q

        groups = QuestionGroupService(self.db)
        self.ids["question_group"] = {}
        for code, (description, keys) in QUESTION_GROUPS.items():
            group = groups.create_group(code, description)
            self.ids["question_group"][code] = group.id
            for key in keys:
                groups.add_question(group.id, q[key])

        criteria = SelectionCriteriaService(self.db)
        self.ids["criteria"] = {key: criteria.create_criteria(text, kind).id for key, (text, kind) in SELECTION_CRITERIA.items()}

    def resume_criteria(self):
        categories = ResumeCriteriaCategoryService(self.db)
        category_ids = {name: categories.create_category(name).id for name in RESUME_CATEGORIES}
        criteria = ResumeCriteriaService(self.db)
        r = {key: criteria.create_criteria(text, kind, category_ids[cat]).id for key, (cat, text, kind) in RESUME_CRITERIA.items()}
        self.ids["resume"] = r
        groups = ResumeCriteriaGroupService(self.db)
        self.ids["resume_group"] = {}
        for code, (description, keys) in RESUME_GROUPS.items():
            group = groups.create_group(code, description)
            self.ids["resume_group"][code] = group.id
            for key in keys:
                groups.add_criteria(group.id, r[key])

    def candidates(self):
        service = CandidateService(self.db)
        for full_name, email, phone, position in CANDIDATES:
            service.create(CandidateCreate(full_name=full_name, email=email, phone=phone, position_applied=position))

    # ---------- Jobs ----------

    def job(self, recruiter, *, question_group=None, resume_group=None, criteria=(), resume=(), jd=None, **fields):
        """Create a draft with its criteria and JD. `criteria`/`resume` are (key, values) pairs."""
        with as_user(recruiter):
            job = self.jobs.create_job(
                question_group_id=self.ids["question_group"][question_group] if question_group else None,
                resume_criteria_group_id=self.ids["resume_group"][resume_group] if resume_group else None,
                **fields,
            )
            if criteria:
                self.jobs.set_selection_criteria(
                    job.id, [CriteriaInput(self.ids["criteria"][key], **values) for key, values in criteria]
                )
            if resume:
                self.jobs.set_resume_criteria(
                    job.id, [ResumeCriteriaInput(self.ids["resume"][key], **values) for key, values in resume]
                )
            if jd:
                self.jobs.upload_jd(job.id, io.BytesIO(jd_pdf(fields["title"], jd)),
                                    f"{fields['title'].split(' (')[0].replace(' ', '_')}_JD.pdf", "application/pdf")
        return job.id

    def submit(self, recruiter, job_id):
        with as_user(recruiter):
            self.jobs.submit(job_id)

    def decide(self, job_id, approver, approve=True, comment=None):
        """One approval step, then let the observer move the job on."""
        self.db.expire_all()
        request = self.requests.get_request(self.jobs.get_job(job_id).authorisation_request_id)
        with as_user(approver):
            if approve:
                self.requests.approve(request.id, request.current_step_no, comment)
            else:
                self.requests.reject(request.id, request.current_step_no, comment)
        self.dispatcher.dispatch_pending()
        self.db.expire_all()

    def act(self, actor, method, job_id, *args, **kwargs):
        with as_user(actor):
            return getattr(self.jobs, method)(job_id, *args, **kwargs)

    def answers(self, job_id, group, answers):
        """The hidden answers table: kept for later features, filled here so it has rows."""
        with as_user(ADMIN):
            for key, text in answers.items():
                row = JobQuestionAnswer(job_id=job_id, question_id=self.ids["question"][key], answer=text)
                row.set_audit_mixin_on_create()
                self.db.add(row)
            self.db.commit()

    def all_jobs(self):
        W = lambda weight, answer=None: {"weightage": weight, "expected_answer": answer}  # noqa: E731
        R = lambda low, high: {"expected_min": Decimal(low), "expected_max": Decimal(high)}  # noqa: E731
        Y = lambda yes: {"expected_yes_no": yes}  # noqa: E731
        hybrid, site, remote = WorkMode.HYBRID, WorkMode.ONSITE, WorkMode.REMOTE

        backend_resume = [("python", W(40, "Django or FastAPI services")), ("sql", W(35, "MySQL or PostgreSQL schema design")),
                          ("shipped", W(25, "Owned a service in production")), ("years", R(5, 10)), ("degree", Y(True))]

        # 1. Senior Backend Engineer: published, then version 2 approved and published (v1 is archived).
        backend = self.job(
            "EMP005", title="Senior Backend Engineer", salary_min=Decimal("1800000"), salary_max=Decimal("3000000"),
            vacancy=3, working_days=5, work_mode=hybrid, location="Pune", question_group="BACKEND_SCREEN",
            resume_group="BACKEND_RESUME", authorisation_template_code="JOB_STANDARD",
            criteria=[("tech_score", W(40, "4 out of 5 or better")), ("design", W(35, "Can design a multi-service system")),
                      ("communication", W(25)), ("total_years", R(5, 10)), ("notice_days", R(0, 60)), ("bgv", Y(True))],
            resume=backend_resume,
            jd=["Location: Pune (hybrid, 3 days in office)", "Experience: 5 to 10 years",
                "Build and run Python services on FastAPI and MySQL.", "Own system design for the recruitment platform.",
                "Mentor two to three engineers."],
        )
        self.submit("EMP005", backend)
        self.decide(backend, "EMP002", comment="Budget confirmed")
        self.decide(backend, "EMP007", comment="Matches the team plan")
        self.act("EMP002", "publish", backend)
        self.answers(backend, "BACKEND_SCREEN", {"notice": "Up to 60 days; buyout possible", "expected_ctc": "18 to 30 LPA"})
        v2 = self.act("EMP005", "create_new_version", backend).id
        self.act("EMP005", "update_job", v2, salary_max=Decimal("3200000"), vacancy=4)
        self.submit("EMP005", v2)
        self.decide(v2, "EMP002", comment="One more vacancy approved")
        self.decide(v2, "EMP008")
        self.act("EMP002", "publish", v2)

        # 2. Frontend Developer: published, then put on hold.
        frontend = self.job(
            "EMP006", title="Frontend Developer (React)", salary_min=Decimal("1000000"), salary_max=Decimal("1800000"),
            vacancy=2, working_days=5, work_mode=hybrid, location="Bengaluru", question_group="FRONTEND_SCREEN",
            resume_group="FRONTEND_RESUME", authorisation_template_code="JOB_STANDARD",
            criteria=[("tech_score", W(50, "Strong React and TypeScript")), ("problem", W(30)), ("culture", W(20)),
                      ("total_years", R(2, 6))],
            resume=[("react", W(60, "React with TypeScript")), ("portfolio", W(40, "Live apps or GitHub")),
                    ("years", R(2, 6)), ("product_co", Y(True))],
            jd=["Location: Bengaluru (hybrid)", "Experience: 2 to 6 years",
                "Build the recruiter and candidate web apps in React and TypeScript.", "Work closely with design and backend."],
        )
        self.submit("EMP006", frontend)
        self.decide(frontend, ADMIN, comment="Approved")
        self.decide(frontend, "EMP007")
        self.act("EMP002", "publish", frontend)
        self.act("EMP002", "hold", frontend, "Budget review for next quarter")
        self.answers(frontend, "FRONTEND_SCREEN", {"notice": "30 days preferred", "expected_ctc": "10 to 18 LPA"})

        # 3. Data Analyst: three-step chain, HR approved, waiting for finance.
        data = self.job(
            "EMP005", title="Data Analyst", salary_min=Decimal("800000"), salary_max=Decimal("1400000"),
            vacancy=2, working_days=5, work_mode=remote, question_group="DATA_SCREEN", resume_group="DATA_RESUME",
            authorisation_template_code="JOB_PUBLISH",
            criteria=[("tech_score", W(50, "SQL and dashboards")), ("domain", W(30, "HR or recruitment data")),
                      ("communication", W(20)), ("total_years", R(1, 4))],
            resume=[("sql", W(50, "Complex queries and reporting")), ("python", W(30, "pandas")), ("cloud", W(20, "BigQuery or Redshift")),
                    ("data_cert", Y(False)), ("years", R(1, 4))],
            jd=["Remote, India", "Experience: 1 to 4 years", "Build hiring funnel dashboards and reports.",
                "Work with SQL, Python and BI tools."],
        )
        self.submit("EMP005", data)
        self.decide(data, "EMP002", comment="Needed for the hiring dashboards")

        # 4. Enterprise Sales Manager: approved on the fast track, ready to publish.
        sales = self.job(
            "EMP006", title="Enterprise Sales Manager", salary_min=Decimal("1500000"), salary_max=Decimal("2500000"),
            vacancy=1, working_days=6, work_mode=site, location="Mumbai", question_group="SALES_SCREEN",
            resume_group="SALES_RESUME", authorisation_template_code="JOB_FAST_TRACK",
            criteria=[("domain", W(50, "Enterprise SaaS sales")), ("communication", W(50)), ("relocate", Y(True))],
            resume=[("crm", W(100, "Salesforce or HubSpot")), ("years", R(6, 12)), ("led_team", Y(True))],
            jd=["Location: Mumbai (on site, 6 days)", "Experience: 6 to 12 years", "Own enterprise accounts in the west region.",
                "Lead a team of three account executives."],
        )
        self.submit("EMP006", sales)
        self.decide(sales, "EMP002", comment="Urgent: client pipeline")

        # 5. DevOps Engineer: rejected by finance, back in draft.
        devops = self.job(
            "EMP005", title="DevOps Engineer", salary_min=Decimal("1400000"), salary_max=Decimal("2600000"),
            vacancy=1, working_days=5, work_mode=hybrid, location="Hyderabad", question_group="BACKEND_SCREEN",
            resume_group="DATA_RESUME", authorisation_template_code="JOB_SENIOR",
            criteria=[("tech_score", W(60, "Kubernetes and Terraform")), ("problem", W(40)), ("shifts", Y(True))],
            resume=[("cloud", W(50, "AWS")), ("python", W(25, "Automation scripts")), ("sql", W(25)),
                    ("data_cert", Y(False)), ("years", R(3, 8))],
            jd=["Location: Hyderabad (hybrid)", "Experience: 3 to 8 years", "Run CI/CD, Kubernetes and AWS infrastructure.",
                "Join the on-call rotation."],
        )
        self.submit("EMP005", devops)
        self.decide(devops, "EMP002")
        self.decide(devops, "EMP003", approve=False, comment="Salary band is above budget; revise the maximum to 22 LPA")

        # 6. QA Automation Engineer: a draft still being filled in (no JD or resume criteria yet).
        self.job(
            "EMP006", title="QA Automation Engineer", salary_min=Decimal("700000"), salary_max=Decimal("1200000"),
            vacancy=2, working_days=5, work_mode=site, location="Chennai", question_group="GENERAL_SCREEN",
            authorisation_template_code="JOB_STANDARD",
            criteria=[("tech_score", W(60, "Selenium or Playwright")), ("total_years", R(2, 5))],
        )

        # 7. Graduate Software Engineer: published.
        graduate = self.job(
            "EMP005", title="Graduate Software Engineer", salary_min=Decimal("450000"), salary_max=Decimal("650000"),
            vacancy=10, working_days=5, work_mode=site, location="Pune", question_group="GENERAL_SCREEN",
            resume_group="FRESHER_RESUME", authorisation_template_code="JOB_STANDARD",
            criteria=[("problem", W(50, "Clears the coding test")), ("communication", W(25)), ("culture", W(25)),
                      ("relocate", Y(True))],
            resume=[("portfolio", W(50, "College or personal projects")), ("shipped", W(50, "Internship project")),
                    ("grad_year", R(2025, 2026)), ("degree", Y(True))],
            jd=["Location: Pune (on site)", "For 2025 and 2026 graduates", "Six-month training programme, then a product team.",
                "Ten openings."],
        )
        self.submit("EMP005", graduate)
        self.decide(graduate, "EMP002")
        self.decide(graduate, "EMP008", comment="Campus drive in December")
        self.act("EMP002", "publish", graduate)
        self.answers(graduate, "GENERAL_SCREEN", {"relocate": "Relocation support of 50,000 INR", "join_30": "Joining in July 2026"})

        # 8. Product Designer: sent for approval, then cancelled.
        designer = self.job(
            "EMP006", title="Product Designer", salary_min=Decimal("1200000"), salary_max=Decimal("2000000"),
            vacancy=1, working_days=5, work_mode=remote, question_group="FRONTEND_SCREEN",
            authorisation_template_code="JOB_STANDARD",
            criteria=[("tech_score", W(70, "Strong portfolio")), ("communication", W(30))],
            jd=["Remote, India", "Experience: 3 to 7 years", "Design the recruiter and candidate experiences."],
        )
        self.submit("EMP006", designer)
        self.act("EMP006", "cancel", designer, "Role merged into the frontend team")

        # 9. Machine Learning Engineer: waiting at step 1 (HR managers, which includes EMP001).
        ml = self.job(
            "EMP005", title="Machine Learning Engineer", salary_min=Decimal("2000000"), salary_max=Decimal("3500000"),
            vacancy=1, working_days=5, work_mode=hybrid, location="Bengaluru", question_group="DATA_SCREEN",
            resume_group="DATA_RESUME", authorisation_template_code="JOB_SENIOR",
            criteria=[("tech_score", W(40, "ML fundamentals")), ("design", W(30, "Model serving at scale")), ("domain", W(30, "NLP")),
                      ("total_years", R(4, 9))],
            resume=[("python", W(40, "PyTorch")), ("sql", W(20)), ("cloud", W(40, "GPU training on cloud")),
                    ("data_cert", Y(False)), ("years", R(4, 9))],
            jd=["Location: Bengaluru (hybrid)", "Experience: 4 to 9 years", "Build resume screening and matching models.",
                "Own model training and serving."],
        )
        self.submit("EMP005", ml)

        # 10. HR Business Partner: sent, then withdrawn to update the JD.
        hrbp = self.job(
            "EMP006", title="HR Business Partner", salary_min=Decimal("1100000"), salary_max=Decimal("1700000"),
            vacancy=1, working_days=5, work_mode=site, location="Delhi", question_group="GENERAL_SCREEN",
            authorisation_template_code="JOB_FAST_TRACK",
            criteria=[("communication", W(50)), ("domain", W(50, "Employee relations")), ("total_years", R(5, 10))],
            jd=["Location: Delhi (on site)", "Experience: 5 to 10 years", "Partner with engineering leaders on people matters."],
        )
        self.submit("EMP006", hrbp)
        self.act("EMP006", "withdraw", hrbp, "Updating the JD before approval")


def main():
    db = SessionLocal()
    try:
        if UserService(db).find_user("EMP002") is not None:
            print("Demo data is already loaded (user EMP002 exists). Nothing changed.")
            return 1
        demo = Demo(db)
        with as_user(ADMIN):
            demo.people()
            demo.question_bank()
            demo.resume_criteria()
            demo.candidates()
        demo.all_jobs()
        demo.dispatcher.dispatch_pending()
        print(f"Demo data loaded. Demo users sign in with the password {DEMO_PASSWORD}.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
