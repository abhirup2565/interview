# Seed data

SQL scripts that load the starting data. Start the API once first so the tables exist.

Run order:

1. `role_access/01_actions.sql` – CREATE, READ, UPDATE, DELETE
2. `role_access/02_resources.sql` – USER, ROLE, ACTION, RESOURCE, PERMISSION, USER_ROLE,
   AUTHORISER, AUTHORISER_GROUP, AUTHORISATION_TEMPLATE, AUTHORISATION_REQUEST
3. `role_access/03_roles.sql` – ADMIN role
4. `role_access/04_role_permissions.sql` – every action on every resource for ADMIN
5. `user/01_admin_user.sql` – first admin user with the ADMIN role (edit the values first)
6. `authorisation/01_authoriser_groups.sql` – HR_MANAGERS, FINANCE_MANAGERS, PMO (no members)
7. `authorisation/02_authorisation_templates.sql` – JOB_PUBLISH: HR managers → finance managers → PMO

Run them all from the `backend` folder with the MySQL client:

```bash
mysql -u root -p hr_db -e "source seed/seed_all.sql"
```

or paste each file into MySQL Workbench in the order above. Every script can be run again safely.
