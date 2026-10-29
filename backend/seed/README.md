# Seed data

SQL scripts that load the starting data. Start the API once first so the tables exist.

Run order:

1. `role_access/01_actions.sql` – CREATE, READ, UPDATE, DELETE
2. `role_access/02_resources.sql` – USER, ROLE, ACTION, RESOURCE, PERMISSION, USER_ROLE
3. `role_access/03_roles.sql` – ADMIN role
4. `role_access/04_role_permissions.sql` – every action on every resource for ADMIN
5. `user/01_admin_user.sql` – first admin user with the ADMIN role (edit the values first)

Run them all from the `backend` folder with the MySQL client:

```bash
mysql -u root -p hr_db -e "source seed/seed_all.sql"
```

or paste each file into MySQL Workbench in the order above. Every script can be run again safely.
