-- Authoriser groups for the job approval chain. Members are added later (real employees).
-- Safe to run more than once: existing codes are skipped.
INSERT INTO authoriser_groups (code, description, created_by, created_at)
SELECT v.code, v.description, 'SYSTEM', UTC_TIMESTAMP()
FROM (
    SELECT 'HR_MANAGERS' AS code, 'HR managers (any one can approve)' AS description
    UNION ALL SELECT 'FINANCE_MANAGERS', 'Finance managers (any one can approve)'
    UNION ALL SELECT 'PMO', 'Project management office'
) AS v
WHERE NOT EXISTS (SELECT 1 FROM authoriser_groups g WHERE g.code = v.code);
