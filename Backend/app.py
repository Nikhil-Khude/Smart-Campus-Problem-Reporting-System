import hashlib
import hmac
import os
import re
import secrets
import smtplib
import ssl
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr
from functools import wraps
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from flask import Flask, flash, jsonify, redirect, render_template, request, send_from_directory, session, url_for
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db_connection

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "Uploads"
MAX_IMAGE_SIZE = 10 * 1024 * 1024
LOGIN_FAILURE_LIMIT = 5
LOGIN_WINDOW = timedelta(minutes=15)
LOGIN_LOCK_TIME = timedelta(minutes=15)
PASSWORD_RESET_TOKEN_TTL = timedelta(minutes=30)
PASSWORD_POLICY = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9\s])\S{8,128}$")
WORKER_SERVICE_SKILLS = (
    "Accessibility",
    "Cleaning",
    "Electrical",
    "Grounds",
    "IT & equipment",
    "Plumbing",
    "Safety",
)

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "Frontend" / "Templates"),
    static_folder=str(BASE_DIR / "Frontend" / "Static"),
)
secret_key = os.getenv("SECRET_KEY", "")
def validate_secret_key(value):
    if len(value) < 32:
        raise RuntimeError("Set SECRET_KEY in .env to a random value with at least 32 characters.")
    return value

app.config["SECRET_KEY"] = validate_secret_key(secret_key)
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)
app.config["MAX_CONTENT_LENGTH"] = MAX_IMAGE_SIZE + 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("COOKIE_SECURE", "0").lower() in {"1", "true", "yes"}


@app.context_processor
def inject_csrf_token():
    return {"csrf_token": lambda: session.setdefault("_csrf_token", secrets.token_urlsafe(32))}


@app.before_request
def validate_csrf_token():
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return None

    expected = session.get("_csrf_token")
    submitted = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
    if not expected or not submitted or not hmac.compare_digest(expected, submitted):
        return "Invalid CSRF token.", 400
    return None


def login_attempt_key(secret, client_ip, email):
    value = f"{client_ip}:{email.strip().lower()}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), value, hashlib.sha256).hexdigest()


def login_is_locked(cursor, identifier, now=None):
    cursor.execute("SELECT locked_until FROM AUTH_LOGIN_ATTEMPT WHERE identifier = %s", (identifier,))
    attempt = cursor.fetchone()
    return bool(attempt and attempt["locked_until"] and attempt["locked_until"] > (now or datetime.now()))


def record_login_failure(cursor, identifier, now=None):
    now = now or datetime.now()
    cursor.execute(
        "SELECT failed_attempts, first_attempt_at, locked_until FROM AUTH_LOGIN_ATTEMPT WHERE identifier = %s FOR UPDATE",
        (identifier,),
    )
    attempt = cursor.fetchone()
    if not attempt:
        cursor.execute(
            "INSERT INTO AUTH_LOGIN_ATTEMPT (identifier, failed_attempts, first_attempt_at) VALUES (%s, 1, %s)",
            (identifier, now),
        )
        return

    if attempt["first_attempt_at"] < now - LOGIN_WINDOW:
        cursor.execute(
            "UPDATE AUTH_LOGIN_ATTEMPT SET failed_attempts = 1, first_attempt_at = %s, locked_until = NULL WHERE identifier = %s",
            (now, identifier),
        )
        return

    failures = attempt["failed_attempts"] + 1
    locked_until = now + LOGIN_LOCK_TIME if failures >= LOGIN_FAILURE_LIMIT else attempt["locked_until"]
    cursor.execute(
        "UPDATE AUTH_LOGIN_ATTEMPT SET failed_attempts = %s, locked_until = %s WHERE identifier = %s",
        (failures, locked_until, identifier),
    )


def save_uploaded_image(upload, upload_dir=UPLOAD_DIR):
    """Validate the image bytes and write a fresh, server-named copy."""
    if not upload or not upload.filename:
        raise ValueError("Choose an image to upload.")

    upload.stream.seek(0, os.SEEK_END)
    size = upload.stream.tell()
    upload.stream.seek(0)
    if size > MAX_IMAGE_SIZE:
        raise ValueError("Image must be 10 MB or smaller.")

    try:
        with Image.open(upload.stream) as source:
            if source.format not in {"PNG", "JPEG", "WEBP"}:
                raise ValueError("Image must be PNG, JPG or WEBP.")
            if source.width * source.height > 25_000_000:
                raise ValueError("Image dimensions are too large.")
            source.verify()

        upload.stream.seek(0)
        with Image.open(upload.stream) as source:
            image = ImageOps.exif_transpose(source)
            image.load()
            image_format = source.format
            if image_format == "JPEG" and image.mode not in {"RGB", "L"}:
                image = image.convert("RGB")
            elif image_format == "WEBP" and image.mode not in {"RGB", "RGBA"}:
                image = image.convert("RGBA" if "A" in image.getbands() else "RGB")

            extension = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}[image_format]
            filename = f"{uuid4().hex}.{extension}"
            destination = Path(upload_dir)
            destination.mkdir(parents=True, exist_ok=True)
            image.save(destination / filename, format=image_format, optimize=True)
            return filename
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("The uploaded file is not a valid image.") from error



def send_smtp_message(message):
    """Send an email using the SMTP settings from the project .env file."""
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_username = os.getenv("SMTP_USERNAME", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "")
    sender_email = os.getenv("SMTP_FROM", "").strip()

    if not all((smtp_host, smtp_username, smtp_password, sender_email)):
        raise RuntimeError("Configure SMTP_HOST, SMTP_USERNAME, SMTP_PASSWORD and SMTP_FROM in .env.")
    if "From" not in message:
        message["From"] = formataddr(("Smart Campus Administration", sender_email))

    with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as smtp:
        smtp.ehlo()
        smtp.starttls(context=ssl.create_default_context())
        smtp.ehlo()
        smtp.login(smtp_username, smtp_password)
        smtp.send_message(message)


def send_resolution_email(recipient_email, student_name, report_id, report_title, completion_photo_path):
    """Email the student a clear summary when their campus report is resolved."""
    if not recipient_email:
        raise RuntimeError("The report does not have a student email address.")

    reference = f"SC-{report_id:04d}"
    resolution_date = datetime.now().strftime("%d %B %Y")
    message = EmailMessage()
    message["Subject"] = f"Your Smart Campus report {reference} has been resolved"
    message["From"] = formataddr(("Smart Campus Administration", os.getenv("SMTP_FROM", "").strip()))
    message["To"] = recipient_email
    message.set_content(
        f"Dear {student_name},\n\n"
        "We are pleased to inform you that your reported problem has been successfully resolved.\n\n"
        "Report Details:\n\n"
        f"- Report ID: {reference}\n"
        f"- Issue: {report_title}\n"
        "- Status: Resolved\n"
        f"- Resolution Date: {resolution_date}\n\n"
        "The campus team has taken the necessary action to resolve your reported issue. "
        "The completion photo is attached.\n\n"
        "Kindly log in to your student portal and verify the resolution.\n\n"
        "Thank you for your patience and cooperation.\n\n"
        "Regards,\n"
        "Smart Campus Administration\n"
        "Smart Campus Problem Reporting System"
    )
    photo_path = Path(completion_photo_path)
    image_type = {".jpg": "jpeg", ".png": "png", ".webp": "webp"}[photo_path.suffix.lower()]
    message.add_attachment(
        photo_path.read_bytes(),
        maintype="image",
        subtype=image_type,
        filename=f"{reference}-completion{photo_path.suffix.lower()}",
    )
    send_smtp_message(message)

