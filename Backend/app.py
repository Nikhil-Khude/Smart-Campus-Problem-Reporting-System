from flask import Flask, jsonify
from db import get_db_connection

app = Flask(__name__)


@app.route('/')
def home():
    return "Welcome to Smart Campus Problem Reporting System!"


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