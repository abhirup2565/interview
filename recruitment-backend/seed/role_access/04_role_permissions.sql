-- Give the ADMIN role every built-in action on every built-in resource (4 x 22 = 88 rows).
-- Safe to run more than once: existing permissions are skipped.
INSERT INTO role_permissions (role_id, action_id, resource_id, created_by, created_at)
SELECT r.id, a.id, res.id, 'SYSTEM', UTC_TIMESTAMP()
FROM roles r
CROSS JOIN actions a
CROSS JOIN resources res
WHERE r.role = 'ADMIN'
  AND a.action_code IN ('CREATE', 'READ', 'UPDATE', 'DELETE')
  AND res.resource_code IN (
      'USER', 'ROLE', 'ACTION', 'RESOURCE', 'PERMISSION', 'USER_ROLE',
      'AUTHORISER', 'AUTHORISER_GROUP', 'AUTHORISATION_TEMPLATE', 'AUTHORISATION_REQUEST',
      'JOB', 'QUESTION', 'QUESTION_CATEGORY', 'QUESTION_GROUP', 'SELECTION_CRITERIA',
      'RESUME_CRITERIA', 'RESUME_CRITERIA_CATEGORY', 'RESUME_CRITERIA_GROUP',
      'CANDIDATE', 'APPLICATION', 'INBOUND_EMAIL', 'SCREENING'
  )
  AND NOT EXISTS (
      SELECT 1 FROM role_permissions p
      WHERE p.role_id = r.id AND p.action_id = a.id AND p.resource_id = res.id
  );

-- ADMIN may also publish, hold, resume and cancel jobs (1 row). Safe to run more than once.
INSERT INTO role_permissions (role_id, action_id, resource_id, created_by, created_at)
SELECT r.id, a.id, res.id, 'SYSTEM', UTC_TIMESTAMP()
FROM roles r
JOIN actions a ON a.action_code = 'PUBLISH'
JOIN resources res ON res.resource_code = 'JOB'
WHERE r.role = 'ADMIN'
  AND NOT EXISTS (
      SELECT 1 FROM role_permissions p
      WHERE p.role_id = r.id AND p.action_id = a.id AND p.resource_id = res.id
  );

-- HR_RECRUITER: create, view and edit jobs, read the question bank, submit jobs for
-- approval, and see candidates, applications, received application mails and CV screening
-- results (16 rows).
-- Safe to run more than once.
INSERT INTO role_permissions (role_id, action_id, resource_id, created_by, created_at)
SELECT r.id, a.id, res.id, 'SYSTEM', UTC_TIMESTAMP()
FROM roles r
JOIN (
    SELECT 'CREATE' AS action_code, 'JOB' AS resource_code
    UNION ALL SELECT 'READ', 'JOB'
    UNION ALL SELECT 'UPDATE', 'JOB'
    UNION ALL SELECT 'READ', 'QUESTION'
    UNION ALL SELECT 'READ', 'QUESTION_CATEGORY'
    UNION ALL SELECT 'READ', 'QUESTION_GROUP'
    UNION ALL SELECT 'READ', 'SELECTION_CRITERIA'
    UNION ALL SELECT 'READ', 'RESUME_CRITERIA'
    UNION ALL SELECT 'READ', 'RESUME_CRITERIA_CATEGORY'
    UNION ALL SELECT 'READ', 'RESUME_CRITERIA_GROUP'
    UNION ALL SELECT 'CREATE', 'AUTHORISATION_REQUEST'
    UNION ALL SELECT 'READ', 'AUTHORISATION_REQUEST'
    UNION ALL SELECT 'READ', 'CANDIDATE'
    UNION ALL SELECT 'READ', 'APPLICATION'
    UNION ALL SELECT 'READ', 'INBOUND_EMAIL'
    UNION ALL SELECT 'READ', 'SCREENING'
) AS g
JOIN actions a ON a.action_code = g.action_code
JOIN resources res ON res.resource_code = g.resource_code
WHERE r.role = 'HR_RECRUITER'
  AND NOT EXISTS (
      SELECT 1 FROM role_permissions p
      WHERE p.role_id = r.id AND p.action_id = a.id AND p.resource_id = res.id
  );
