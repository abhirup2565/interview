-- Candidates are now created only from application mails, with first_name, last_name, email,
-- phone and source (instead of full_name and position_applied). The old table only held demo
-- rows, so it is dropped; the API recreates it (with applications and application_statuses)
-- on its next start. Run once, then run seed/seed_all.sql.
DROP TABLE IF EXISTS candidates;
