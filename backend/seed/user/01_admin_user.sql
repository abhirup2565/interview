-- First admin user, with the ADMIN role.
-- Run after seed/role_access/*.sql.
-- Change the employee ID (in BOTH statements), name and password before running.
-- NOTE: the password is stored as plain text until password hashing is added.
-- Safe to run more than once: an existing user is left unchanged.

INSERT INTO users (name, employee_id, password, is_active, created_by, created_at)
SELECT 'Admin', 'EMP001', 'ChangeMe@123', 1, 'SYSTEM', UTC_TIMESTAMP()
FROM DUAL
WHERE NOT EXISTS (SELECT 1 FROM users WHERE employee_id = 'EMP001');

INSERT INTO user_role_mappings (employee_id, role_id, is_active, created_by, created_at)
SELECT u.employee_id, r.id, 1, 'SYSTEM', UTC_TIMESTAMP()
FROM users u
JOIN roles r ON r.role = 'ADMIN'
WHERE u.employee_id = 'EMP001'
  AND NOT EXISTS (
      SELECT 1 FROM user_role_mappings m
      WHERE m.employee_id = u.employee_id AND m.role_id = r.id
  );