def send_worker_assignment_email(worker_email, worker_name, report_id, report_title, category_name, location, due_date):
    """Tell a worker when a campus report is assigned to their account."""
    if not worker_email:
        raise RuntimeError("The worker does not have an email address.")

    reference = f"SC-{report_id:04d}"
    target_date = due_date.strftime("%d %B %Y") if due_date else "To be confirmed"
    message = EmailMessage()
    message["Subject"] = f"New campus task assigned: {reference}"
    message["To"] = worker_email
    message.set_content(
        f"Dear {worker_name},\n\n"
        "A new campus report has been assigned to you.\n\n"
        "Task Details:\n\n"
        f"- Report ID: {reference}\n"
        f"- Issue: {report_title}\n"
        f"- Category: {category_name}\n"
        f"- Location: {location or 'Not provided'}\n"
        f"- Target date: {target_date}\n\n"
        "Sign in to your Smart Campus worker account and open My tasks to review the assignment.\n\n"
        "Regards,\n"
        "Smart Campus Administration\n"
        "Smart Campus Problem Reporting System"
    )
    send_smtp_message(message)


def create_password_reset_token():
    """Return a one-time token and its SHA-256 digest for database storage."""
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return token, token_hash


def build_password_reset_url(token):
    """Use the configured public origin when building emailed reset links."""
    reset_path = url_for("reset_password", token=token)
    base_url = os.getenv("APP_BASE_URL", "").strip()
    if not base_url:
        return url_for("reset_password", token=token, _external=True)

    parsed_url = urlsplit(base_url)
    if (
        parsed_url.scheme not in {"http", "https"}
        or not parsed_url.netloc
        or parsed_url.path not in {"", "/"}
        or parsed_url.query
        or parsed_url.fragment
    ):
        raise RuntimeError("APP_BASE_URL must be an HTTP(S) origin without a path.")
    return f"{base_url.rstrip('/')}{reset_path}"

def send_password_reset_email(recipient_email, student_name, reset_url):
    """Email a short-lived reset link to the account's registered address."""
    message = EmailMessage()
    message["Subject"] = "Reset your Smart Campus password"
    message["To"] = recipient_email
    message.set_content(
        f"Dear {student_name},\n\n"
        "We received a request to reset the password for your Smart Campus account.\n\n"
        "Use this link to choose a new password:\n"
        f"{reset_url}\n\n"
        "The link expires in 30 minutes and can only be used once. "
        "If you did not request this change, you can ignore this email.\n\n"
        "Regards,\n"
        "Smart Campus Administration\n"
        "Smart Campus Problem Reporting System"
    )
    send_smtp_message(message)

def record_email_notification(report_id, user_id):
    """Record a successfully sent report email for the notification history."""
    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute(
            "INSERT INTO EMAIL_NOTIFICATION (report_id, user_id, sent_at) "
            "VALUES (%s, %s, CURRENT_TIMESTAMP)",
            (report_id, user_id),
        )
        connection.commit()
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        close_db(cursor, connection)

def close_db(cursor=None, connection=None):
    if cursor:
        cursor.close()
    if connection and connection.is_connected():
        connection.close()


def roles_required(*roles):
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                return redirect(url_for("login"))
            if session.get("role") not in roles:
                flash("You do not have access to that page.", "error")
                return redirect(url_for("dashboard"))
            return view(*args, **kwargs)

        return wrapped

    return decorate


def can_view_report(role, user_id, owner_id, assigned_worker_ids=()):
    if role == "ADMIN":
        return True
    if role == "STUDENT":
        return user_id == owner_id
    if role == "WORKER":
        return user_id in assigned_worker_ids
    return False


def can_transition_status(current_status, next_status, role, has_assignment=False):
    if role == "ADMIN":
        admin_steps = {
            "SUBMITTED": {"UNDER_REVIEW", "REJECTED", "ASSIGNED"},
            "UNDER_REVIEW": {"UNDER_REVIEW", "REJECTED", "ASSIGNED"},
            "ASSIGNED": {"ASSIGNED"},
            "IN_PROGRESS": {"ASSIGNED"},
        }
        return next_status in admin_steps.get(current_status, set())
    if role == "WORKER" and has_assignment:
        return (current_status, next_status) in {
            ("ASSIGNED", "IN_PROGRESS"),
            ("IN_PROGRESS", "RESOLVED"),
        }
    return False


def record_status_change(cursor, report_id, user_id, previous_status, next_status, note=None):
    if previous_status == next_status:
        return
    cursor.execute(
        "INSERT INTO REPORT_STATUS_HISTORY (report_id, changed_by, old_status, new_status, note) "
        "VALUES (%s, %s, %s, %s, %s)",
        (report_id, user_id, previous_status, next_status, note),
    )


def fetch_status_history(report_id):
    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT history.old_status, history.new_status, history.note, history.changed_at, "
            "staff.full_name AS changed_by_name FROM REPORT_STATUS_HISTORY history "
            "LEFT JOIN `USER` staff ON staff.user_id = history.changed_by "
            "WHERE history.report_id = %s ORDER BY history.changed_at, history.history_id",
            (report_id,),
        )
        return cursor.fetchall()
    finally:
        close_db(cursor, connection)


def get_categories():
    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """SELECT category_id, category_name FROM CATEGORY
               WHERE category_name IN ('Accessibility', 'Cleaning', 'Electrical', 'Grounds', 'IT & equipment', 'Plumbing', 'Safety')
               ORDER BY category_name"""
        )
        return cursor.fetchall()
    finally:
        close_db(cursor, connection)


