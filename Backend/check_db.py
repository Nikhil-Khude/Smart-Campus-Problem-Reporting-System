"""Print the configured categories to confirm that MySQL is reachable."""

from db import get_db_connection


def main():
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT category_name FROM CATEGORY ORDER BY category_name")
        print("Categories in Smart Campus:")
        for (category_name,) in cursor.fetchall():
            print(f"- {category_name}")
    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":
    main()
