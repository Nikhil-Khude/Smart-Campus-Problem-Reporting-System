from flask import Flask, jsonify, render_template, request, redirect, url_for
from werkzeug.security import generate_password_hash
from pathlib import Path
from db import get_db_connection

BASE_DIR = Path(__file__).resolve().parent.parent

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "Frontend" / "Templates"),
    static_folder=str(BASE_DIR / "Frontend" / "Static")
)


@app.route('/')
def home():
    return render_template('login.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        return "Login backend will be connected in the next step."

    return render_template('login.html')

# STUDENT REGISTRATION
@app.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':

        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        # Check empty fields
        if not full_name or not email or not password:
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

        connection = get_db_connection()
        cursor = connection.cursor()

        try:
            # Check whether email already exists
            cursor.execute(
                "SELECT user_id FROM USER WHERE Institutional_Email = %s",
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
                INSERT INTO USER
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

        finally:
            cursor.close()
            connection.close()

    return render_template('register.html')


@app.route('/categories')
def get_categories():

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute("SELECT * FROM CATEGORY")

    categories = cursor.fetchall()

    cursor.close()
    connection.close()

    return jsonify(categories)


if __name__ == '__main__':
    app.run(debug=True)