@app.route("/")
def home():
    return redirect(url_for("dashboard")) if session.get("user_id") else render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")
    if len(full_name) < 2 or len(full_name) > 100:
        return render_template("register.html", error="Enter a valid full name (2–100 characters).")
    if not email or len(email) > 150 or "@" not in email:
        return render_template("register.html", error="Enter a valid institutional email address.")
    if len(password) < 8 or len(password) > 128:
        return render_template("register.html", error="Password must be between 8 and 128 characters.")
    if password != confirm_password:
        return render_template("register.html", error="Passwords do not match.")
    if not request.form.get("terms"):
        return render_template("register.html", error="Please accept the terms and conditions.")

    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute("SELECT user_id FROM `USER` WHERE institutional_email = %s", (email,))
        if cursor.fetchone():
            return render_template("register.html", error="An account with this email already exists.")
        cursor.execute(
            "SELECT registration_id FROM WORKER_REGISTRATION WHERE institutional_email = %s",
            (email,),
        )
        if cursor.fetchone():
            return render_template(
                "register.html",
                error="This email is reserved for worker account setup. Choose Worker on the sign-in page.",
            )
        cursor.execute(
            "INSERT INTO `USER` (full_name, institutional_email, password_hash, role) VALUES (%s, %s, %s, 'STUDENT')",
            (full_name, email, generate_password_hash(password)),
        )
        connection.commit()
        flash("Account created successfully. Please sign in.", "success")
        return redirect(url_for("login"))
    except Exception:
        if connection:
            connection.rollback()
        app.logger.exception("Student registration failed")
        return render_template("register.html", error="Registration failed. Check database setup and try again."), 500
    finally:
        close_db(cursor, connection)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    aliases = {"STUDENT": "STUDENT", "WORKER": "WORKER", "ADMINISTRATOR": "ADMIN", "ADMIN": "ADMIN"}
    role = aliases.get(request.form.get("role", "").strip().upper())
    if not email or not password or not role:
        return render_template("login.html", error="Enter your email, password and select a valid role.")

    identifier = login_attempt_key(app.config["SECRET_KEY"], request.remote_addr or "unknown", email)
    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        if login_is_locked(cursor, identifier):
            return render_template("login.html", error="Too many sign-in attempts. Try again in 15 minutes."), 429
        cursor.execute(
            "SELECT user_id, full_name, password_hash, role FROM `USER` WHERE institutional_email = %s",
            (email,),
        )
        user = cursor.fetchone()
        if not user or user["role"] != role or not check_password_hash(user["password_hash"], password):
            record_login_failure(cursor, identifier)
            connection.commit()
            return render_template("login.html", error="Invalid email, password or selected role.")
        cursor.execute("DELETE FROM AUTH_LOGIN_ATTEMPT WHERE identifier = %s", (identifier,))
        connection.commit()
        session.clear()
        session.permanent = True
        session.update(
            user_id=user["user_id"],
            full_name=user["full_name"],
            email=email,
            role=user["role"],
        )
        flash("Login successful. Welcome to Smart Campus!", "success")
        return redirect(url_for("dashboard"))
    except Exception:
        app.logger.exception("Login failed")
        return render_template("login.html", error="Login is temporarily unavailable. Check database setup."), 500
    finally:
        close_db(cursor, connection)


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "GET":
        return render_template("forgot_password.html")

    email = request.form.get("email", "").strip().lower()
    roles = {"STUDENT": "STUDENT", "WORKER": "WORKER", "ADMIN": "ADMIN", "ADMINISTRATOR": "ADMIN"}
    role = roles.get(request.form.get("role", "").strip().upper())
    confirmation = "If an account matches those details, a password reset link will be sent. Check your inbox and spam folder."
    if not role or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 150:
        flash(confirmation, "success")
        return redirect(url_for("forgot_password"))

    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "DELETE FROM PASSWORD_RESET_TOKEN WHERE expires_at <= CURRENT_TIMESTAMP OR used_at IS NOT NULL"
        )
        cursor.execute(
            "SELECT user_id, full_name, institutional_email FROM `USER` "
            "WHERE institutional_email = %s AND role = %s FOR UPDATE",
            (email, role),
        )
        user = cursor.fetchone()
        if user:
            cursor.execute(
                "SELECT reset_id FROM PASSWORD_RESET_TOKEN "
                "WHERE user_id = %s AND created_at > DATE_SUB(CURRENT_TIMESTAMP, INTERVAL 1 MINUTE) "
                "LIMIT 1",
                (user["user_id"],),
            )
            if not cursor.fetchone():
                token, token_hash = create_password_reset_token()
                cursor.execute("DELETE FROM PASSWORD_RESET_TOKEN WHERE user_id = %s", (user["user_id"],))
                cursor.execute(
                    "INSERT INTO PASSWORD_RESET_TOKEN (user_id, token_hash, expires_at) "
                    "VALUES (%s, %s, %s)",
                    (user["user_id"], token_hash, datetime.now() + PASSWORD_RESET_TOKEN_TTL),
                )
                connection.commit()
                reset_url = build_password_reset_url(token)
                try:
                    send_password_reset_email(user["institutional_email"], user["full_name"], reset_url)
                except Exception:
                    app.logger.exception("Password reset email could not be sent")
                    cursor.execute("DELETE FROM PASSWORD_RESET_TOKEN WHERE token_hash = %s", (token_hash,))
                    connection.commit()
        flash(confirmation, "success")
        return redirect(url_for("forgot_password"))
    except Exception:
        if connection:
            connection.rollback()
        app.logger.exception("Password reset request failed")
        flash("Password reset is temporarily unavailable. Please try again later.", "error")
        return redirect(url_for("forgot_password"))
    finally:
        close_db(cursor, connection)



def find_valid_password_reset(cursor, token, lock=False):
    """Return an active reset row for a token without exposing its stored digest."""
    if not token or len(token) > 128:
        return None
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    query = (
        "SELECT reset.reset_id, reset.user_id, account.role "
        "FROM PASSWORD_RESET_TOKEN AS reset "
        "JOIN `USER` AS account ON account.user_id = reset.user_id "
        "WHERE reset.token_hash = %s AND reset.used_at IS NULL "
        "AND reset.expires_at > CURRENT_TIMESTAMP"
    )
    if lock:
        query += " FOR UPDATE"
    cursor.execute(query, (token_hash,))
    return cursor.fetchone()


