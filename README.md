# Smart Campus Problem Reporting System

A web application for reporting and managing campus maintenance issues. Students can submit reports and follow their progress, while administrators review and assign work and campus workers update assigned reports.

## Features

- Student, worker, and administrator accounts with role-based access.
- Issue reports with required photos, category, location, and description.
- Report review, worker assignment, due dates, and status history.
- Worker service-skill profiles and completion-photo uploads.
- In-app notifications, unread indicators, and profile pages.
- Password reset and email notifications when SMTP is configured.
- Light and dark themes.
- Image validation, CSRF protection, and temporary login lockouts after repeated failures.

## Technology

- Python 3.11 or newer
- Flask
- MySQL 8 or newer
- HTML, CSS, and JavaScript

## Setup

### 1. Create a virtual environment and install packages

From the project root:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r Backend/requirements.txt
```

On macOS or Linux, activate the environment with:

```bash
source .venv/bin/activate
```

### 2. Configure environment variables

Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

Set a strong `SECRET_KEY` (at least 32 characters) and fill in the MySQL connection settings in `.env`. Generate a key with:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Keep `.env` private and do not commit it. To enable password-reset, worker-assignment, and report-resolution emails, also configure the SMTP settings in `.env`. See [SETUP.md](SETUP.md) for details and database migration instructions.

### 3. Create the database

Create the tables and seed the default report categories from the project root:

```bash
mysql -u your_mysql_user -p < database/schema.sql
```

If you are upgrading an existing database, apply the required migration files listed in [SETUP.md](SETUP.md). Do not rerun migrations that your database already has unless their instructions say they are safe to rerun.

### 4. Create an administrator account

Use the staff script to create the first administrator account. Replace the example name and email with the actual administrator's details; the script securely prompts for a password:

```bash
python Backend/create_staff.py --name "Administrator name" --email admin@your-campus.edu --role ADMIN
```

To add a worker, sign in as an administrator, open **Campus workers**, approve their institutional email, and choose their service skills. The worker then opens **Set up worker account** and registers with that exact email, their name, and a password.
### 5. Start the application

```bash
python Backend/app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

## Run checks

Install the development tools and run the automated checks:

```bash
pip install -r Backend/requirements-dev.txt
ruff check Backend
pytest Backend/tests
python -m py_compile Backend/app.py Backend/db.py Backend/create_staff.py
```

## Project layout

```text
Backend/                 Flask application, database helpers, and staff account script
Frontend/Templates/      HTML templates
Frontend/Static/         CSS and JavaScript assets
database/                MySQL schema and migration scripts
Uploads/                 Validated report and completion photos (created at runtime)
.env.example             Environment variable template
SETUP.md                 Detailed setup and migration notes
```

For a database connection check, finish the environment and schema setup, then run `python Backend/check_db.py`.

