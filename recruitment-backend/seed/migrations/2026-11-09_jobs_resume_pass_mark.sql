-- Adds a job's resume pass mark: the resume score (out of 100) a CV needs to be suggested as PASS.
-- Only needed on a database whose jobs table was created before this change.
-- Existing jobs keep NULL: published versions show the score only; drafts must set one before
-- they're sent for approval.
--
-- Also from this change (no SQL needed): RANGE criteria and YES_NO criteria expecting "yes" take
-- a weightage too, and every weightage of a job's list counts towards the 100. Drafts saved
-- before it are asked for the missing weightages when they're submitted.
ALTER TABLE jobs
    ADD COLUMN resume_pass_mark SMALLINT NULL AFTER resume_criteria_group_id,
    ADD CONSTRAINT ck_job_resume_pass_mark CHECK (resume_pass_mark IS NULL OR resume_pass_mark BETWEEN 1 AND 100);
