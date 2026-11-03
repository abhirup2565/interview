-- JOB_PUBLISH: a job must be approved by HR managers, then finance managers, then the PMO
-- before it is published. Needs 01_authoriser_groups.sql first.
-- Safe to run more than once: an existing template or step is left unchanged.
INSERT INTO authorisation_templates (code, description, created_by, created_at)
SELECT 'JOB_PUBLISH', 'Approval before a job is published', 'SYSTEM', UTC_TIMESTAMP()
FROM DUAL
WHERE NOT EXISTS (SELECT 1 FROM authorisation_templates WHERE code = 'JOB_PUBLISH');

INSERT INTO authorisation_template_steps
    (authorisation_template_id, step_no, is_group, authoriser_group_id, authoriser_id, created_by, created_at)
SELECT t.id, v.step_no, 1, g.id, NULL, 'SYSTEM', UTC_TIMESTAMP()
FROM (
    SELECT 1 AS step_no, 'HR_MANAGERS' AS group_code
    UNION ALL SELECT 2, 'FINANCE_MANAGERS'
    UNION ALL SELECT 3, 'PMO'
) AS v
JOIN authorisation_templates t ON t.code = 'JOB_PUBLISH'
JOIN authoriser_groups g ON g.code = v.group_code
WHERE NOT EXISTS (
    SELECT 1 FROM authorisation_template_steps s
    WHERE s.authorisation_template_id = t.id AND s.step_no = v.step_no
);
