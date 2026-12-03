"""SkillBridge backend: Flask + MySQL implementation for applicants and production houses.

Keep this file in the project root beside templates/ and static/.
Before running, execute actor_profile_migration.sql once in MySQL Workbench.
Set SKILLBRIDGE_DB_PASSWORD in the VS Code PowerShell terminal.
"""

import os
from pathlib import Path

import mysql.connector
from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


# -----------------------------------------------------------------------------
# Flask configuration
# -----------------------------------------------------------------------------

PROJECT_FOLDER = Path(__file__).resolve().parent
app = Flask(
    __name__,
    template_folder=str(PROJECT_FOLDER / "templates"),
    static_folder=str(PROJECT_FOLDER / "static"),
)
app.secret_key = os.environ.get(
    "SKILLBRIDGE_SECRET_KEY", "skillbridge-development-key-change-this"
)


# -----------------------------------------------------------------------------
# Database helpers
# -----------------------------------------------------------------------------

def get_db_connection():
    """Open the existing SkillBridge MySQL database."""
    password = os.environ.get("SKILLBRIDGE_DB_PASSWORD")
    if password is None:
        raise RuntimeError(
            "Please set SKILLBRIDGE_DB_PASSWORD in the VS Code PowerShell terminal."
        )

    return mysql.connector.connect(
        host=os.environ.get("SKILLBRIDGE_DB_HOST", "localhost"),
        port=int(os.environ.get("SKILLBRIDGE_DB_PORT", "3306")),
        user=os.environ.get("SKILLBRIDGE_DB_USER", "root"),
        password=password,
        database=os.environ.get("SKILLBRIDGE_DB_NAME", "SkillBridge"),
    )


def fetch_all(sql, values=()):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(sql, values)
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def fetch_one(sql, values=()):
    rows = fetch_all(sql, values)
    return rows[0] if rows else None


def form_value(*names, default=""):
    """Read a form value using the first populated name in the supplied list."""
    for name in names:
        value = request.form.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return default


def normalise_user_type(value):
    """Map the registration page labels to the values stored in User.user_type."""
    text = (value or "").strip().lower()
    if text in {"company", "production house", "production_house", "organisation", "organization"}:
        return "Company"
    if text in {"student", "applicant", "talent", "individual"}:
        return "Student"
    return None


def user_is_company():
    return session.get("user_type") == "Company"


def require_login():
    if not session.get("user_id"):
        flash("Please log in first.", "error")
        return redirect(url_for("login"))
    return None


def require_applicant():
    """Applicants are stored as Student; Company accounts must not use applicant pages."""
    login_redirect = require_login()
    if login_redirect:
        return login_redirect
    if user_is_company():
        flash("Roadmaps and applicant skills are available only to Applicants.", "error")
        return redirect(url_for("applicants"))
    return None


def require_company():
    login_redirect = require_login()
    if login_redirect:
        return login_redirect
    if not user_is_company():
        flash("This section is available only to Production Houses.", "error")
        return redirect(url_for("dashboard"))
    return None


def get_fields():
    return fetch_all("SELECT field_id, field_name FROM Fields ORDER BY field_name")


def get_profile(user_id):
    """Load a user profile, field name, measurements, and company details when applicable."""
    profile = fetch_one(
        """SELECT U.user_id, U.username, U.email, U.user_type,
                  P.field_id, F.field_name, P.bio, P.interests,
                  P.experience, P.portfolio_link,
                  P.height_cm, P.body_weight_kg
           FROM `User` U
           LEFT JOIN Profile P ON P.user_id = U.user_id
           LEFT JOIN Fields F ON F.field_id = P.field_id
           WHERE U.user_id = %s""",
        (user_id,),
    )

    if not profile:
        return None

    # Preserve capitalised aliases used by the existing dashboard template.
    profile["Bio"] = profile.get("bio")
    profile["Experience"] = profile.get("experience")
    profile["Portfolio_link"] = profile.get("portfolio_link")

    if profile["user_type"] == "Company":
        profile["organization"] = fetch_one(
            """SELECT org_id, org_name, location, website, description
               FROM Organization WHERE user_id = %s""",
            (user_id,),
        )
    else:
        profile["organization"] = None

    return profile


def get_user_skills(user_id):
    return fetch_all(
        """SELECT S.skill_id, S.skill_name AS Skill_Name,
                  S.skill_name, US.skill_level
           FROM User_Skills US
           JOIN Skills S ON S.skill_id = US.skill_id
           WHERE US.user_id = %s
           ORDER BY S.skill_name""",
        (user_id,),
    )