@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        reset = find_valid_password_reset(cursor, token, lock=request.method == "POST")
        if not reset:
            return render_template(
                "reset_password.html",
                token_valid=False,
                error="This reset link is invalid or expired. Request a new one.",
            ), 410
        admin_password_policy = reset["role"] == "ADMIN"
        if request.method == "GET":
            return render_template(
                "reset_password.html",
                token=token,
                token_valid=True,
                admin_password_policy=admin_password_policy,
            )

        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        if not 8 <= len(password) <= 128:
            return render_template(
                "reset_password.html",
                token=token,
                token_valid=True,
                admin_password_policy=admin_password_policy,
                error="Password must be between 8 and 128 characters.",
            ), 400
        if admin_password_policy and not PASSWORD_POLICY.fullmatch(password):
            return render_template(
                "reset_password.html",
                token=token,
                token_valid=True,
                admin_password_policy=admin_password_policy,
                error=(
                    "Admin passwords must include uppercase and lowercase letters, "
                    "a number and a special character. Spaces are not allowed."
                ),
            ), 400
        if password != confirm_password:
            return render_template(
                "reset_password.html",
                token=token,
                token_valid=True,
                admin_password_policy=admin_password_policy,
                error="The passwords do not match.",
            ), 400

        cursor.execute(
            "UPDATE `USER` SET password_hash = %s WHERE user_id = %s",
            (generate_password_hash(password), reset["user_id"]),
        )
        cursor.execute(
            "UPDATE PASSWORD_RESET_TOKEN SET used_at = CURRENT_TIMESTAMP "
            "WHERE user_id = %s AND used_at IS NULL",
            (reset["user_id"],),
        )
        connection.commit()
        flash("Your password was reset. Sign in with your new password.", "success")
        return redirect(url_for("login"))
    except Exception:
        if connection:
            connection.rollback()
        app.logger.exception("Password reset failed")
        return render_template(
            "reset_password.html",
            token_valid=False,
            error="Password reset is temporarily unavailable. Please try again later.",
        ), 500
    finally:
        close_db(cursor, connection)


def fetch_reports(role, user_id, search="", status=""):
    """Return reports visible to the signed-in role, with optional safe filters."""
    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        conditions = []
        params = []
        if role == "STUDENT":
            conditions.append("r.user_id = %s")
            params.append(user_id)
        elif role == "WORKER":
            conditions.append("assignment.worker_id = %s")
            params.append(user_id)
        if search:
            conditions.append("(r.title LIKE %s OR r.location LIKE %s OR c.category_name LIKE %s)")
            term = f"%{search}%"
            params.extend((term, term, term))
        if role == "WORKER":
            allowed_statuses = {"ASSIGNED", "IN_PROGRESS", "COMPLETED"}
            if status in allowed_statuses:
                conditions.append("assignment.assignment_status = %s")
                params.append(status)
        else:
            allowed_statuses = {"SUBMITTED", "UNDER_REVIEW", "ASSIGNED", "IN_PROGRESS", "RESOLVED", "REJECTED"}
            if role == "ADMIN" and status == "OPEN":
                conditions.append("r.status IN ('SUBMITTED', 'UNDER_REVIEW', 'ASSIGNED', 'IN_PROGRESS')")
            elif status in allowed_statuses:
                conditions.append("r.status = %s")
                params.append(status)
        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        cursor.execute(
            """SELECT r.report_id, r.title, r.description, r.severity, r.status, r.location,
                      r.created_at, r.updated_at, c.category_name, reporter.full_name AS reporter_name,
                      worker.full_name AS worker_name,
                      (SELECT GROUP_CONCAT(skill.service_skill ORDER BY skill.service_skill SEPARATOR ', ')
                       FROM WORKER_SERVICE_SKILL skill WHERE skill.worker_id = assignment.worker_id) AS worker_service_skills,
                      assignment.assignment_id, assignment.due_at, assignment.assignment_status,
                      assignment.completion_image_path,
                      EXISTS(SELECT 1 FROM ESCALATION_RECORD er WHERE er.report_id = r.report_id AND er.status = 'OPEN') AS is_escalated,
                      (SELECT ri.image_path FROM REPORT_IMAGE ri WHERE ri.report_id = r.report_id
                       ORDER BY ri.image_id LIMIT 1) AS image_path
               FROM PROBLEM_REPORT r
               JOIN CATEGORY c ON c.category_id = r.category_id
               JOIN `USER` reporter ON reporter.user_id = r.user_id
               LEFT JOIN WORKER_ASSIGNMENT assignment ON assignment.assignment_id = (
                   SELECT MAX(a2.assignment_id) FROM WORKER_ASSIGNMENT a2 WHERE a2.report_id = r.report_id
               )
               LEFT JOIN `USER` worker ON worker.user_id = assignment.worker_id"""
            + where_clause
            + " ORDER BY r.created_at DESC",
            tuple(params),
        )
        reports = cursor.fetchall()
        return reports
    finally:
        close_db(cursor, connection)


def report_stats(reports):
    closed = sum(report["status"] in {"RESOLVED", "REJECTED"} for report in reports)
    resolved = [report for report in reports if report["status"] == "RESOLVED"]
    response_days = []
    for report in resolved:
        created = report.get("created_at")
        updated = report.get("updated_at")
        if created and updated:
            response_days.append(max(0, (updated - created).days))
    avg_response = round(sum(response_days) / len(response_days), 1) if response_days else "—"
    overdue = 0
    for report in reports:
        due_at = report.get("due_at")
        due_date = due_at.date() if hasattr(due_at, "date") else due_at
        if due_date and due_date < date.today() and report["status"] not in {"RESOLVED", "REJECTED"}:
            overdue += 1
    if session.get("role") == "ADMIN":
        return [
            ("New reports", sum(report["status"] in {"SUBMITTED", "UNDER_REVIEW"} for report in reports), "Need your review", "violet"),
            ("In progress", sum(report["status"] in {"ASSIGNED", "IN_PROGRESS"} for report in reports), "Being worked on", "blue"),
            ("Overdue", overdue, "Past the due date", "gold"),
            ("Escalated", sum(bool(report.get("is_escalated")) for report in reports), "Open escalations", "red"),
        ]
    return [
        ("Open reports", len(reports) - closed, "Waiting for an update", "violet"),
        ("In progress", sum(report["status"] in {"ASSIGNED", "IN_PROGRESS"} for report in reports), "With campus teams", "blue"),
        ("Resolved", len(resolved), "Issues taken care of", "green"),
        ("Avg. response", f"{avg_response} days" if avg_response != "—" else avg_response, "For resolved reports", "gold"),
    ]


def fetch_workers(with_email=False):
    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        fields = (
            "staff.user_id, staff.full_name, staff.institutional_email"
            if with_email
            else "staff.user_id, staff.full_name"
        )
        cursor.execute(
            f"SELECT {fields}, "
            "(SELECT GROUP_CONCAT(skill.service_skill ORDER BY skill.service_skill SEPARATOR ', ') "
            "FROM WORKER_SERVICE_SKILL skill WHERE skill.worker_id = staff.user_id) AS service_skills "
            "FROM `USER` AS staff WHERE staff.role = 'WORKER' ORDER BY staff.full_name"
        )
        workers = cursor.fetchall()
        for worker in workers:
            worker["service_skills"] = worker["service_skills"].split(", ") if worker["service_skills"] else []
        return workers
    finally:
        close_db(cursor, connection)


