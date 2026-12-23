import argparse
import getpass
import re

from werkzeug.security import generate_password_hash

from db import get_db_connection


def main():
    parser = argparse.ArgumentParser(description="Create a trusted Smart Campus staff account.")
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--role", required=True, choices=("ADMIN", "WORKER"))
    args = parser.parse_args()

    name = args.name.strip()
    email = args.email.strip().lower()
    if not 2 <= len(name) <= 100:
        parser.error("name must contain 2 to 100 characters")
    if len(email) > 150 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        parser.error("enter a valid email address")
    minimum_password_length = 12 if args.role == "ADMIN" else 8
    password = getpass.getpass(
        f"Temporary password (minimum {minimum_password_length} characters): "
    )
    confirmation = getpass.getpass("Confirm password: ")
    if len(password) < minimum_password_length or password != confirmation:
        parser.error(
            f"passwords must match and contain at least {minimum_password_length} characters"
        )

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT user_id FROM `USER` WHERE institutional_email = %s", (email,))
        if cursor.fetchone():
            parser.error("an account with this email already exists")
        cursor.execute(
            "INSERT INTO `USER` (full_name, institutional_email, password_hash, role) "
            "VALUES (%s, %s, %s, %s)",
            (name, email, generate_password_hash(password), args.role),
        )
        connection.commit()
        print(f"Created {args.role} account for {email}.")
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":
    main()

