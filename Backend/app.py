import os
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path
from uuid import uuid4

from flask import Flask, flash, redirect, render_template, request, send_from_directory, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from db import get_db_connection

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "Uploads"
ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
MAX_IMAGE_SIZE = 10 * 1024 * 1024

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "Frontend" / "Templates"),
    static_folder=str(BASE_DIR / "Frontend" / "Static"),
)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "change-this-secret-key")
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)
app.config["MAX_CONTENT_LENGTH"] = MAX_IMAGE_SIZE + 1024 * 1024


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

    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT user_id, full_name, password_hash, role FROM `USER` WHERE institutional_email = %s",
            (email,),
        )
        user = cursor.fetchone()
        if not user or user["role"] != role or not check_password_hash(user["password_hash"], password):
            return render_template("login.html", error="Invalid email, password or selected role.")
        session.clear()
        session.permanent = True
        session.update(
            user_id=user["user_id"],
            full_name=user["full_name"],
            email=email,
            role=user["role"],
        )
        return redirect(url_for("dashboard"))
    except Exception:
        app.logger.exception("Login failed")
        return render_template("login.html", error="Login is temporarily unavailable. Check database setup."), 500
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
        allowed_statuses = {"SUBMITTED", "UNDER_REVIEW", "ASSIGNED", "IN_PROGRESS", "RESOLVED", "REJECTED"}
        if status in allowed_statuses:
            conditions.append("r.status = %s")
            params.append(status)
        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        cursor.execute(
            """SELECT r.report_id, r.title, r.description, r.severity, r.status, r.location,
                      r.created_at, r.updated_at, c.category_name, reporter.full_name AS reporter_name,
                      worker.full_name AS worker_name, assignment.assignment_id,
                      assignment.due_at, assignment.assignment_status,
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
        fields = "user_id, full_name, institutional_email" if with_email else "user_id, full_name"
        cursor.execute(f"SELECT {fields} FROM `USER` WHERE role = 'WORKER' ORDER BY full_name")
        return cursor.fetchall()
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
    status = request.args.get("status", "").upper()
    try:
        reports = fetch_reports(role, session["user_id"], search, status)
        default_title = {"STUDENT": "My reports", "ADMIN": "All reports", "WORKER": "My tasks"}[role]
        return render_template(
            "report_center.html", full_name=session["full_name"], role=role, reports=reports,
            workers=[], stats=report_stats(reports), page="progress" if status == "IN_PROGRESS" else "reports",
            page_title="Progress monitor" if status == "IN_PROGRESS" else default_title,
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
        return render_template(
            "report_detail.html", report=report, workers=workers, role=session["role"],
            page="reports", page_title=f"Report #{report_id}",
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
        cursor.execute("SELECT full_name, institutional_email, role, created_at FROM `USER` WHERE user_id = %s", (session["user_id"],))
        account = cursor.fetchone()
        return render_template("profile.html", account=account, role=session["role"], page="profile", page_title="My profile")
    except Exception:
        app.logger.exception("Could not load profile")
        flash("Could not load your account details.", "error")
        return redirect(url_for("dashboard"))
    finally:
        close_db(cursor, connection)


@app.route("/notifications")
@roles_required("STUDENT", "ADMIN", "WORKER")
def notifications():
    try:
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
        return render_template("notifications.html", items=items, role=session["role"], page="notifications", page_title="Notifications")
    except Exception:
        app.logger.exception("Could not load notifications")
        flash("Could not load notifications.", "error")
        return redirect(url_for("dashboard"))


@app.route("/workers")
@roles_required("ADMIN")
def workers_page():
    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT user_id, full_name, institutional_email, created_at FROM `USER` WHERE role = 'WORKER' ORDER BY full_name")
        workers = cursor.fetchall()
        return render_template("workers.html", workers=workers, role=session["role"], page="workers", page_title="Campus workers")
    except Exception:
        app.logger.exception("Could not load worker roster")
        flash("Could not load the worker roster.", "error")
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
    extension = Path(image.filename).suffix.lower().lstrip(".") if image and image.filename else ""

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
    if not image or not image.filename:
        return show_form("Add a case photo so the campus team can identify the issue.")
    if extension not in ALLOWED_IMAGE_EXTENSIONS:
        return show_form("Image must be PNG, JPG or WEBP.")
    image.stream.seek(0, os.SEEK_END)
    image_size = image.stream.tell()
    image.stream.seek(0)
    if image_size > MAX_IMAGE_SIZE:
        return show_form("Image must be 10 MB or smaller.")

    connection = cursor = None
    saved_path = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute(
            "INSERT INTO PROBLEM_REPORT (user_id, category_id, title, description, severity, location) VALUES (%s, %s, %s, %s, %s, %s)",
            (session["user_id"], category_id, title, description, severity, location or None),
        )
        report_id = cursor.lastrowid
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        safe_name = secure_filename(image.filename)
        stored_name = f"{uuid4().hex}_{safe_name}"
        saved_path = UPLOAD_DIR / stored_name
        image.save(saved_path)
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
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE PROBLEM_REPORT SET status = %s WHERE report_id = %s AND status IN ('SUBMITTED', 'UNDER_REVIEW')",
            (status, report_id),
        )
        if cursor.rowcount == 0:
            flash("This report can no longer be reviewed.", "error")
        else:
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
                return redirect(url_for("dashboard"))
        except ValueError:
            flash("Choose a valid due date.", "error")
            return redirect(url_for("dashboard"))

    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT user_id FROM `USER` WHERE user_id = %s AND role = 'WORKER'", (worker_id,))
        if not cursor.fetchone():
            flash("That worker account is not available.", "error")
            return redirect(url_for("dashboard"))
        cursor.execute("SELECT status FROM PROBLEM_REPORT WHERE report_id = %s", (report_id,))
        report = cursor.fetchone()
        if not report or report["status"] in {"RESOLVED", "REJECTED"}:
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
        connection.commit()
        flash("Report assigned to the worker.", "success")
    except Exception:
        if connection:
            connection.rollback()
        app.logger.exception("Worker assignment failed")
        flash("Could not assign this report.", "error")
    finally:
        close_db(cursor, connection)
    return redirect(url_for("report_detail", report_id=report_id))


@app.route("/assignments/<int:assignment_id>/status", methods=["POST"])
@roles_required("WORKER")
def update_assignment_status(assignment_id):
    next_status = request.form.get("status", "")
    if next_status not in {"IN_PROGRESS", "COMPLETED"}:
        flash("Choose a valid task status.", "error")
        return redirect(url_for("dashboard"))

    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT report_id, assignment_status FROM WORKER_ASSIGNMENT WHERE assignment_id = %s AND worker_id = %s",
            (assignment_id, session["user_id"]),
        )
        assignment = cursor.fetchone()
        if not assignment:
            flash("Task not found.", "error")
            return redirect(url_for("dashboard"))
        if assignment["assignment_status"] == "COMPLETED":
            flash("This task is already complete.", "error")
            return redirect(url_for("dashboard"))
        if next_status == "COMPLETED" and assignment["assignment_status"] != "IN_PROGRESS":
            flash("Mark the task in progress before completing it.", "error")
            return redirect(url_for("dashboard"))

        report_status = "RESOLVED" if next_status == "COMPLETED" else "IN_PROGRESS"
        cursor.execute("UPDATE WORKER_ASSIGNMENT SET assignment_status = %s WHERE assignment_id = %s", (next_status, assignment_id))
        cursor.execute("UPDATE PROBLEM_REPORT SET status = %s WHERE report_id = %s", (report_status, assignment["report_id"]))
        connection.commit()
        flash("Task status updated.", "success")
    except Exception:
        if connection:
            connection.rollback()
        app.logger.exception("Worker task update failed")
        flash("Could not update this task.", "error")
    finally:
        close_db(cursor, connection)
    return redirect(url_for("dashboard"))


@app.route("/uploads/<path:filename>")
@roles_required("STUDENT", "ADMIN", "WORKER")
def uploaded_file(filename):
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
    flash("The upload is too large. Images must be 10 MB or smaller.", "error")
    return redirect(url_for("new_report"))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=os.getenv("FLASK_DEBUG") == "1")