@app.route("/dashboard")
@roles_required("STUDENT", "ADMIN", "WORKER")
def dashboard():
    role = session["role"]
    try:
        reports = fetch_reports(role, session["user_id"])
        workers = fetch_workers(with_email=True) if role == "ADMIN" else []
        title = {"STUDENT": "Overview", "ADMIN": "Overview", "WORKER": "My tasks"}[role]
        return render_template(
            "dashboard.html", full_name=session["full_name"], role=role, reports=reports,
            workers=workers, stats=report_stats(reports), page="overview", page_title=title,
        )
    except Exception:
        app.logger.exception("Could not load dashboard")
        flash("Could not load reports. Check the database setup and try again.", "error")
        return render_template(
            "dashboard.html", full_name=session["full_name"], role=role,
            reports=[], workers=[], stats=report_stats([]), page="overview", page_title="Overview",
        ), 500


@app.route("/reports")
@roles_required("STUDENT", "ADMIN", "WORKER")
def report_center():
    role = session["role"]
    search = request.args.get("q", "").strip()[:100]
    status = request.args.get("status", "").strip().upper()
    try:
        reports = fetch_reports(role, session["user_id"], search, status)
        default_title = {"STUDENT": "My reports", "ADMIN": "All reports", "WORKER": "My tasks"}[role]
        return render_template(
            "report_center.html", full_name=session["full_name"], role=role, reports=reports,
            workers=[], stats=report_stats(reports), page="progress" if role == "ADMIN" and status == "OPEN" else "reports",
            page_title="Progress monitor" if role == "ADMIN" and status == "OPEN" else default_title,
            search=search, selected_status=status,
        )
    except Exception:
        app.logger.exception("Could not load report centre")
        flash("Could not load reports. Check the database setup and try again.", "error")
        return redirect(url_for("dashboard"))


@app.route("/reports/<int:report_id>")
@roles_required("STUDENT", "ADMIN", "WORKER")
def report_detail(report_id):
    try:
        reports = fetch_reports(session["role"], session["user_id"])
        report = next((item for item in reports if item["report_id"] == report_id), None)
        if not report:
            return render_template("not_found.html", role=session["role"], page="reports", page_title="Report not found"), 404
        workers = fetch_workers() if session["role"] == "ADMIN" else []
        history = fetch_status_history(report_id)
        return render_template(
            "report_detail.html", report=report, workers=workers, role=session["role"],
            history=history, page="reports", page_title=f"Report #{report_id}",
            min_due_date=date.today().isoformat(),
        )
    except Exception:
        app.logger.exception("Could not load report details")
        flash("Could not load that report.", "error")
        return redirect(url_for("report_center"))


@app.route("/profile")
@roles_required("STUDENT", "ADMIN", "WORKER")
def profile():
    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """SELECT account.full_name, account.institutional_email, account.role, account.created_at,
                      (SELECT GROUP_CONCAT(skill.service_skill ORDER BY skill.service_skill SEPARATOR ', ')
                       FROM WORKER_SERVICE_SKILL skill WHERE skill.worker_id = account.user_id) AS service_skills
               FROM `USER` AS account WHERE account.user_id = %s""",
            (session["user_id"],),
        )
        account = cursor.fetchone()
        if account:
            account["service_skills"] = account["service_skills"].split(", ") if account["service_skills"] else []
        return render_template("profile.html", account=account, role=session["role"], page="profile", page_title="My profile")
    except Exception:
        app.logger.exception("Could not load profile")
        flash("Could not load your account details.", "error")
        return redirect(url_for("dashboard"))
    finally:
        close_db(cursor, connection)


def notification_watermark():
    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT COALESCE((SELECT MAX(history_id) FROM REPORT_STATUS_HISTORY), 0) AS history_id, "
            "COALESCE((SELECT MAX(assignment_id) FROM WORKER_ASSIGNMENT), 0) AS assignment_id"
        )
        return cursor.fetchone()
    finally:
        close_db(cursor, connection)


def mark_notifications_seen(user_id, watermark):
    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute(
            "INSERT INTO NOTIFICATION_READ_STATE (user_id, last_history_id, last_assignment_id) "
            "VALUES (%s, %s, %s) ON DUPLICATE KEY UPDATE "
            "last_history_id = GREATEST(last_history_id, VALUES(last_history_id)), "
            "last_assignment_id = GREATEST(last_assignment_id, VALUES(last_assignment_id))",
            (user_id, watermark["history_id"], watermark["assignment_id"]),
        )
        connection.commit()
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        close_db(cursor, connection)


def has_unread_notifications(role, user_id):
    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT last_history_id, last_assignment_id FROM NOTIFICATION_READ_STATE WHERE user_id = %s",
            (user_id,),
        )
        seen = cursor.fetchone()
        scope, scope_params = "1 = 1", ()
        if role == "STUDENT":
            scope, scope_params = "r.user_id = %s", (user_id,)
        elif role == "WORKER":
            scope, scope_params = "a.worker_id = %s", (user_id,)
        cursor.execute(
            """SELECT EXISTS(
                   SELECT 1 FROM PROBLEM_REPORT r
                   LEFT JOIN WORKER_ASSIGNMENT a ON a.assignment_id = (
                       SELECT MAX(a2.assignment_id) FROM WORKER_ASSIGNMENT a2 WHERE a2.report_id = r.report_id
                   )
                   WHERE """ + scope + """
                   AND (%s OR EXISTS(
                       SELECT 1 FROM REPORT_STATUS_HISTORY h
                       WHERE h.report_id = r.report_id AND h.history_id > %s
                   ) OR COALESCE(a.assignment_id, 0) > %s)
               ) AS unread""",
            (*scope_params, seen is None, (seen or {}).get("last_history_id", 0),
             (seen or {}).get("last_assignment_id", 0)),
        )
        return bool(cursor.fetchone()["unread"])
    finally:
        close_db(cursor, connection)


@app.route("/notifications/unread")
@roles_required("STUDENT", "ADMIN", "WORKER")
def notification_unread():
    try:
        response = jsonify(unread=has_unread_notifications(session["role"], session["user_id"]))
        response.headers["Cache-Control"] = "no-store"
        return response
    except Exception:
        app.logger.exception("Could not check unread notifications")
        return jsonify(unread=False), 503


@app.route("/notifications")
@roles_required("STUDENT", "ADMIN", "WORKER")
def notifications():
    try:
        watermark = notification_watermark()
        reports = fetch_reports(session["role"], session["user_id"])
        items = []
        for report in reports:
            if report["status"] == "SUBMITTED":
                label = "Your report was received" if session["role"] == "STUDENT" else "A new report needs review"
            elif report["status"] == "RESOLVED":
                label = "A report has been resolved"
            else:
                label = "A report status was updated"
            items.append({"label": label, "report": report, "time": report.get("updated_at") or report.get("created_at")})
        try:
            mark_notifications_seen(session["user_id"], watermark)
        except Exception:
            app.logger.exception("Could not mark notifications as seen")
            flash("Could not mark notifications as read.", "error")
        return render_template("notifications.html", items=items, role=session["role"], page="notifications", page_title="Notifications")
    except Exception:
        app.logger.exception("Could not load notifications")
        flash("Could not load notifications.", "error")
        return redirect(url_for("dashboard"))


