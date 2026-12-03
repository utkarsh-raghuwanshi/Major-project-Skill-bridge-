"""SkillBridge backend using Flask and the existing MySQL database.

Keep this file beside the templates/ and static/ folders.
Set SKILLBRIDGE_DB_PASSWORD in the terminal before running the website.
"""

import os
from pathlib import Path

import mysql.connector
from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash


# Find the project folders so Flask can load HTML and CSS from the right places.
PROJECT_FOLDER = Path(__file__).resolve().parent
TEMPLATE_FOLDER = PROJECT_FOLDER / "templates"
STATIC_FOLDER = PROJECT_FOLDER / "static"

# Create ONE Flask application using the project's templates/ and static/ folders.
app = Flask(
    __name__,
    template_folder=str(TEMPLATE_FOLDER),
    static_folder=str(STATIC_FOLDER),
)

# This secret key protects session cookies during local development.
app.secret_key = os.environ.get(
    "SKILLBRIDGE_SECRET_KEY", "change-this-local-development-key"
)


class DatabasePasswordMissing(Exception):
    """Raised when the MySQL password has not been set in the terminal."""


# Read the database settings from environment variables, without saving passwords here.
DB_CONFIG = {
    "host": os.environ.get("SKILLBRIDGE_DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("SKILLBRIDGE_DB_PORT", "3306")),
    "user": os.environ.get("SKILLBRIDGE_DB_USER", "root"),
    "password": os.environ.get("SKILLBRIDGE_DB_PASSWORD", ""),
    "database": os.environ.get("SKILLBRIDGE_DB_NAME", "skillbridge"),
}


def get_db_connection():
    # Connect to the SkillBridge database and give a clear message if the password is missing.
    if not DB_CONFIG["password"]:
        raise DatabasePasswordMissing(
            "Set SKILLBRIDGE_DB_PASSWORD in the VS Code terminal before using database features."
        )
    return mysql.connector.connect(**DB_CONFIG)


def fetch_all(sql, values=()):
    # Run a SELECT query and return every row as a dictionary.
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(sql, values)
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def fetch_one(sql, values=()):
    # Run a SELECT query and return the first row, or None if no row is found.
    rows = fetch_all(sql, values)
    return rows[0] if rows else None


def run_change(sql, values=()):
    # Save an INSERT, UPDATE, or DELETE query and roll back if anything fails.
    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(sql, values)
        connection.commit()
        return cursor.lastrowid
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def form_value(*names, default=""):
    # Accept common alternative field names so HTML forms can send their values easily.
    for name in names:
        value = request.form.get(name)
        if value is not None and value.strip() != "":
            return value.strip()
    return default


def find_field_id(value):
    # Find a career field by its numeric ID or its field name.
    if not value:
        return None
    value = str(value).strip()
    if value.isdigit():
        row = fetch_one(
            "SELECT field_ID FROM Fields WHERE field_ID = %s", (int(value),)
        )
    else:
        row = fetch_one(
            "SELECT field_ID FROM Fields WHERE LOWER(field_name) = LOWER(%s)",
            (value,),
        )
    return row["field_ID"] if row else None


def normalise_user_type(value):
    # Save account types using simple values that match the platform's user groups.
    value = (value or "").lower()
    if any(word in value for word in ("company", "production", "recruit", "organisation", "organization")):
        return "Company"
    if "student" in value:
        return "Student"
    return "Talent"


def get_profile(user_id):
    # Load the user's profile and the name of their selected career field.
    return fetch_one(
        """SELECT p.Profile_ID, p.User_ID, p.field_ID, p.Bio, p.Experience,
                  p.Portfolio_link, f.field_name
           FROM Profile p
           JOIN Fields f ON f.field_ID = p.field_ID
           WHERE p.User_ID = %s""",
        (user_id,),
    )


def get_roadmap_steps(field_id, user_id=None):
    # Load a field's ordered roadmap and mark each skill as completed or missing for this user.
    if user_id:
        return fetch_all(
            """SELECT r.roadmap_ID, r.field_ID, r.skill_ID, r.step_no,
                      r.description, s.Skill_Name,
                      CASE WHEN us.Skill_ID IS NULL THEN 'Missing'
                           ELSE 'Completed' END AS Skill_Status
               FROM Roadmaps r
               JOIN Skills s ON s.Skill_ID = r.skill_ID
               LEFT JOIN User_Skills us
                 ON us.Skill_ID = r.skill_ID AND us.User_ID = %s
               WHERE r.field_ID = %s
               ORDER BY r.step_no""",
            (user_id, field_id),
        )
    return fetch_all(
        """SELECT r.roadmap_ID, r.field_ID, r.skill_ID, r.step_no,
                  r.description, s.Skill_Name,
                  'Not assessed' AS Skill_Status
           FROM Roadmaps r
           JOIN Skills s ON s.Skill_ID = r.skill_ID
           WHERE r.field_ID = %s
           ORDER BY r.step_no""",
        (field_id,),
    )


def get_fields():
    # Keep the career-field dropdown consistent with the Fields table in MySQL.
    return fetch_all("SELECT field_ID, field_name FROM Fields ORDER BY field_name")


# Serve the CSS file for older HTML pages that still use href="styles.css".
@app.get("/styles.css")
@app.get("/style.css")
def styles_file():
    return send_from_directory(STATIC_FOLDER, "styles.css")


# Open the homepage, including links that still use index.html.
@app.get("/")
@app.get("/index.html")
def home():
    return render_template("index.html")


# Register the user and create their profile as one database transaction.
@app.route("/register", methods=["GET", "POST"])
@app.route("/register.html", methods=["GET", "POST"])
def register():
    fields = get_fields()

    # Show the registration form when the user opens the page.
    if request.method == "GET":
        return render_template("register.html", fields=fields)

    # Read the values submitted by the registration form.
    username = form_value("username", "full_name", "fullname", "name")
    email = form_value("email", "email_address").lower()
    password = form_value("password", "user_password", "pass")
    confirm_password = form_value("confirm_password", "confirmPassword", default="")
    user_type = normalise_user_type(
        form_value("user_type", "profile_type", "account_type", default="Talent")
    )
    field_value = form_value(
        "field_ID", "field_id", "field", "field_name", "interest"
    )
    bio = form_value("bio", "about", default="")
    experience = form_value("experience", "experience_level", default="Beginner")
    portfolio = form_value("portfolio_link", "portfolio", "portfolio_url", default="")

    # Check required details and password rules before saving anything.
    if not username or not email or not password:
        flash("Please enter your name, email, and password.", "error")
        return render_template("register.html", fields=fields), 400

    if confirm_password and confirm_password != password:
        flash("The passwords do not match.", "error")
        return render_template("register.html", fields=fields), 400

    if len(password) < 8:
        flash("Password must contain at least 8 characters.", "error")
        return render_template("register.html", fields=fields), 400

    # A valid field is required because Profile has a foreign key to Fields.
    field_id = find_field_id(field_value)
    if not field_id:
        flash("Please choose a valid career field.", "error")
        return render_template("register.html", fields=fields), 400

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        # Store a password hash, never the original password.
        cursor.execute(
            """INSERT INTO `User` (username, email, password_hash, user_type)
               VALUES (%s, %s, %s, %s)""",
            (username, email, generate_password_hash(password), user_type),
        )
        user_id = cursor.lastrowid

        # Create the profile linked to the new account.
        cursor.execute(
            """INSERT INTO Profile
               (User_ID, field_ID, Bio, Experience, Portfolio_link)
               VALUES (%s, %s, %s, %s, %s)""",
            (user_id, field_id, bio, experience, portfolio),
        )

        # Save both records together and sign the new user in.
        connection.commit()
        session.clear()
        session["user_id"] = user_id
        session["username"] = username
        session["user_type"] = user_type
        flash("Registration successful!", "success")
        return redirect(url_for("dashboard"))

    except mysql.connector.IntegrityError:
        # Undo partial changes if the email is already registered or a constraint fails.
        connection.rollback()
        flash("This email may already be registered. Please log in instead.", "error")
        return render_template("register.html", fields=get_fields()), 409
    except Exception:
        # Undo partial changes and write the full error to the VS Code terminal.
        connection.rollback()
        app.logger.exception("Registration failed")
        flash("Registration failed. Please check the VS Code terminal.", "error")
        return render_template("register.html", fields=get_fields()), 500
    finally:
        cursor.close()
        connection.close()


# Check the email and password, then start a session for a valid user.
@app.route("/login", methods=["GET", "POST"])
@app.route("/login.html", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    email = form_value("email", "email_address").lower()
    password = form_value("password", "user_password", "pass")
    user = fetch_one(
        "SELECT user_ID, username, email, password_hash, user_type FROM `User` WHERE email = %s",
        (email,),
    )

    # Verify the entered password against its stored hash.
    password_is_correct = False
    if user:
        try:
            password_is_correct = check_password_hash(user["password_hash"], password)
        except (ValueError, TypeError):
            password_is_correct = False

    if not password_is_correct:
        flash("Email or password is incorrect.", "error")
        return render_template("login.html"), 401

    # Start a fresh session after successful login.
    session.clear()
    session["user_id"] = user["user_ID"]
    session["username"] = user["username"]
    session["user_type"] = user["user_type"]
    flash("You are now logged in.", "success")
    return redirect(url_for("dashboard"))


# Log out the current user and return to the homepage.
@app.get("/logout")
def logout():
    session.clear()
    flash("You have logged out.", "success")
    return redirect(url_for("home"))


# Show the logged-in user's dashboard and saved progress.
@app.get("/dashboard")
@app.get("/dashboard.html")
def dashboard():
    user_id = session.get("user_id")
    if not user_id:
        flash("Please log in to view your dashboard.", "error")
        return redirect(url_for("login"))

    profile = get_profile(user_id)
    skill_count_row = fetch_one(
        "SELECT COUNT(*) AS total FROM User_Skills WHERE User_ID = %s", (user_id,)
    )
    badge_count_row = fetch_one(
        "SELECT COUNT(*) AS total FROM User_Badge WHERE User_ID = %s", (user_id,)
    )
    fields = get_fields()
    roadmap_steps = get_roadmap_steps(profile["field_ID"], user_id) if profile else []

    # Pass simple values to the dashboard template.
    return render_template(
        "dashboard.html",
        username=session.get("username", "User"),
        profile=profile,
        skills_completed=skill_count_row["total"] if skill_count_row else 0,
        badges_earned=badge_count_row["total"] if badge_count_row else 0,
        roadmap_steps=roadmap_steps,
        fields=fields,
    )


# Show career roadmap steps for the selected or saved career field.
@app.get("/career")
@app.get("/career.html")
@app.get("/roadmap")
def career():
    fields = get_fields()
    profile = get_profile(session["user_id"]) if session.get("user_id") else None
    chosen_field = request.args.get("field_id", type=int)

    if not chosen_field and profile:
        chosen_field = profile["field_ID"]
    if not chosen_field and fields:
        chosen_field = fields[0]["field_ID"]

    roadmap_steps = (
        get_roadmap_steps(chosen_field, session.get("user_id"))
        if chosen_field else []
    )
    selected_field = (
        fetch_one("SELECT field_ID, field_name FROM Fields WHERE field_ID = %s", (chosen_field,))
        if chosen_field else None
    )
    skill_gap = [step for step in roadmap_steps if step["Skill_Status"] == "Missing"]

    return render_template(
        "career.html",
        fields=fields,
        selected_field=selected_field,
        roadmap_steps=roadmap_steps,
        skill_gap=skill_gap,
    )


# Show and filter opportunities by career field, search text, or location.
@app.get("/opportunities")
@app.get("/opportunities.html")
def opportunities():
    fields = get_fields()
    field_id = request.args.get("field_id", type=int)
    search_text = request.args.get("q", "").strip()
    location = request.args.get("location", "").strip()

    sql = (
        "SELECT o.*, f.field_name FROM Opportunity o "
        "JOIN Fields f ON f.field_ID = o.field_ID WHERE 1=1"
    )
    values = []

    if field_id:
        sql += " AND o.field_ID = %s"
        values.append(field_id)
    if search_text:
        sql += " AND (o.title LIKE %s OR o.organization LIKE %s OR o.description LIKE %s)"
        search_value = f"%{search_text}%"
        values.extend([search_value, search_value, search_value])
    if location:
        sql += " AND o.location LIKE %s"
        values.append(f"%{location}%")

    sql += " ORDER BY o.opportunity_ID DESC"
    listings = fetch_all(sql, tuple(values))
    return render_template(
        "opportunities.html",
        fields=fields,
        opportunities=listings,
        search_text=search_text,
        selected_field_id=field_id,
        selected_location=location,
    )


# Display and update the logged-in user's profile and skills.
@app.route("/profile", methods=["GET", "POST"])
@app.route("/profile.html", methods=["GET", "POST"])
def profile():
    user_id = session.get("user_id")
    if not user_id:
        flash("Please log in to view your profile.", "error")
        return redirect(url_for("login"))

    if request.method == "POST":
        username = form_value("username", "full_name", "name", default=session.get("username", "User"))
        field_value = form_value("field_ID", "field_id", "field", default="")
        bio = form_value("bio", "about", default="")
        experience = form_value("experience", "experience_level", default="Beginner")
        portfolio = form_value("portfolio_link", "portfolio", "portfolio_url", default="")
        old_profile = get_profile(user_id)
        field_id = find_field_id(field_value) if field_value else (old_profile["field_ID"] if old_profile else None)

        if not field_id:
            flash("Please choose a valid career field.", "error")
            return redirect(url_for("profile"))

        connection = get_db_connection()
        cursor = connection.cursor()
        try:
            # Update the account name and profile details.
            cursor.execute(
                "UPDATE `User` SET username = %s WHERE user_ID = %s",
                (username, user_id),
            )
            cursor.execute(
                """UPDATE Profile
                   SET field_ID = %s, Bio = %s, Experience = %s, Portfolio_link = %s
                   WHERE User_ID = %s""",
                (field_id, bio, experience, portfolio, user_id),
            )

            # Update skills only if the form actually submitted a skills list.
            if "skill_ids" in request.form or "skills" in request.form:
                values = request.form.getlist("skill_ids") or request.form.getlist("skills")
                chosen_ids = sorted({int(value) for value in values if value.isdigit()})
                valid_ids = []
                for skill_id in chosen_ids:
                    cursor.execute(
                        "SELECT Skill_ID FROM Skills WHERE Skill_ID = %s AND Field_ID = %s",
                        (skill_id, field_id),
                    )
                    if cursor.fetchone():
                        valid_ids.append(skill_id)

                cursor.execute("DELETE FROM User_Skills WHERE User_ID = %s", (user_id,))
                for skill_id in valid_ids:
                    cursor.execute(
                        "INSERT INTO User_Skills (User_ID, Skill_ID, Skill_Level) VALUES (%s, %s, %s)",
                        (user_id, skill_id, form_value("skill_level", default="Beginner")),
                    )
                    cursor.execute("SELECT badges_ID FROM Badges WHERE skill_ID = %s", (skill_id,))
                    for badge_row in cursor.fetchall():
                        cursor.execute(
                            "SELECT user_badges_ID FROM User_Badge WHERE User_ID = %s AND badge_ID = %s",
                            (user_id, badge_row[0]),
                        )
                        # Award the badge only if the user does not already have it.
                        if not cursor.fetchone():
                            cursor.execute(
                                "INSERT INTO User_Badge (User_ID, badge_ID) VALUES (%s, %s)",
                                (user_id, badge_row[0]),
                            )

            connection.commit()
            session["username"] = username
            flash("Your profile has been updated.", "success")
        except Exception:
            connection.rollback()
            app.logger.exception("Profile update failed")
            flash("Profile update failed. Please check the terminal.", "error")
        finally:
            cursor.close()
            connection.close()
        return redirect(url_for("profile"))

    current_profile = get_profile(user_id)
    fields = get_fields()
    skills = fetch_all(
        """SELECT s.Skill_ID, s.Skill_Name, s.Field_ID, us.Skill_Level,
                  CASE WHEN us.Skill_ID IS NULL THEN 0 ELSE 1 END AS is_selected
           FROM Skills s
           LEFT JOIN User_Skills us ON us.Skill_ID = s.Skill_ID AND us.User_ID = %s
           ORDER BY s.Field_ID, s.Skill_Name""",
        (user_id,),
    )
    badges = fetch_all(
        """SELECT b.badges_ID, b.badge_name, b.description, ub.earned_at
           FROM User_Badge ub
           JOIN Badges b ON b.badges_ID = ub.badge_ID
           WHERE ub.User_ID = %s
           ORDER BY ub.earned_at DESC""",
        (user_id,),
    )
    return render_template(
        "profile.html",
        profile=current_profile,
        fields=fields,
        skills=skills,
        badges=badges,
        username=session.get("username"),
    )


# Return all career fields for pages that use JavaScript to build dropdowns.
@app.get("/api/fields")
def api_fields():
    return jsonify(get_fields())


# Return skills for one selected field, or all skills if no field is provided.
@app.get("/api/skills")
def api_skills():
    field_id = request.args.get("field_id", type=int)
    if field_id:
        rows = fetch_all(
            "SELECT Skill_ID, Field_ID, Skill_Name FROM Skills WHERE Field_ID = %s ORDER BY Skill_Name",
            (field_id,),
        )
    else:
        rows = fetch_all(
            "SELECT Skill_ID, Field_ID, Skill_Name FROM Skills ORDER BY Field_ID, Skill_Name"
        )
    return jsonify(rows)


# Save the logged-in user's skills and award the matching badges once.
@app.post("/api/user-skills")
def api_update_user_skills():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Please log in first."}), 401

    data = request.get_json(silent=True) or {}
    selected_values = data.get("skill_ids", [])
    if not isinstance(selected_values, list):
        selected_values = [selected_values]
    if not selected_values:
        selected_values = request.form.getlist("skill_ids")

    try:
        selected_ids = sorted({int(value) for value in selected_values})
    except (TypeError, ValueError):
        return jsonify({"error": "Skill IDs must be numbers."}), 400

    skill_level = data.get("skill_level") or request.form.get("skill_level", "Beginner")
    profile_data = get_profile(user_id)
    if not profile_data:
        return jsonify({"error": "No profile was found for this user."}), 404

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        valid_ids = []
        for skill_id in selected_ids:
            cursor.execute(
                "SELECT Skill_ID FROM Skills WHERE Skill_ID = %s AND Field_ID = %s",
                (skill_id, profile_data["field_ID"]),
            )
            if cursor.fetchone():
                valid_ids.append(skill_id)

        cursor.execute("DELETE FROM User_Skills WHERE User_ID = %s", (user_id,))
        for skill_id in valid_ids:
            cursor.execute(
                "INSERT INTO User_Skills (User_ID, Skill_ID, Skill_Level) VALUES (%s, %s, %s)",
                (user_id, skill_id, skill_level),
            )
            cursor.execute("SELECT badges_ID FROM Badges WHERE skill_ID = %s", (skill_id,))
            for badge_row in cursor.fetchall():
                cursor.execute(
                    "SELECT user_badges_ID FROM User_Badge WHERE User_ID = %s AND badge_ID = %s",
                    (user_id, badge_row[0]),
                )
                if not cursor.fetchone():
                    cursor.execute(
                        "INSERT INTO User_Badge (User_ID, badge_ID) VALUES (%s, %s)",
                        (user_id, badge_row[0]),
                    )

        connection.commit()
        return jsonify({"message": "Skills saved.", "saved_skill_ids": valid_ids}), 200
    except Exception:
        connection.rollback()
        app.logger.exception("Saving user skills failed")
        return jsonify({"error": "Could not save skills. Check the server terminal."}), 500
    finally:
        cursor.close()
        connection.close()


# Return the logged-in user's earned badges.
@app.get("/api/badges")
def api_badges():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Please log in first."}), 401
    return jsonify(
        fetch_all(
            """SELECT b.badges_ID, b.badge_name, b.description, ub.earned_at
               FROM User_Badge ub
               JOIN Badges b ON b.badges_ID = ub.badge_ID
               WHERE ub.User_ID = %s ORDER BY ub.earned_at DESC""",
            (user_id,),
        )
    )


# Return a career roadmap with the current user's completed and missing skills.
@app.get("/api/roadmap")
def api_roadmap():
    field_id = request.args.get("field_id", type=int)
    if not field_id and session.get("user_id"):
        profile_data = get_profile(session["user_id"])
        field_id = profile_data["field_ID"] if profile_data else None
    if not field_id:
        return jsonify({"error": "Provide field_id or log in with a profile."}), 400
    return jsonify(get_roadmap_steps(field_id, session.get("user_id")))


# Summarise the current user's skill gaps for their chosen field.
@app.get("/api/skill-gap")
def api_skill_gap():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Please log in first."}), 401
    profile_data = get_profile(user_id)
    if not profile_data:
        return jsonify({"error": "No profile was found."}), 404

    steps = get_roadmap_steps(profile_data["field_ID"], user_id)
    missing = [step for step in steps if step["Skill_Status"] == "Missing"]
    completed = [step for step in steps if step["Skill_Status"] == "Completed"]
    return jsonify({
        "completed_count": len(completed),
        "missing_count": len(missing),
        "missing_skills": missing,
        "completed_skills": completed,
    })


# Return opportunities and allow optional field, search-word, and location filters.
@app.get("/api/opportunities")
def api_opportunities():
    field_id = request.args.get("field_id", type=int)
    search_text = request.args.get("q", "").strip()
    location = request.args.get("location", "").strip()
    sql = (
        "SELECT o.*, f.field_name FROM Opportunity o "
        "JOIN Fields f ON f.field_ID = o.field_ID WHERE 1=1"
    )
    values = []
    if field_id:
        sql += " AND o.field_ID = %s"
        values.append(field_id)
    if search_text:
        sql += " AND (o.title LIKE %s OR o.organization LIKE %s OR o.description LIKE %s)"
        search_value = f"%{search_text}%"
        values.extend([search_value, search_value, search_value])
    if location:
        sql += " AND o.location LIKE %s"
        values.append(f"%{location}%")
    sql += " ORDER BY o.opportunity_ID DESC"
    return jsonify(fetch_all(sql, tuple(values)))


# Return summary information for the logged-in user's dashboard.
@app.get("/api/dashboard")
def api_dashboard():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Please log in first."}), 401

    profile_data = get_profile(user_id)
    skill_row = fetch_one(
        "SELECT COUNT(*) AS total FROM User_Skills WHERE User_ID = %s", (user_id,)
    )
    badge_row = fetch_one(
        "SELECT COUNT(*) AS total FROM User_Badge WHERE User_ID = %s", (user_id,)
    )
    roadmap = get_roadmap_steps(profile_data["field_ID"], user_id) if profile_data else []
    completed_count = sum(1 for step in roadmap if step["Skill_Status"] == "Completed")
    return jsonify({
        "username": session.get("username"),
        "user_type": session.get("user_type"),
        "profile": profile_data,
        "skills_completed": skill_row["total"] if skill_row else 0,
        "badges_earned": badge_row["total"] if badge_row else 0,
        "roadmap_steps": len(roadmap),
        "roadmap_completed": completed_count,
    })


# Allow logged-in company accounts to create an opportunity listing.
@app.post("/post-opportunity")
def post_opportunity():
    if not session.get("user_id") or session.get("user_type") != "Company":
        return jsonify({"error": "Please log in with a Company/Production House account."}), 403

    field_id = find_field_id(form_value("field_ID", "field_id", "field"))
    title = form_value("title", "role", "opportunity_title")
    kind = form_value("type", "opportunity_type", default="Project")
    location = form_value("location", default="Remote")
    description = form_value("description", "details")

    if not field_id or not title:
        return jsonify({"error": "Please provide a valid field and opportunity title."}), 400

    # Save the company name as the organisation label in the existing database design.
    run_change(
        """INSERT INTO Opportunity
           (field_ID, title, organization, type, location, description)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (field_id, title, session.get("username", "Company"), kind, location, description),
    )
    return jsonify({"message": "Opportunity posted successfully."}), 201


# Let a logged-in company view talent profiles without seeing private account details.
@app.get("/api/talent")
def api_talent():
    if not session.get("user_id") or session.get("user_type") != "Company":
        return jsonify({"error": "Please log in with a Company/Production House account."}), 403

    rows = fetch_all(
        """SELECT u.user_ID, u.username, p.Bio, p.Experience, p.Portfolio_link,
                  f.field_name,
                  GROUP_CONCAT(DISTINCT s.Skill_Name ORDER BY s.Skill_Name SEPARATOR ', ') AS skills,
                  GROUP_CONCAT(DISTINCT b.badge_name ORDER BY b.badge_name SEPARATOR ', ') AS badges
           FROM `User` u
           JOIN Profile p ON p.User_ID = u.user_ID
           JOIN Fields f ON f.field_ID = p.field_ID
           LEFT JOIN User_Skills us ON us.User_ID = u.user_ID
           LEFT JOIN Skills s ON s.Skill_ID = us.Skill_ID
           LEFT JOIN User_Badge ub ON ub.User_ID = u.user_ID
           LEFT JOIN Badges b ON b.badges_ID = ub.badge_ID
           WHERE u.user_type <> 'Company'
           GROUP BY u.user_ID, u.username, p.Bio, p.Experience, p.Portfolio_link, f.field_name
           ORDER BY u.username"""
    )
    return jsonify(rows)


# Show a readable message when the password was not set in the terminal.
@app.errorhandler(DatabasePasswordMissing)
def handle_missing_database_password(error):
    return (
        "<h2>SkillBridge needs the MySQL password</h2>"
        "<p>In the VS Code PowerShell terminal, run:</p>"
        '<pre>$env:SKILLBRIDGE_DB_PASSWORD="your-MySQL-root-password"</pre>'
        "<p>Use your own local MySQL password, then restart Backend.py.</p>",
        500,
    )


# Show a simple database error page while keeping details in the terminal log.
@app.errorhandler(mysql.connector.Error)
def handle_database_error(error):
    app.logger.exception("Database error")
    return (
        "<h2>SkillBridge database connection problem</h2>"
        "<p>Check that MySQL Server is running, the SkillBridge database exists, "
        "and SKILLBRIDGE_DB_PASSWORD is set in the VS Code terminal.</p>"
        "<p>More details are available in the VS Code terminal.</p>",
        500,
    )


# Return a simple page when a URL has no matching route.
@app.errorhandler(404)
def page_not_found(error):
    return "<h2>Page not found</h2><p>Check the URL or the HTML filename.</p>", 404


# Start Flask only after every route and helper has been defined.
if __name__ == "__main__":
    print("SkillBridge is starting at http://127.0.0.1:5000")
    print("Make sure SKILLBRIDGE_DB_PASSWORD is set in this terminal.")
    app.run(debug=True)
