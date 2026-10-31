-- Give the ADMIN role every built-in action on every built-in resource (4 x 10 = 40 rows).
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
      'AUTHORISER', 'AUTHORISER_GROUP', 'AUTHORISATION_TEMPLATE', 'AUTHORISATION_REQUEST'
  )
  AND NOT EXISTS (
      SELECT 1 FROM role_permissions p
      WHERE p.role_id = r.id AND p.action_id = a.id AND p.resource_id = res.id
  );