@app.route("/workers/setup", methods=["GET", "POST"])
def worker_setup():
    if request.method == "GET":
        return render_template("worker_setup.html")

    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not full_name:
        return render_template("worker_setup.html", error="Full name is required.")
    if len(email) > 150 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return render_template("worker_setup.html", error="Enter a valid email address.")
    if not 8 <= len(password) <= 128:
        return render_template("worker_setup.html", error="Password must be between 8 and 128 characters.")
    if password != confirm_password:
        return render_template("worker_setup.html", error="Passwords do not match.")

    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT registration_id FROM WORKER_REGISTRATION WHERE institutional_email = %s FOR UPDATE",
            (email,),
        )
        registration = cursor.fetchone()
        if not registration:
            return render_template(
                "worker_setup.html",
                error="This email has not been added by an administrator.",
            ), 403

        cursor.execute("SELECT user_id FROM `USER` WHERE institutional_email = %s", (email,))
        if cursor.fetchone():
            return render_template(
                "worker_setup.html",
                error="An account already exists for this email. Contact your administrator.",
            ), 409

        cursor.execute(
            "INSERT INTO `USER` (full_name, institutional_email, password_hash, role) "
            "VALUES (%s, %s, %s, 'WORKER')",
            (full_name, email, generate_password_hash(password)),
        )
        worker_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO WORKER_SERVICE_SKILL (worker_id, service_skill) "
            "SELECT %s, service_skill FROM WORKER_REGISTRATION_SERVICE_SKILL "
            "WHERE registration_id = %s",
            (worker_id, registration["registration_id"]),
        )
        cursor.execute(
            "DELETE FROM WORKER_REGISTRATION WHERE registration_id = %s",
            (registration["registration_id"],),
        )
        connection.commit()
        flash("Worker account created. You can now sign in.", "success")
        return redirect(url_for("login"))
    except Exception:
        if connection:
            connection.rollback()
        app.logger.exception("Worker account setup failed")
        return render_template(
            "worker_setup.html",
            error="Could not create the worker account. Please try again.",
        ), 500
    finally:
        close_db(cursor, connection)


@app.route("/workers", methods=["GET", "POST"])
@roles_required("ADMIN")
def workers_page():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        service_skills = list(dict.fromkeys(request.form.getlist("service_skills")))
        if len(email) > 150 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            flash("Enter a valid worker email address.", "error")
            return redirect(url_for("workers_page"))
        if not service_skills or any(skill not in WORKER_SERVICE_SKILLS for skill in service_skills):
            flash("Select at least one valid service skill for this worker.", "error")
            return redirect(url_for("workers_page"))

        connection = cursor = None
        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)
            cursor.execute("SELECT user_id FROM `USER` WHERE institutional_email = %s", (email,))
            if cursor.fetchone():
                flash("This email already belongs to an account.", "error")
                return redirect(url_for("workers_page"))

            cursor.execute(
                "SELECT registration_id FROM WORKER_REGISTRATION WHERE institutional_email = %s",
                (email,),
            )
            if cursor.fetchone():
                flash("This email is already waiting for worker setup.", "error")
                return redirect(url_for("workers_page"))

            cursor.execute(
                "INSERT INTO WORKER_REGISTRATION (institutional_email, added_by) VALUES (%s, %s)",
                (email, session["user_id"]),
            )
            registration_id = cursor.lastrowid
            cursor.executemany(
                "INSERT INTO WORKER_REGISTRATION_SERVICE_SKILL (registration_id, service_skill) "
                "VALUES (%s, %s)",
                [(registration_id, skill) for skill in service_skills],
            )
            connection.commit()
            flash("Worker email and service skills added. Ask them to choose Worker → Set Up Account and use this email.", "success")
        except Exception:
            if connection:
                connection.rollback()
            app.logger.exception("Could not add worker email")
            flash("Could not add this worker email. Please try again.", "error")
        finally:
            close_db(cursor, connection)
        return redirect(url_for("workers_page"))

    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT staff.user_id, staff.full_name, staff.institutional_email, staff.created_at, "
            "(SELECT GROUP_CONCAT(skill.service_skill ORDER BY skill.service_skill SEPARATOR ', ') "
            "FROM WORKER_SERVICE_SKILL skill WHERE skill.worker_id = staff.user_id) AS service_skills "
            "FROM `USER` AS staff WHERE staff.role = 'WORKER' ORDER BY staff.full_name"
        )
        workers = cursor.fetchall()
        for worker in workers:
            worker["service_skills"] = worker["service_skills"].split(", ") if worker["service_skills"] else []
        cursor.execute(
            "SELECT registration.institutional_email, registration.created_at, "
            "(SELECT GROUP_CONCAT(skill.service_skill ORDER BY skill.service_skill SEPARATOR ', ') "
            "FROM WORKER_REGISTRATION_SERVICE_SKILL skill "
            "WHERE skill.registration_id = registration.registration_id) AS service_skills "
            "FROM WORKER_REGISTRATION AS registration ORDER BY registration.created_at DESC"
        )
        pending_workers = cursor.fetchall()
        for pending in pending_workers:
            pending["service_skills"] = pending["service_skills"].split(", ") if pending["service_skills"] else []
        return render_template(
            "workers.html",
            workers=workers,
            pending_workers=pending_workers,
            worker_service_skills=WORKER_SERVICE_SKILLS,
            role=session["role"],
            page="workers",
            page_title="Campus workers",
        )
    except Exception:
        app.logger.exception("Could not load worker roster")
        flash("Could not load the worker roster. Check the database setup.", "error")
        return redirect(url_for("dashboard"))
    finally:
        close_db(cursor, connection)


