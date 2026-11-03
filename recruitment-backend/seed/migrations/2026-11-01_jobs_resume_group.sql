-- Adds a job's resume criteria group (resume shortlisting criteria).
-- Only needed on a database whose jobs table was created before this change;
-- start the API first so the resume_criteria_groups table exists.
ALTER TABLE jobs
    ADD COLUMN resume_criteria_group_id INT NULL AFTER question_group_id,
    ADD INDEX ix_jobs_resume_criteria_group_id (resume_criteria_group_id),
    ADD CONSTRAINT jobs_ibfk_resume_criteria_group
        FOREIGN KEY (resume_criteria_group_id) REFERENCES resume_criteria_groups (id) ON DELETE RESTRICT;