def get_user_badges(user_id):
    """Return badges earned by a user, matching the actual Badges table key."""
    return fetch_all(
        """SELECT B.badges_ID AS badge_id, B.badge_name, B.description, UB.earned_at
           FROM User_Badge UB
           JOIN Badges B ON B.badges_ID = UB.badge_ID
           WHERE UB.user_ID = %s
           ORDER BY UB.earned_at DESC, B.badge_name""",
        (user_id,),
    )

def get_roadmap_steps(user_id, field_id):
    """Return roadmap steps with the current user's completion status."""
    return fetch_all(
        """SELECT R.roadmap_id, R.step_no, R.description,
                  S.skill_id, S.skill_name AS Skill_Name, S.skill_name,
                  COALESCE(US.skill_level, 'Not Started') AS skill_level,
                  CASE
                    WHEN LOWER(COALESCE(US.skill_level, ''))
                         IN ('completed', 'complete', 'done') THEN 'Completed'
                    WHEN US.user_id IS NOT NULL THEN 'In Progress'
                    ELSE 'Pending'
                  END AS Skill_Status
           FROM Roadmaps R
           JOIN Skills S ON S.skill_id = R.skill_id
           LEFT JOIN User_Skills US
             ON US.skill_id = S.skill_id AND US.user_id = %s
           WHERE R.field_id = %s
           ORDER BY R.step_no""",
        (user_id, field_id),
    )


def get_available_skills(user_id, field_id):
    """Return field-specific skills not already present in the user's skill list."""
    return fetch_all(
        """SELECT S.skill_id, S.skill_name
           FROM Skills S
           LEFT JOIN User_Skills US
             ON US.skill_id = S.skill_id AND US.user_id = %s
           WHERE S.field_id = %s AND US.user_skill_id IS NULL
           ORDER BY S.skill_name""",
        (user_id, field_id),
    )


def award_badges_for_skill(cursor, user_id, skill_id):
    """Award every badge linked to a completed skill without duplicates.

    The live MySQL table uses Badges.badges_ID (plural), while
    User_Badge.badge_ID is singular. Keep those names distinct here.
    """
    cursor.execute(
        """INSERT IGNORE INTO User_Badge (user_ID, badge_ID)
           SELECT %s, badges_ID FROM Badges WHERE skill_ID = %s""",
        (user_id, skill_id),
    )

def get_company_org_id(user_id):
    row = fetch_one(
        "SELECT org_id FROM Organization WHERE user_id = %s", (user_id,)
    )
    return row["org_id"] if row else None


def validate_measurement(raw_value, label, maximum):
    """Convert an optional measurement to a positive decimal value."""
    if raw_value is None or str(raw_value).strip() == "":
        return None
    try:
        value = float(raw_value)
    except (TypeError, ValueError):
        raise ValueError(f"Please enter a valid {label}.")
    if value <= 0 or value > maximum:
        raise ValueError(f"Please enter a valid {label}.")
    return value


# -----------------------------------------------------------------------------
# Home and career overview
# -----------------------------------------------------------------------------

@app.get("/")
def home():
    return render_template("index.html")


@app.get("/career")
@app.get("/career.html")
def career():
    # A Production House should not see the roadmap/career section.
    if user_is_company():
        return redirect(url_for("applicants"))
    if session.get("user_id"):
        guard = require_applicant()
        if guard:
            return guard
    return render_template("career.html")