@app.route("/reports/new", methods=["GET", "POST"])
@roles_required("STUDENT")
def new_report():
    try:
        categories = get_categories()
    except Exception:
        app.logger.exception("Could not load report categories")
        flash("Could not load report categories. Check the database setup.", "error")
        return redirect(url_for("dashboard"))

    def show_form(error=None, status=200):
        return render_template(
            "report_form.html", categories=categories, error=error,
            role=session["role"], page="new-report", page_title="Report an issue",
        ), status

    if request.method == "GET":
        return show_form()

    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    building = request.form.get("building", "").strip()
    specific_location = request.form.get("location", "").strip()
    location = " — ".join(part for part in (building, specific_location) if part)
    severity = "CRITICAL" if request.form.get("urgent_safety") == "yes" else request.form.get("severity", "MEDIUM").upper()
    try:
        category_id = int(request.form.get("category_id", ""))
    except ValueError:
        category_id = 0
    image = request.files.get("image")

    if len(title) < 5 or len(title) > 150:
        return show_form("Title must be 5–150 characters.")
    if len(description) < 20:
        return show_form("Describe the problem in at least 20 characters.")
    if len(location) > 200:
        return show_form("Location must be 200 characters or fewer.")
    if not building or len(building) > 100 or len(specific_location) > 100:
        return show_form("Choose a building and keep the specific location under 100 characters.")
    if severity not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
        return show_form("Choose a valid severity.")
    if not any(category["category_id"] == category_id for category in categories):
        return show_form("Choose a valid category.")
    try:
        stored_name = save_uploaded_image(image)
    except ValueError as error:
        return show_form(str(error))

    connection = cursor = None
    saved_path = UPLOAD_DIR / stored_name
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute(
            "INSERT INTO PROBLEM_REPORT (user_id, category_id, title, description, severity, location, status) "
            "VALUES (%s, %s, %s, %s, %s, %s, 'SUBMITTED')",
            (session["user_id"], category_id, title, description, severity, location or None),
        )
        report_id = cursor.lastrowid
        record_status_change(cursor, report_id, session["user_id"], None, "SUBMITTED", "Report submitted")
        cursor.execute(
            "INSERT INTO REPORT_IMAGE (report_id, image_path) VALUES (%s, %s)",
            (report_id, stored_name),
        )
        connection.commit()
        flash("Your problem report was submitted.", "success")
        return redirect(url_for("dashboard"))
    except Exception:
        if connection:
            connection.rollback()
        if saved_path and saved_path.exists():
            saved_path.unlink()
        app.logger.exception("Problem report submission failed")
        return show_form("Report could not be submitted. Check the database setup.", 500)
    finally:
        close_db(cursor, connection)


@app.route("/reports/<int:report_id>/review", methods=["POST"])
@roles_required("ADMIN")
def review_report(report_id):
    action = request.form.get("action", "")
    status = {"review": "UNDER_REVIEW", "reject": "REJECTED"}.get(action)
    if not status:
        flash("Choose a valid report action.", "error")
        return redirect(url_for("dashboard"))

    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT status FROM PROBLEM_REPORT WHERE report_id = %s", (report_id,))
        report = cursor.fetchone()
        if not report or not can_transition_status(report["status"], status, "ADMIN"):
            flash("This report can no longer be reviewed.", "error")
            return redirect(url_for("report_detail", report_id=report_id))

        cursor.execute(
            "UPDATE PROBLEM_REPORT SET status = %s WHERE report_id = %s AND status IN ('SUBMITTED', 'UNDER_REVIEW')",
            (status, report_id),
        )
        record_status_change(cursor, report_id, session["user_id"], report["status"], status, "Admin review")
        connection.commit()
        flash("Report marked as " + status.replace("_", " ").lower() + ".", "success")
    except Exception:
        if connection:
            connection.rollback()
        app.logger.exception("Report review action failed")
        flash("Could not update this report.", "error")
    finally:
        close_db(cursor, connection)
    return redirect(url_for("report_detail", report_id=report_id))


@app.route("/reports/<int:report_id>/assign", methods=["POST"])
@roles_required("ADMIN")
def assign_report(report_id):
    try:
        worker_id = int(request.form.get("worker_id", ""))
    except ValueError:
        flash("Choose a worker before assigning the report.", "error")
        return redirect(url_for("dashboard"))

    due_value = request.form.get("due_at", "").strip()
    due_at = None
    if due_value:
        try:
            due_at = datetime.strptime(due_value, "%Y-%m-%d").date()
            if due_at < date.today():
                flash("Due date cannot be in the past.", "error")
                return redirect(url_for("report_detail", report_id=report_id))
        except ValueError:
            flash("Choose a valid due date.", "error")
            return redirect(url_for("report_detail", report_id=report_id))

    connection = cursor = None
    assignment_email = None
    assignment_saved = False
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT user_id, full_name, institutional_email FROM `USER` "
            "WHERE user_id = %s AND role = 'WORKER'",
            (worker_id,),
        )
        worker = cursor.fetchone()
        if not worker:
            flash("That worker account is not available.", "error")
            return redirect(url_for("dashboard"))
        cursor.execute(
            "SELECT report.status, report.title, report.location, category.category_name "
            "FROM PROBLEM_REPORT report JOIN CATEGORY category ON category.category_id = report.category_id "
            "WHERE report.report_id = %s",
            (report_id,),
        )
        report = cursor.fetchone()
        if not report or not can_transition_status(report["status"], "ASSIGNED", "ADMIN"):
            flash("This report cannot be assigned.", "error")
            return redirect(url_for("dashboard"))

        cursor.execute(
            "SELECT assignment_id FROM WORKER_ASSIGNMENT WHERE report_id = %s AND assignment_status <> 'COMPLETED' ORDER BY assignment_id DESC LIMIT 1",
            (report_id,),
        )
        assignment = cursor.fetchone()
        due_value = due_at.isoformat() if due_at else None
        if assignment:
            cursor.execute(
                "UPDATE WORKER_ASSIGNMENT SET worker_id = %s, assigned_by = %s, due_at = %s, assignment_status = 'ASSIGNED' WHERE assignment_id = %s",
                (worker_id, session["user_id"], due_value, assignment["assignment_id"]),
            )
        else:
            cursor.execute(
                "INSERT INTO WORKER_ASSIGNMENT (report_id, worker_id, assigned_by, due_at) VALUES (%s, %s, %s, %s)",
                (report_id, worker_id, session["user_id"], due_value),
            )
        cursor.execute("UPDATE PROBLEM_REPORT SET status = 'ASSIGNED' WHERE report_id = %s", (report_id,))
        record_status_change(cursor, report_id, session["user_id"], report["status"], "ASSIGNED", "Assigned to a campus worker")
        connection.commit()
        assignment_saved = True
        assignment_email = {
            "worker_id": worker["user_id"],
            "worker_email": worker["institutional_email"],
            "worker_name": worker["full_name"],
            "report_title": report["title"],
            "category_name": report["category_name"],
            "location": report["location"],
            "due_date": due_at,
        }
    except Exception:
        if connection:
            connection.rollback()
        app.logger.exception("Worker assignment failed")
        flash("Could not assign this report.", "error")
    finally:
        close_db(cursor, connection)

    if assignment_saved and assignment_email:
        try:
            send_worker_assignment_email(
                assignment_email["worker_email"],
                assignment_email["worker_name"],
                report_id,
                assignment_email["report_title"],
                assignment_email["category_name"],
                assignment_email["location"],
                assignment_email["due_date"],
            )
        except Exception:
            app.logger.exception("Worker assignment email could not be sent")
            flash("Report assigned, but the worker email could not be sent. Check the SMTP settings.", "error")
        else:
            try:
                record_email_notification(report_id, assignment_email["worker_id"])
            except Exception:
                app.logger.exception("Worker email sent, but its notification record could not be saved")
            flash("Report assigned and the worker was notified by email.", "success")

    return redirect(url_for("report_detail", report_id=report_id))


