-- Built-in roles: ADMIN (everything) and HR_RECRUITER (creates jobs).
-- Safe to run more than once: existing roles are skipped.
INSERT INTO roles (role, created_by, created_at)
SELECT v.role, 'SYSTEM', UTC_TIMESTAMP()
FROM (
    SELECT 'ADMIN' AS role
    UNION ALL SELECT 'HR_RECRUITER'
) AS v
WHERE NOT EXISTS (SELECT 1 FROM roles r WHERE r.role = v.role);
