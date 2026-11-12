-- Adds the CV screening's outcome to applications (from the Screening service's
-- screening.completed event): status, score, pass mark, suggestion and when it was screened.
-- Only needed on a database whose applications table was created before this change.
--
-- Also from this change: the SCREENING resource (run seed/role_access again: 02_resources and
-- 04_role_permissions are safe to re-run). People get the new permission in their token at
-- their next sign-in.
ALTER TABLE applications
    ADD COLUMN screening_status VARCHAR(20) NULL,
    ADD COLUMN screening_score NUMERIC(5, 2) NULL,
    ADD COLUMN screening_pass_mark SMALLINT NULL,
    ADD COLUMN screening_suggestion VARCHAR(10) NULL,
    ADD COLUMN screened_at DATETIME NULL,
    ADD INDEX ix_applications_screening_score (screening_score);
