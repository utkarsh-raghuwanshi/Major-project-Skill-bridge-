import os
from pathlib import Path

import mysql.connector


# Find the project folder and the two SQL files.
BASE_DIR = Path(__file__).resolve().parent
SCHEMA_FILE = BASE_DIR / "database" / "schema.sql"
SEED_FILE = BASE_DIR / "database" / "seed.sql"


# Connect to MySQL Server without selecting a database first.
def connect_to_mysql():
    password = os.environ.get("SKILLBRIDGE_DB_PASSWORD")

    if not password:
        raise RuntimeError(
            "Set SKILLBRIDGE_DB_PASSWORD in the terminal first."
        )

    return mysql.connector.connect(
        host=os.environ.get("SKILLBRIDGE_DB_HOST", "localhost"),
        port=int(os.environ.get("SKILLBRIDGE_DB_PORT", "3306")),
        user=os.environ.get("SKILLBRIDGE_DB_USER", "root"),
        password=password
    )


# Read a SQL file and separate its commands.
def read_sql_commands(file_path):
    if not file_path.exists():
        raise FileNotFoundError(f"SQL file not found: {file_path}")

    sql_text = file_path.read_text(encoding="utf-8")

    # Remove complete SQL comment lines.
    lines = []
    for line in sql_text.splitlines():
        if line.strip().startswith("--") or line.strip().startswith("#"):
            continue
        lines.append(line)

    # These project SQL files contain ordinary SQL statements.
    sql_text = "\n".join(lines)

    return [
        command.strip()
        for command in sql_text.split(";")
        if command.strip()
    ]


# Execute each command in a SQL file.
def execute_sql_file(cursor, file_path):
    commands = read_sql_commands(file_path)

    for command in commands:
        cursor.execute(command)


# Create the tables and add initial data when needed.
def initialize_database():
    connection = connect_to_mysql()
    cursor = connection.cursor()

    try:
        print("Creating the SkillBridge database and tables...")

        # Create the database and tables using schema.sql.
        execute_sql_file(cursor, SCHEMA_FILE)

        # Make sure the SkillBridge database is selected.
        cursor.execute("USE SkillBridge")

        # Add a missing interests column for an older Profile table.
        cursor.execute("SHOW COLUMNS FROM Profile LIKE 'interests'")

        if cursor.fetchone() is None:
            cursor.execute(
                "ALTER TABLE Profile ADD COLUMN interests VARCHAR(255)"
            )
            print("Added the missing Profile.interests column.")

        # Avoid inserting the same initial reference data repeatedly.
        cursor.execute("SELECT COUNT(*) FROM Fields")
        field_count = cursor.fetchone()[0]

        if field_count == 0:
            print("Adding initial SkillBridge data...")

            # Add fields, skills, roadmaps, badges, and sample opportunities.
            execute_sql_file(cursor, SEED_FILE)
            connection.commit()

            print("Initial data added successfully.")

        else:
            print("Initial data already exists. Skipping seed.sql.")

        print("SkillBridge database initialization completed.")

    except Exception:
        connection.rollback()
        print("Database initialization failed. Check the error above.")
        raise

    finally:
        cursor.close()
        connection.close()


# Run database initialization only when this file is executed.
if __name__ == "__main__":
    initialize_database()