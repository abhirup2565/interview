# Seed data

SQL scripts that load the starting data. Start the API once first so the tables exist.

Run order:

1. `role_access/01_actions.sql` – CREATE, READ, UPDATE, DELETE, PUBLISH
2. `role_access/02_resources.sql` – USER, ROLE, ACTION, RESOURCE, PERMISSION, USER_ROLE,
   AUTHORISER, AUTHORISER_GROUP, AUTHORISATION_TEMPLATE, AUTHORISATION_REQUEST,
   JOB, QUESTION, QUESTION_CATEGORY, QUESTION_GROUP, SELECTION_CRITERIA,
   RESUME_CRITERIA, RESUME_CRITERIA_CATEGORY, RESUME_CRITERIA_GROUP
3. `role_access/03_roles.sql` – ADMIN and HR_RECRUITER roles
4. `role_access/04_role_permissions.sql` – CRUD on every resource plus PUBLISH on JOB for ADMIN; jobs,
   question bank (read) and approval requests for HR_RECRUITER
5. `user/01_admin_user.sql` – first admin user with the ADMIN role (edit the values first)
6. `authorisation/01_authoriser_groups.sql` – HR_MANAGERS, FINANCE_MANAGERS, PMO (no members)
7. `authorisation/02_authorisation_templates.sql` – JOB_PUBLISH: HR managers → finance managers → PMO
8. `job/01_job_statuses.sql` – DRAFT, PENDING_APPROVAL, APPROVED, PUBLISHED, ON_HOLD, CANCELLED, ARCHIVED
9. `application/01_application_statuses.sql` – RECEIVED

## Demo data (optional)

For demos, `demo/load_demo_data.py` adds sample users, roles, approvers and templates, a question
bank, resume criteria, candidates and ten jobs in every status (with JD files, approval history and
a second version). It goes through the services, so it needs the seeds above and the EMP001 admin.
Run it once from the `recruitment-backend` folder:

```bash
python -m seed.demo.load_demo_data
```

Demo users EMP002–EMP009 sign in with `demo@123`. EMP001 is put in HR_MANAGERS, so the admin can
approve the Machine Learning Engineer job live. The script does nothing if EMP002 already exists.

## Migrations

The API creates missing tables on start, but it doesn't add columns to tables that
already exist. Run these once on a database created before the change:

- `migrations/2026-11-01_jobs_resume_group.sql` – adds `jobs.resume_criteria_group_id`
- `migrations/2026-11-06_candidates_from_email.sql` – drops the old `candidates` table (full_name, position_applied); the API recreates it with first_name, last_name, email, phone, source
- `migrations/2026-11-09_jobs_resume_pass_mark.sql` – adds `jobs.resume_pass_mark` (1–100, the resume score a CV needs to be suggested as PASS)
- `migrations/2026-11-10_applications_screening.sql` – adds the CV screening's outcome to `applications` (status, score, pass mark, suggestion, screened_at); then re-run `role_access` for the new SCREENING resource

Run them all from the `recruitment-backend` folder with the MySQL client:

```bash
mysql -u root -p hr_db -e "source seed/seed_all.sql"
```

or paste each file into MySQL Workbench in the order above. Every script can be run again safely.
