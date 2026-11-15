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
    UNION ALL SELECT 'JOB', 'Jobs with their selection and resume criteria'
    UNION ALL SELECT 'QUESTION', 'Question bank questions'
    UNION ALL SELECT 'QUESTION_CATEGORY', 'Question categories'
    UNION ALL SELECT 'QUESTION_GROUP', 'Question groups and their questions'
    UNION ALL SELECT 'SELECTION_CRITERIA', 'Selection criteria jobs can use'
    UNION ALL SELECT 'RESUME_CRITERIA', 'Resume shortlisting criteria'
    UNION ALL SELECT 'RESUME_CRITERIA_CATEGORY', 'Resume criteria categories'
    UNION ALL SELECT 'RESUME_CRITERIA_GROUP', 'Resume criteria groups and their criteria'
    UNION ALL SELECT 'CANDIDATE', 'Candidates (created from application mails)'
    UNION ALL SELECT 'APPLICATION', 'Applications to jobs, with their resumes'
    UNION ALL SELECT 'INBOUND_EMAIL', 'Application mails received by the Notification service'
    UNION ALL SELECT 'SCREENING', 'CV screening results of the Screening service'
    UNION ALL SELECT 'COMMS', 'Screening-call invitations and transcripts (comms_and_voice service)'
) AS v
WHERE NOT EXISTS (SELECT 1 FROM resources r WHERE r.resource_code = v.resource_code);
