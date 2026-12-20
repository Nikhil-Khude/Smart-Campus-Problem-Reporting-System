from db import get_db_connection

try:
    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute("SELECT * FROM CATEGORY")

    categories = cursor.fetchall()

    print("Categories in Smart Campus:")

    for category in categories:
        print(category)

    cursor.close()
    connection.close()

except Exception as e:
    print("Error:", e)