@app.route("/assignments/<int:assignment_id>/status", methods=["POST"])
@roles_required("WORKER")
def update_assignment_status(assignment_id):
    next_status = request.form.get("status", "")
    if next_status not in {"IN_PROGRESS", "COMPLETED"}:
        flash("Choose a valid task status.", "error")
        return redirect(url_for("dashboard"))

    connection = cursor = None
    report_id = None
    saved_photo_path = None
    completion_email = None
    update_saved = False
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT assignment.report_id, assignment.assignment_status, report.status AS report_status, "
            "report.title AS report_title, report.user_id AS student_id, "
            "student.full_name AS student_name, student.institutional_email AS student_email "
            "FROM WORKER_ASSIGNMENT assignment "
            "JOIN PROBLEM_REPORT report ON report.report_id = assignment.report_id "
            "JOIN `USER` student ON student.user_id = report.user_id "
            "WHERE assignment.assignment_id = %s AND assignment.worker_id = %s",
            (assignment_id, session["user_id"]),
        )
        assignment = cursor.fetchone()
        if not assignment:
            flash("Task not found.", "error")
            return redirect(url_for("dashboard"))

        report_id = assignment["report_id"]
        if assignment["assignment_status"] == "COMPLETED":
            flash("This task is already complete.", "error")
            return redirect(url_for("report_detail", report_id=report_id))

        report_status = "RESOLVED" if next_status == "COMPLETED" else "IN_PROGRESS"
        if not can_transition_status(assignment["report_status"], report_status, "WORKER", True):
            flash("Mark the task in progress before completing it.", "error")
            return redirect(url_for("report_detail", report_id=report_id))

        completion_photo = request.files.get("completion_photo")
        completion_image_path = None
        if next_status == "COMPLETED" and not (completion_photo and completion_photo.filename):
            flash("Add a resolution photo before marking the task resolved.", "error")
            return redirect(url_for("report_detail", report_id=report_id))

        if next_status == "COMPLETED":
            try:
                completion_image_path = save_uploaded_image(completion_photo)
            except ValueError as error:
                flash(str(error), "error")
                return redirect(url_for("report_detail", report_id=report_id))
            saved_photo_path = UPLOAD_DIR / completion_image_path

        if completion_image_path:
            cursor.execute(
                "UPDATE WORKER_ASSIGNMENT SET assignment_status = %s, completion_image_path = %s WHERE assignment_id = %s",
                (next_status, completion_image_path, assignment_id),
            )
        else:
            cursor.execute(
                "UPDATE WORKER_ASSIGNMENT SET assignment_status = %s WHERE assignment_id = %s",
                (next_status, assignment_id),
            )
        cursor.execute("UPDATE PROBLEM_REPORT SET status = %s WHERE report_id = %s", (report_status, report_id))
        record_status_change(
            cursor, report_id, session["user_id"], assignment["report_status"], report_status,
            "Worker marked task " + next_status.lower().replace("_", " "),
        )
        connection.commit()
        update_saved = True
        if next_status == "COMPLETED":
            completion_email = {
                "recipient_email": assignment["student_email"],
                "student_name": assignment["student_name"],
                "report_id": report_id,
                "report_title": assignment["report_title"],
                "student_id": assignment["student_id"],
            }
    except Exception:
        if connection:
            connection.rollback()
        if saved_photo_path and saved_photo_path.exists():
            try:
                saved_photo_path.unlink()
            except OSError:
                app.logger.exception("Could not remove an unsaved completion photo")
        app.logger.exception("Worker task update failed")
        flash("Could not update this task.", "error")
    finally:
        close_db(cursor, connection)

    if update_saved and next_status == "COMPLETED" and completion_email:
        try:
            send_resolution_email(
                completion_email["recipient_email"],
                completion_email["student_name"],
                completion_email["report_id"],
                completion_email["report_title"],
                saved_photo_path,
            )
        except Exception:
            app.logger.exception("Student resolution email could not be sent")
            flash("Task resolved, but the student email could not be sent. Check the SMTP settings.", "error")
        else:
            try:
                record_email_notification(report_id, completion_email["student_id"])
            except Exception:
                app.logger.exception("Student email sent, but its notification record could not be saved")
            flash("Task resolved and the student was notified by email.", "success")
    elif update_saved:
        flash("Task status updated.", "success")

    return redirect(url_for("report_detail", report_id=report_id)) if report_id else redirect(url_for("dashboard"))


@app.route("/uploads/<path:filename>")
@roles_required("STUDENT", "ADMIN", "WORKER")
def uploaded_file(filename):
    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        safe_filename = Path(filename).name
        cursor.execute(
            "SELECT report.user_id AS owner_id, assignment.worker_id "
            "FROM PROBLEM_REPORT report "
            "LEFT JOIN WORKER_ASSIGNMENT assignment ON assignment.assignment_id = ("
            "SELECT MAX(current_assignment.assignment_id) FROM WORKER_ASSIGNMENT current_assignment "
            "WHERE current_assignment.report_id = report.report_id) "
            "WHERE EXISTS (SELECT 1 FROM REPORT_IMAGE image "
            "WHERE image.report_id = report.report_id AND image.image_path = %s) "
            "OR assignment.completion_image_path = %s "
            "LIMIT 1",
            (safe_filename, safe_filename),
        )
        report = cursor.fetchone()
        if not report:
            return render_template("not_found.html", role=session["role"], page="reports", page_title="Image not found"), 404
        allowed = can_view_report(session["role"], session["user_id"], report["owner_id"], [report["worker_id"]] if report["worker_id"] else [])
        if not allowed:
            return "You do not have access to that image.", 403
    except Exception:
        app.logger.exception("Could not check image access")
        return "Image is temporarily unavailable.", 500
    finally:
        close_db(cursor, connection)
    return send_from_directory(UPLOAD_DIR, filename)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/categories")
@roles_required("STUDENT", "ADMIN", "WORKER")
def categories_api():
    try:
        return {"categories": get_categories()}
    except Exception:
        app.logger.exception("Could not load categories")
        return {"error": "Unable to load categories. Check database configuration."}, 500


@app.errorhandler(413)
def request_too_large(_error):
    if session.get("role") == "WORKER":
        flash("Completion photo is too large. Images must be 10 MB or smaller.", "error")
        return redirect(url_for("report_center"))
    flash("The upload is too large. Images must be 10 MB or smaller.", "error")
    return redirect(url_for("new_report"))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=os.getenv("FLASK_DEBUG") == "1")

