# Smart Campus Problem Reporting System

A campus maintenance portal for students to report problems and for staff to review, assign, and resolve them. Built with Flask, MySQL, and server-rendered HTML.

## Features

- Students can register, submit reports with photos, and track their status.
- Administrators can review reports, assign workers, and manage worker service skills.
- Workers can update assigned work and provide a completion photo.
- Report details show status history. The portal also includes notifications, profiles, and password reset links.
- Optional email delivery notifies students when their reports are resolved.

## Requirements

- Python 3.11 or newer
- MySQL 8 or newer

## Local setup

Run these commands from the project root.

1. Create and activate a virtual environment, then install dependencies.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r Backend/requirements.txt
   ```

   On macOS or Linux, activate with `source .venv/bin/activate`.

2. Copy `.env.example` to `.env` and fill in the MySQL settings. Set `SECRET_KEY` to a random value of at least 32 characters. You can generate one with `python -c "import secrets; print(secrets.token_hex(32))"`. Keep `COOKIE_SECURE=0` for local HTTP.

3. Initialize the database.

   ```bash
   mysql -u your_mysql_user -p < database/schema.sql
   ```

   In PowerShell, you can instead run the SQL file in MySQL Workbench. See [SETUP.md](SETUP.md) for migrations for existing databases.

4. Create staff accounts. The scripts prompt for passwords.

   ```bash
   python Backend/create_staff.py --name "Campus Admin" --email admin@campus.edu --role ADMIN
   python Backend/create_staff.py --name "Maintenance Worker" --email worker@campus.edu --role WORKER
   ```

5. Start the app.

   ```bash
   python Backend/app.py
   ```

   Open [http://127.0.0.1:5000](http://127.0.0.1:5000). Public registration creates student accounts.

## Email configuration

For resolution emails and password reset links, configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM` in `.env`. Set `APP_BASE_URL` to the public HTTPS origin for deployed instances.

## Project structure

- `Backend/` — Flask application, database connections, staff tools, and tests
- `Frontend/Templates/` — HTML templates
- `Frontend/Static/` — CSS, JavaScript, and images
- `database/` — schema and migrations
- `Uploads/` — locally stored report photos

## Development checks

```bash
pip install -r Backend/requirements-dev.txt
ruff check Backend
pytest Backend/tests
```

The test suite does not require a running MySQL server. To check the configured database connection, run `python Backend/check_db.py`.

See [SETUP.md](SETUP.md) for additional setup and migration details.
