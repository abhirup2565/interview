-- Built-in resources protected by the API.
-- Safe to run more than once: existing codes are skipped.
INSERT INTO resources (resource_code, resource_description, created_by, created_at)
SELECT v.resource_code, v.resource_description, 'SYSTEM', UTC_TIMESTAMP()
FROM (
    SELECT 'USER' AS resource_code, 'User accounts' AS resource_description
    UNION ALL SELECT 'ROLE', 'Roles'
    UNION ALL SELECT 'ACTION', 'Actions that can be granted'
    UNION ALL SELECT 'RESOURCE', 'Resources that can be protected'
    UNION ALL SELECT 'PERMISSION', 'Role permissions'
    UNION ALL SELECT 'USER_ROLE', 'User role assignments'
    UNION ALL SELECT 'AUTHORISER', 'People who can approve steps'
    UNION ALL SELECT 'AUTHORISER_GROUP', 'Authoriser groups and their members'
    UNION ALL SELECT 'AUTHORISATION_TEMPLATE', 'Approval chains and their steps'
    UNION ALL SELECT 'AUTHORISATION_REQUEST', 'Approval requests (view, start, cancel)'
) AS v
WHERE NOT EXISTS (SELECT 1 FROM resources r WHERE r.resource_code = v.resource_code);
