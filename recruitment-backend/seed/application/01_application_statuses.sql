-- Application states. The codes must match ApplicationStatusCode in app/models/application/application.py.
-- Safe to run more than once: existing codes are skipped.
INSERT INTO application_statuses (code, name, created_by, created_at)
SELECT v.code, v.name, 'SYSTEM', UTC_TIMESTAMP()
FROM (
    SELECT 'RECEIVED' AS code, 'Received' AS name
) AS v
WHERE NOT EXISTS (SELECT 1 FROM application_statuses s WHERE s.code = v.code);
