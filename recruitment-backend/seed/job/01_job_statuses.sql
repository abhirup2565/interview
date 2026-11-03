-- Job states. The codes must match JobStatusCode in app/models/job/enums.py.
-- Safe to run more than once: existing codes are skipped.
INSERT INTO job_statuses (code, name, created_by, created_at)
SELECT v.code, v.name, 'SYSTEM', UTC_TIMESTAMP()
FROM (
    SELECT 'DRAFT' AS code, 'Draft' AS name
    UNION ALL SELECT 'PENDING_APPROVAL', 'Pending approval'
    UNION ALL SELECT 'APPROVED', 'Approved'
    UNION ALL SELECT 'PUBLISHED', 'Published'
    UNION ALL SELECT 'ON_HOLD', 'On hold'
    UNION ALL SELECT 'CANCELLED', 'Cancelled'
    UNION ALL SELECT 'ARCHIVED', 'Archived'
) AS v
WHERE NOT EXISTS (SELECT 1 FROM job_statuses s WHERE s.code = v.code);
