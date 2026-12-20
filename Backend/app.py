import os
from datetime import timedelta
from pathlib import Path

from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db_connection

BASE_DIR = Path(__file__).resolve().parent.parent
app = Flask(__name__, template_folder=str(BASE_DIR / "Frontend" / "Templates"),
            static_folder=str(BASE_DIR / "Frontend" / "Static"))
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "change-this-secret-key")
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)


def close_db(cursor=None, connection=None):
    if cursor:
        cursor.close()
    if connection and connection.is_connected():
        connection.close()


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
        session.update(user_id=user["user_id"], full_name=user["full_name"], role=user["role"])
        return redirect(url_for("dashboard"))
    except Exception:
        app.logger.exception("Login failed")
        return render_template("login.html", error="Login is temporarily unavailable. Check database setup."), 500
    finally:
        close_db(cursor, connection)


@app.route("/dashboard")
def dashboard():
    if not session.get("user_id"):
        return redirect(url_for("login"))
    return render_template("dashboard.html", full_name=session["full_name"], role=session["role"])


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/categories")
def get_categories():
    connection = cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT category_id, category_name FROM CATEGORY ORDER BY category_name")
        return {"categories": cursor.fetchall()}
    except Exception:
        app.logger.exception("Could not load categories")
        return {"error": "Unable to load categories. Check database configuration."}, 500
    finally:
        close_db(cursor, connection)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=os.getenv("FLASK_DEBUG") == "1")
