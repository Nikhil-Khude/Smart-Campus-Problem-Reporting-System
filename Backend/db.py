import mysql.connector
import os
from dotenv import load_dotenv
from pathlib import Path

# Load .env file from the main project folder
env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(env_path)


def get_db_connection():
    connection = mysql.connector.connect(
        host=os.getenv("DB_HOST"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME")
    )

    return connection