-- Adds the screening call's analysis to applications (from the Screening service's
-- call_analysis.completed event): status, score, whether the call was complete, and when.
-- Only needed on a database whose applications table was created before this change.
ALTER TABLE applications
    ADD COLUMN call_status VARCHAR(20) NULL,
    ADD COLUMN call_score NUMERIC(5, 2) NULL,
    ADD COLUMN call_complete BOOLEAN NULL,
    ADD COLUMN call_analysed_at DATETIME NULL,
    ADD INDEX ix_applications_call_score (call_score);
