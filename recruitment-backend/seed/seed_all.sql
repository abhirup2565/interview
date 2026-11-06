-- Runs every seed file in the right order.
-- From the recruitment-backend folder:  mysql -u root -p hr_db -e "source seed/seed_all.sql"
SOURCE seed/role_access/01_actions.sql;
SOURCE seed/role_access/02_resources.sql;
SOURCE seed/role_access/03_roles.sql;
SOURCE seed/role_access/04_role_permissions.sql;
SOURCE seed/user/01_admin_user.sql;
SOURCE seed/authorisation/01_authoriser_groups.sql;
SOURCE seed/authorisation/02_authorisation_templates.sql;
SOURCE seed/job/01_job_statuses.sql;
SOURCE seed/application/01_application_statuses.sql;
