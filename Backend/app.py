from flask import Flask, jsonify, render_template, request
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