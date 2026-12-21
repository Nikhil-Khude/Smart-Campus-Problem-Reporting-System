from flask import Flask, jsonify, render_template, request, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash
from pathlib import Path
from db import get_db_connection
import os

BASE_DIR = Path(__file__).resolve().parent.parent

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "Frontend" / "Templates"),
    static_folder=str(BASE_DIR / "Frontend" / "Static")
)

# Secret key for login sessions
app.secret_key = os.getenv(
    "SECRET_KEY",
    "smart-campus-development-key"
)


# HOME PAGE
@app.route('/')
def home():

    return render_template('login.html')


# LOGIN
@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        selected_role = request.form.get('role', '')

        # Check empty fields
        if not email or not password or not selected_role:
            return render_template(
                'login.html',
                server_error="Please fill in all required fields."
            )

        connection = None
        cursor = None

        try:

            connection = get_db_connection()
            cursor = connection.cursor()

            # Find user using institutional email
            cursor.execute(
                """
                SELECT user_id, full_name, Institutional_Email,
                       password_hash, role
                FROM `USER`
                WHERE Institutional_Email = %s
                """,
                (email,)
            )

            user = cursor.fetchone()

            # Check email and password
            if (
                not user
                or not user[3]
                or not check_password_hash(user[3], password)
            ):
                return render_template(
                    'login.html',
                    server_error="Invalid email or password."
                )

            # Check selected role
            if user[4] != selected_role:
                return render_template(
                    'login.html',
                    server_error="The selected role does not match your account."
                )

            # Create login session
            session.clear()

            session['user_id'] = user[0]
            session['full_name'] = user[1]
            session['email'] = user[2]
            session['role'] = user[4]

            # Redirect student to dashboard
            if user[4] == 'Student':
                return redirect(url_for('student_dashboard'))

            # Worker and Administrator dashboards will be connected later
            return render_template(
                'login.html',
                server_error="Your login is verified. This dashboard will be connected next."
            )

        except Exception:
            app.logger.exception("Login error")

            return render_template(
                'login.html',
                server_error="Unable to sign in. Please try again."
            )

        finally:

            if cursor:
                cursor.close()

            if connection:
                connection.close()

    return render_template('login.html')


# TEMPORARY STUDENT DASHBOARD
@app.route('/student/dashboard')
def student_dashboard():

    # Check whether student is logged in
    if 'user_id' not in session or session.get('role') != 'Student':
        return redirect(url_for('login'))

    return f"Welcome, {session['full_name']}! Student Dashboard will be created next."


# STUDENT REGISTRATION
@app.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':

        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        # Check empty fields
        if not full_name or not email or not password or not confirm_password:
            return render_template(
                'register.html',
                error="Please fill in all required fields."
            )

        # Check password length
        if len(password) < 8:
            return render_template(
                'register.html',
                error="Password must contain at least 8 characters."
            )

        # Check password confirmation
        if password != confirm_password:
            return render_template(
                'register.html',
                error="Passwords do not match."
            )

        connection = None
        cursor = None

        try:

            connection = get_db_connection()
            cursor = connection.cursor()

            # Check whether email already exists
            cursor.execute(
                """
                SELECT user_id
                FROM `USER`
                WHERE Institutional_Email = %s
                """,
                (email,)
            )

            existing_user = cursor.fetchone()

            if existing_user:
                return render_template(
                    'register.html',
                    error="This email is already registered."
                )

            # Securely hash password
            password_hash = generate_password_hash(password)

            # Insert student into USER table
            cursor.execute(
                """
                INSERT INTO `USER`
                (full_name, Institutional_Email, password_hash, role)
                VALUES (%s, %s, %s, %s)
                """,
                (full_name, email, password_hash, 'Student')
            )

            connection.commit()

            return render_template(
                'register.html',
                success="Registration successful! You can now sign in."
            )

        except Exception:
            app.logger.exception("Registration error")

            return render_template(
                'register.html',
                error="Unable to register right now. Please try again."
            )

        finally:

            if cursor:
                cursor.close()

            if connection:
                connection.close()

    return render_template('register.html')


# GET CATEGORIES
@app.route('/categories')
def get_categories():

    connection = None
    cursor = None

    try:

        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("SELECT * FROM CATEGORY")

        categories = cursor.fetchall()

        return jsonify(categories)

    finally:

        if cursor:
            cursor.close()

        if connection:
            connection.close()


if __name__ == '__main__':
    app.run(debug=True)