-- ADMIN role. Safe to run more than once.
INSERT INTO roles (role, created_by, created_at)
SELECT 'ADMIN', 'SYSTEM', UTC_TIMESTAMP()
FROM DUAL
WHERE NOT EXISTS (SELECT 1 FROM roles WHERE role = 'ADMIN');
