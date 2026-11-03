-- Built-in actions used by the API permission checks.
-- Safe to run more than once: existing codes are skipped.
INSERT INTO actions (action_code, created_by, created_at)
SELECT v.action_code, 'SYSTEM', UTC_TIMESTAMP()
FROM (
    SELECT 'CREATE' AS action_code
    UNION ALL SELECT 'READ'
    UNION ALL SELECT 'UPDATE'
    UNION ALL SELECT 'DELETE'
    UNION ALL SELECT 'PUBLISH'  -- publish, hold, resume or cancel a job
) AS v
WHERE NOT EXISTS (SELECT 1 FROM actions a WHERE a.action_code = v.action_code);
