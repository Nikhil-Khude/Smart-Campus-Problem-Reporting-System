# Developer notes

## Start the app

Use Python 3.11+ and MySQL 8+.

1. Create a virtual environment and install the app packages from the project root:

   ```bash
   python -m venv .venv
   # Windows PowerShell
   .venv\Scripts\Activate.ps1
   # macOS or Linux
   source .venv/bin/activate
   pip install -r Backend/requirements.txt
   ```

2. Copy `.env.example` to `.env`. Generate `SECRET_KEY` with:

   ```bash
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

   Fill in the MySQL settings. Keep `COOKIE_SECURE=0` for local HTTP and set it to `1` when serving the app over HTTPS.

   To email students when a worker resolves their report, also set `SMTP_HOST`, `SMTP_PORT` (usually `587`), `SMTP_USERNAME`, `SMTP_PASSWORD` (the mailbox provider's app password), and `SMTP_FROM`. The app uses STARTTLS and attaches the worker's required completion photo to the resolution email. Keep all SMTP credentials in your local `.env`; do not commit them. The report will still be marked resolved if SMTP is unavailable; the worker will see an error message and Flask will log the failure.

3. Create the database tables and categories:

   ```bash
   mysql -u your_mysql_user -p < database/schema.sql
   ```

   The script is safe to rerun. It creates the status-history and login-attempt tables and seeds missing categories; it does not replace existing rows.

4. Add the worker completion-photo column. This migration is safe to run after the schema setup and skips the change if the column already exists:

   ```bash
   mysql -u your_mysql_user -p < database/worker_completion_photo_migration.sql
   ```

   In MySQL Workbench, open and run the same SQL file. Existing and fresh databases can both use it.

5. Add service skill tables for worker profiles. Fresh databases already get these tables from `database/schema.sql`. For an existing database, run this once after the worker registration table exists:

   ```bash
   mysql -u your_mysql_user -p < database/worker_service_skills_migration.sql
   ```

   In MySQL Workbench, open and run the same SQL file. Admins can then assign one or more service skills to a pending worker email. The chosen skills carry over when the worker finishes account setup.

6. Create staff accounts from a trusted terminal. The script asks for a password without echoing it:

   ```bash
   python Backend/create_staff.py --name "Campus Admin" --email admin@campus.edu --role ADMIN
   python Backend/create_staff.py --name "Maintenance Worker" --email worker@campus.edu --role WORKER
   ```

7. Start the server from the project root:

   ```bash
   python Backend/app.py
   ```

   Visit `http://127.0.0.1:5000`.

## Where to look

- `Backend/app.py` contains the Flask routes, access checks and report workflow.
- `Backend/db.py` reads `.env` and opens MySQL connections.
- `Backend/create_staff.py` creates administrator and worker accounts.
- `database/schema.sql` defines users, reports, assignments and status history.
- `Frontend/Templates` contains the pages; `Frontend/Static/CSS/style.css` holds the portal styles.
- `Uploads` stores validated, server-named report photos and is ignored by Git.

Report status moves from `SUBMITTED` to review, assignment, work in progress and resolution. Each change is written to `REPORT_STATUS_HISTORY` and shown on the report detail page. Staff roles are created from the terminal; the public registration form only creates student accounts.

## Checks

Install the test tools and run the checks from the project root:

```bash
pip install -r Backend/requirements-dev.txt
ruff check Backend
pytest Backend/tests
python -m py_compile Backend/app.py Backend/db.py Backend/create_staff.py
```

The pytest suite covers access rules, valid report transitions, CSRF protection, secret-key checks and image uploads. It does not need a running MySQL server. Run `ruff format Backend` to apply the configured Python formatter before committing.

To check the database connection manually, run `python Backend/check_db.py` after setting up `.env` and the schema.

## Password reset links

Password reset links use the SMTP settings already listed in `.env.example`. Each link expires after 30 minutes and can be used once. Set `APP_BASE_URL` to the public HTTPS origin before deployment so emails always point to the live site. Leave it blank for local testing; the link then uses the address from which the request was submitted.

For a new database, `database/schema.sql` creates the reset-token table. If the database already exists, apply this migration once from the project root:

```bash
mysql -u your_mysql_user -p < database/password_reset_migration.sql
```

After the migration, the Forgot Password page can send reset links to registered student, worker and administrator accounts.