# -----------------------------------------------------------------------------
# Registration
# -----------------------------------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html", fields=get_fields())

    username = form_value("username", "full_name", "fullname", "name")
    email = form_value("email", "email_address").lower()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")
    user_type = normalise_user_type(
        form_value("user_type", "account_type", "profile_type", default="Student")
    )

    if not user_type:
        flash("Please select Applicant or Production House.", "error")
        return render_template("register.html", fields=get_fields()), 400

    field_value = form_value("field_id", "field_ID")
    bio = form_value("bio")
    experience = form_value("experience", default="Less than 3 years")
    portfolio = form_value("portfolio_link", "portfolio", "portfolio_url")
    org_name = form_value("org_name", "organization_name")
    location = form_value("location")
    website = form_value("website")
    description = form_value("description")

    if not username or not email or not password:
        flash("Please fill in your name, email, and password.", "error")
        return render_template("register.html", fields=get_fields()), 400
    if confirm_password != password:
        flash("Passwords do not match.", "error")
        return render_template("register.html", fields=get_fields()), 400
    if len(password) < 8:
        flash("Password must contain at least 8 characters.", "error")
        return render_template("register.html", fields=get_fields()), 400
    if user_type == "Company" and not org_name:
        flash("Please enter your Production House name.", "error")
        return render_template("register.html", fields=get_fields()), 400

    try:
        field_id = int(field_value)
    except (TypeError, ValueError):
        flash("Please select a valid career field.", "error")
        return render_template("register.html", fields=get_fields()), 400

    field_row = fetch_one(
        "SELECT field_id, field_name FROM Fields WHERE field_id = %s",
        (field_id,),
    )
    if not field_row:
        flash("Please select a valid career field.", "error")
        return render_template("register.html", fields=get_fields()), 400

    is_acting_applicant = (
        user_type == "Student" and field_row["field_name"].strip().lower() == "acting"
    )
    try:
        height_cm = validate_measurement(
            request.form.get("height_cm") if is_acting_applicant else None,
            "height in centimetres", 300,
        )
        body_weight_kg = validate_measurement(
            request.form.get("body_weight_kg") if is_acting_applicant else None,
            "weight in kilograms", 500,
        )
    except ValueError as error:
        flash(str(error), "error")
        return render_template("register.html", fields=get_fields()), 400

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """INSERT INTO `User` (username, email, password_hash, user_type)
               VALUES (%s, %s, %s, %s)""",
            (username, email, generate_password_hash(password), user_type),
        )
        user_id = cursor.lastrowid

        cursor.execute(
            """INSERT INTO Profile
               (user_id, field_id, bio, experience, portfolio_link,
                height_cm, body_weight_kg)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (user_id, field_id, bio, experience, portfolio, height_cm, body_weight_kg),
        )

        if user_type == "Company":
            cursor.execute(
                """INSERT INTO Organization
                   (user_id, org_name, location, website, description)
                   VALUES (%s, %s, %s, %s, %s)""",
                (user_id, org_name, location, website, description),
            )

        connection.commit()
        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("login"))

    except mysql.connector.IntegrityError:
        connection.rollback()
        flash("This email is already registered.", "error")
        return render_template("register.html", fields=get_fields()), 409
    except mysql.connector.Error:
        connection.rollback()
        app.logger.exception("Database error during registration.")
        flash("Registration failed because of a database error. Check the VS Code terminal.", "error")
        return render_template("register.html", fields=get_fields()), 500
    finally:
        cursor.close()
        connection.close()


# -----------------------------------------------------------------------------
# Login and role-specific landing pages
# -----------------------------------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    email = form_value("email", "email_address").lower()
    password = request.form.get("password", "")
    user = fetch_one(
        """SELECT user_id, username, email, password_hash, user_type
           FROM `User` WHERE email = %s""",
        (email,),
    )

    if not user or not check_password_hash(user["password_hash"], password):
        flash("Incorrect email or password.", "error")
        return render_template("login.html"), 401

    session.clear()
    session["user_id"] = user["user_id"]
    session["username"] = user["username"]
    session["user_type"] = normalise_user_type(user["user_type"]) or user["user_type"]
    flash("Login successful.", "success")

    if session["user_type"] == "Company":
        return redirect(url_for("applicants"))
    return redirect(url_for("dashboard"))


# -----------------------------------------------------------------------------
# Applicant dashboard
# -----------------------------------------------------------------------------

@app.get("/dashboard")
@app.get("/dashboard.html")
def dashboard():
    guard = require_applicant()
    if guard:
        return guard

    user_id = session["user_id"]
    profile = get_profile(user_id)
    if not profile:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("login"))

    roadmap_steps = get_roadmap_steps(user_id, profile["field_id"])
    skills = get_user_skills(user_id)
    badges = get_user_badges(user_id)
    roadmap_total = len(roadmap_steps)
    roadmap_completed = sum(1 for step in roadmap_steps if step["Skill_Status"] == "Completed")
    progress_percent = round((roadmap_completed / roadmap_total) * 100) if roadmap_total else 0
    skills_completed = sum(
        1 for skill in skills
        if str(skill.get("skill_level", "")).lower() in {"completed", "complete", "done"}
    )

    return render_template(
        "dashboard.html",
        username=profile.get("username", session.get("username", "Applicant")),
        profile=profile,
        roadmap_steps=roadmap_steps,
        roadmap_total=roadmap_total,
        roadmap_completed=roadmap_completed,
        progress_percent=progress_percent,
        skills=skills,
        skills_added=len(skills),
        skills_completed=skills_completed,
        badges=badges,
        badges_earned=len(badges),
    )


# -----------------------------------------------------------------------------
# Dedicated applicant roadmap and skill actions
# -----------------------------------------------------------------------------

@app.get("/roadmap")
@app.get("/roadmap.html")
def roadmap():
    guard = require_applicant()
    if guard:
        return guard

    profile = get_profile(session["user_id"])
    if not profile or profile.get("field_id") is None:
        flash("Please choose a career field in your profile first.", "error")
        return redirect(url_for("profile"))

    roadmap_steps = get_roadmap_steps(session["user_id"], profile["field_id"])
    available_skills = get_available_skills(session["user_id"], profile["field_id"])
    skills = get_user_skills(session["user_id"])
    badges = get_user_badges(session["user_id"])
    total = len(roadmap_steps)
    completed = sum(1 for step in roadmap_steps if step["Skill_Status"] == "Completed")
    progress_percent = round((completed / total) * 100) if total else 0

    return render_template(
        "roadmap.html",
        profile=profile,
        username=session.get("username"),
        roadmap_steps=roadmap_steps,
        available_skills=available_skills,
        skills=skills,
        badges=badges,
        roadmap_total=total,
        roadmap_completed=completed,
        progress_percent=progress_percent,
    )


@app.post("/skills/add")
def add_skill():
    guard = require_applicant()
    if guard:
        return guard

    profile = get_profile(session["user_id"])
    if not profile or not profile.get("field_id"):
        flash("Please select a career field in your profile first.", "error")
        return redirect(url_for("profile"))

    try:
        skill_id = int(form_value("skill_id"))
    except (TypeError, ValueError):
        flash("Please select a valid skill.", "error")
        return redirect(url_for("roadmap"))

    skill_level = form_value("skill_level", default="In Progress").title()
    if skill_level not in {"Beginner", "In Progress", "Completed"}:
        skill_level = "In Progress"

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "SELECT skill_id FROM Skills WHERE skill_id = %s AND field_id = %s",
            (skill_id, profile["field_id"]),
        )
        if cursor.fetchone() is None:
            flash("That skill does not belong to your selected career field.", "error")
            return redirect(url_for("roadmap"))

        cursor.execute(
            """INSERT INTO User_Skills (user_id, skill_id, skill_level)
               VALUES (%s, %s, %s)
               ON DUPLICATE KEY UPDATE skill_level = VALUES(skill_level)""",
            (session["user_id"], skill_id, skill_level),
        )
        if skill_level == "Completed":
            award_badges_for_skill(cursor, session["user_id"], skill_id)
        connection.commit()
        flash("Skill added to your profile.", "success")
    except mysql.connector.Error:
        connection.rollback()
        app.logger.exception("Could not add applicant skill.")
        flash("The skill could not be saved. Check the VS Code terminal.", "error")
    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("roadmap"))


@app.post("/roadmap/complete/<int:skill_id>")
def complete_roadmap_skill(skill_id):
    guard = require_applicant()
    if guard:
        return guard

    profile = get_profile(session["user_id"])
    if not profile or not profile.get("field_id"):
        flash("Please select a career field in your profile first.", "error")
        return redirect(url_for("profile"))

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        # Only skills included in this applicant's selected roadmap can be completed here.
        cursor.execute(
            """SELECT S.skill_id FROM Roadmaps R
               JOIN Skills S ON S.skill_id = R.skill_id
               WHERE R.field_id = %s AND S.skill_id = %s""",
            (profile["field_id"], skill_id),
        )
        if cursor.fetchone() is None:
            flash("This skill is not part of your selected roadmap.", "error")
            return redirect(url_for("roadmap"))

        cursor.execute(
            """INSERT INTO User_Skills (user_id, skill_id, skill_level)
               VALUES (%s, %s, 'Completed')
               ON DUPLICATE KEY UPDATE skill_level = 'Completed'""",
            (session["user_id"], skill_id),
        )
        award_badges_for_skill(cursor, session["user_id"], skill_id)
        connection.commit()
        flash("Skill marked as completed. Any available badge has been added to your profile.", "success")
    except mysql.connector.Error:
        connection.rollback()
        app.logger.exception("Could not mark roadmap skill as completed.")
        flash("The skill status could not be updated. Check the VS Code terminal.", "error")
    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("roadmap"))


# -----------------------------------------------------------------------------
# Company / Production House applicant discovery and request sending
# -----------------------------------------------------------------------------

@app.get("/applicants")
@app.get("/applicants.html")
def applicants():
    guard = require_company()
    if guard:
        return guard

    applicant_rows = fetch_all(
        """SELECT U.user_id, U.username, F.field_name,
                  P.bio, P.experience, P.portfolio_link,
                  P.height_cm, P.body_weight_kg
           FROM `User` U
           JOIN Profile P ON P.user_id = U.user_id
           LEFT JOIN Fields F ON F.field_id = P.field_id
           WHERE U.user_type <> 'Company'
           ORDER BY U.username"""
    )
    return render_template("applicants.html", applicants=applicant_rows)


@app.get("/applicant/<int:applicant_id>")
def applicant_detail(applicant_id):
    guard = require_company()
    if guard:
        return guard

    profile = get_profile(applicant_id)
    if not profile or profile.get("user_type") == "Company":
        flash("Applicant profile not found.", "error")
        return redirect(url_for("applicants"))

    # Do not expose private email addresses to Production Houses.
    profile.pop("email", None)
    skills = get_user_skills(applicant_id)
    badges = get_user_badges(applicant_id)
    org_id = get_company_org_id(session["user_id"])
    already_requested = False
    if org_id:
        existing = fetch_one(
            "SELECT shortlist_id FROM Shortlist WHERE org_id = %s AND user_id = %s",
            (org_id, applicant_id),
        )
        already_requested = existing is not None

    return render_template(
        "applicant_detail.html",
        profile=profile,
        skills=skills,
        badges=badges,
        already_requested=already_requested,
    )


@app.post("/applicant/<int:applicant_id>/request")
def send_applicant_request(applicant_id):
    guard = require_company()
    if guard:
        return guard

    org_id = get_company_org_id(session["user_id"])
    if not org_id:
        flash("Your Production House profile is incomplete. Please update it first.", "error")
        return redirect(url_for("profile"))

    applicant = fetch_one(
        "SELECT user_id FROM `User` WHERE user_id = %s AND user_type <> 'Company'",
        (applicant_id,),
    )
    if not applicant:
        flash("Applicant not found.", "error")
        return redirect(url_for("applicants"))

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        # The existing Shortlist table stores a Production House's request/interest in an applicant.
        cursor.execute(
            "INSERT IGNORE INTO Shortlist (org_id, user_id) VALUES (%s, %s)",
            (org_id, applicant_id),
        )
        connection.commit()
        if cursor.rowcount:
            flash("Your request has been sent to this applicant.", "success")
        else:
            flash("You have already sent a request to this applicant.", "info")
    except mysql.connector.Error:
        connection.rollback()
        app.logger.exception("Could not send applicant request.")
        flash("The request could not be saved. Check the VS Code terminal.", "error")
    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("applicant_detail", applicant_id=applicant_id))


# -----------------------------------------------------------------------------
# Opportunities (Applicants only; Production Houses are directed to Applicants)
# -----------------------------------------------------------------------------

@app.get("/opportunities")
@app.get("/opportunities.html")
def opportunities():
    guard = require_applicant()
    if guard:
        return guard

    # Read the three filters submitted by opportunities.html.
    search_text = request.args.get("q", "").strip()
    selected_field = request.args.get("field_id", "").strip()
    selected_location = request.args.get("location", "").strip()

    # Start with all opportunities, then add only the filters the user supplied.
    sql = """SELECT O.opportunity_id, O.title, O.organization, O.type,
                    O.location, O.description, F.field_name
             FROM Opportunity O
             LEFT JOIN Fields F ON F.field_id = O.field_id
             WHERE 1 = 1"""
    values = []

    if search_text:
        sql += " AND (O.title LIKE %s OR O.organization LIKE %s OR O.description LIKE %s)"
        search_value = f"%{search_text}%"
        values.extend([search_value, search_value, search_value])

    if selected_field:
        try:
            field_id = int(selected_field)
        except ValueError:
            field_id = None
        if field_id is not None:
            sql += " AND O.field_id = %s"
            values.append(field_id)

    if selected_location:
        sql += " AND O.location LIKE %s"
        values.append(f"%{selected_location}%")

    sql += " ORDER BY O.opportunity_id DESC"
    opportunity_rows = fetch_all(sql, tuple(values))

    # opportunities.html uses both `filters` and `fields` to retain filter choices.
    return render_template(
        "opportunities.html",
        opportunities=opportunity_rows,
        fields=get_fields(),
        filters={
            "q": search_text,
            "field_id": selected_field,
            "location": selected_location,
        },
    )


# -----------------------------------------------------------------------------
# Profile view and Edit Profile
# -----------------------------------------------------------------------------

@app.route("/profile", methods=["GET", "POST"])
def profile():
    guard = require_login()
    if guard:
        return guard

    user_id = session["user_id"]
    if request.method == "GET":
        profile_data = get_profile(user_id)
        if not profile_data:
            session.clear()
            flash("Your account could not be found. Please log in again.", "error")
            return redirect(url_for("login"))

        skills = get_user_skills(user_id) if profile_data["user_type"] != "Company" else []
        badges = get_user_badges(user_id) if profile_data["user_type"] != "Company" else []
        return render_template(
            "profile.html",
            profile=profile_data,
            fields=get_fields(),
            skills=skills,
            badges=badges,
        )

    username = form_value("username", "full_name")
    if not username:
        flash("Name cannot be empty.", "error")
        return redirect(url_for("profile"))

    current_profile = get_profile(user_id)
    if not current_profile:
        flash("Profile not found. Please log in again.", "error")
        return redirect(url_for("login"))

    field_value = form_value("field_id", "field_ID", default=str(current_profile.get("field_id") or ""))
    try:
        field_id = int(field_value)
    except (TypeError, ValueError):
        flash("Please select a valid career field.", "error")
        return redirect(url_for("profile"))

    field_row = fetch_one(
        "SELECT field_id, field_name FROM Fields WHERE field_id = %s",
        (field_id,),
    )
    if not field_row:
        flash("Please select a valid career field.", "error")
        return redirect(url_for("profile"))

    bio = form_value("bio")
    experience = form_value("experience", default=current_profile.get("experience") or "Less than 3 years")
    portfolio = form_value("portfolio_link", "portfolio", default=current_profile.get("portfolio_link") or "")

    is_acting_applicant = (
        current_profile["user_type"] != "Company"
        and field_row["field_name"].strip().lower() == "acting"
    )
    try:
        height_cm = validate_measurement(
            request.form.get("height_cm") if is_acting_applicant else None,
            "height in centimetres", 300,
        )
        body_weight_kg = validate_measurement(
            request.form.get("body_weight_kg") if is_acting_applicant else None,
            "weight in kilograms", 500,
        )
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("profile"))

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "UPDATE `User` SET username = %s WHERE user_id = %s",
            (username, user_id),
        )
        cursor.execute(
            """UPDATE Profile
               SET field_id = %s, bio = %s, experience = %s,
                   portfolio_link = %s, height_cm = %s, body_weight_kg = %s
               WHERE user_id = %s""",
            (field_id, bio, experience, portfolio, height_cm, body_weight_kg, user_id),
        )

        if current_profile["user_type"] == "Company":
            org_name = form_value("org_name", "organization_name")
            location = form_value("location")
            website = form_value("website")
            description = form_value("description")
            if not org_name:
                flash("Production House name cannot be empty.", "error")
                return redirect(url_for("profile"))

            cursor.execute(
                """UPDATE Organization
                   SET org_name = %s, location = %s, website = %s, description = %s
                   WHERE user_id = %s""",
                (org_name, location, website, description, user_id),
            )

        connection.commit()
        session["username"] = username
        flash("Your profile has been updated.", "success")
        return redirect(url_for("profile"))

    except mysql.connector.Error:
        connection.rollback()
        app.logger.exception("Database error while updating profile.")
        flash("Could not update your profile. Check the VS Code terminal.", "error")
        return redirect(url_for("profile"))
    finally:
        cursor.close()
        connection.close()


# -----------------------------------------------------------------------------
# Logout and friendly database errors
# -----------------------------------------------------------------------------

@app.get("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


@app.errorhandler(mysql.connector.Error)
def handle_database_error(error):
    app.logger.exception("SkillBridge database error: %s", error)
    return (
        "<h2>SkillBridge could not complete this database operation.</h2>"
        "<p>Check the VS Code terminal for the exact MySQL error, then confirm that the schema migration has been run.</p>",
        500,
    )


# -----------------------------------------------------------------------------
# Run the application
# -----------------------------------------------------------------------------

if __name__ == "__main__":
    print("SkillBridge is starting at http://127.0.0.1:5000")
    app.run(debug=True)
