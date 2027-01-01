
from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)
import sqlite3
import os
import uuid
from functools import wraps
from werkzeug.utils import secure_filename


app = Flask(__name__)
app.secret_key = "student_portfolio_secret"

DATABASE = "student_portfolio.db"

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "Admin@123"

UPLOAD_FOLDER = os.path.join(
    app.root_path, "static", "uploads"
)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# ---------------- DATABASE CONNECTION ----------------

def get_db():
    connection = sqlite3.connect(
        os.path.join(app.root_path, DATABASE)
    )
    connection.row_factory = sqlite3.Row
    return connection


# ---------------- CREATE TABLES ----------------

def create_tables():

    connection = get_db()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT,
            department TEXT,
            year TEXT,
            password TEXT NOT NULL
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS skills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            skill_name TEXT UNIQUE NOT NULL
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS student_skills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            skill_id INTEGER NOT NULL
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS internships (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            company TEXT,
            role TEXT,
            duration TEXT
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            project_name TEXT,
            description TEXT,
            technology TEXT
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS certifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            certificate_name TEXT,
            issuer TEXT,
            year TEXT
        )
    """)

    columns = [
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(students)"
        ).fetchall()
    ]

    if "photo" not in columns:
        connection.execute(
            "ALTER TABLE students ADD COLUMN photo TEXT"
        )

    connection.commit()
    connection.close()


# ---------------- LOGIN DECORATORS ----------------

def student_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if "student_id" not in session:
            flash("Please login first.")
            return redirect(url_for("student_login"))

        return function(*args, **kwargs)

    return wrapper


def admin_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if not session.get("admin_logged_in"):
            flash("Admin login required.")
            return redirect(url_for("admin_login"))

        return function(*args, **kwargs)

    return wrapper


# ---------------- HELPER FUNCTIONS ----------------

def allowed_file(filename):

    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in ALLOWED_EXTENSIONS
    )


# ---------------- HOME ----------------

@app.route("/")
@app.route("/login")
def index():

    return render_template("login.html")


@app.route("/home")
def home():

    return redirect(url_for("index"))


# ---------------- STUDENT REGISTER ----------------

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        department = request.form.get("department", "").strip()
        year = request.form.get("year", "").strip()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("Please fill all required fields.")
            return redirect(url_for("register"))

        connection = get_db()

        try:

            connection.execute("""
                INSERT INTO students
                (name, email, phone, department, year, password)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                name, email, phone,
                department, year, password
            ))

            connection.commit()
            flash("Registration successful! Please login.")

        except sqlite3.IntegrityError:

            flash("Email already registered.")

        finally:

            connection.close()

        return redirect(url_for("student_login"))

    return render_template("register.html")


# ---------------- STUDENT LOGIN ----------------

@app.route("/student-login", methods=["GET", "POST"])
def student_login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = get_db()

        student = connection.execute("""
            SELECT * FROM students
            WHERE email = ? AND password = ?
        """, (email, password)).fetchone()

        connection.close()

        if student:

            session["student_id"] = student["id"]
            session["student_name"] = student["name"]

            return redirect(url_for("dashboard"))

        flash("Invalid email or password.")

    return render_template("student_login.html")


# ---------------- ADMIN LOGIN ----------------

@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if (
            username == ADMIN_USERNAME
            and password == ADMIN_PASSWORD
        ):

            session["admin_logged_in"] = True
            return redirect(url_for("admin_dashboard"))

        flash("Invalid admin username or password.")

    return render_template("admin_login.html")


# ---------------- STUDENT DASHBOARD ----------------

@app.route("/dashboard")
@student_required
def dashboard():

    student_id = session["student_id"]

    connection = get_db()

    student = connection.execute("""
        SELECT * FROM students
        WHERE id = ?
    """, (student_id,)).fetchone()

    if not student:

        connection.close()
        session.clear()

        flash("Student details not found. Please login again.")

        return redirect(url_for("student_login"))

    skills = connection.execute("""
        SELECT
            ss.id,
            s.skill_name
        FROM student_skills ss
        JOIN skills s ON ss.skill_id = s.id
        WHERE ss.student_id = ?
        ORDER BY ss.id DESC
    """, (student_id,)).fetchall()

    internships = connection.execute("""
        SELECT * FROM internships
        WHERE student_id = ?
        ORDER BY id DESC
    """, (student_id,)).fetchall()

    certificates = connection.execute("""
        SELECT * FROM certifications
        WHERE student_id = ?
        ORDER BY id DESC
    """, (student_id,)).fetchall()

    connection.close()

    return render_template(
        "dashboard.html",
        student=student,
        skills=skills,
        internships=internships,
        certificates=certificates
    )


# ---------------- UPDATE PROFILE ----------------

@app.route("/update-profile", methods=["GET", "POST"])
@student_required
def update_profile():

    student_id = session["student_id"]

    connection = get_db()

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        department = request.form.get("department", "").strip()
        year = request.form.get("year", "").strip()

        if not name or not email:

            flash("Name and email are required.")
            connection.close()

            return redirect(url_for("update_profile"))

        try:

            connection.execute("""
                UPDATE students
                SET name = ?,
                    email = ?,
                    phone = ?,
                    department = ?,
                    year = ?
                WHERE id = ?
            """, (
                name, email, phone,
                department, year, student_id
            ))

            connection.commit()

            session["student_name"] = name

            flash("Profile updated successfully!")

        except sqlite3.IntegrityError:

            flash("This email is already used.")

        finally:

            connection.close()

        return redirect(url_for("dashboard"))

    student = connection.execute("""
        SELECT * FROM students
        WHERE id = ?
    """, (student_id,)).fetchone()

    connection.close()

    if not student:
        session.clear()
        flash("Student details not found.")
        return redirect(url_for("student_login"))

    return render_template(
        "edit_profile.html",
        student=student
    )


# ---------------- UPLOAD PROFILE PHOTO ----------------

@app.route("/upload-photo", methods=["POST"])
@student_required
def upload_photo():

    file = request.files.get("photo")

    if not file or file.filename == "":

        flash("Please select a photo.")
        return redirect(url_for("dashboard"))

    if not allowed_file(file.filename):

        flash("Only PNG, JPG and JPEG files are allowed.")
        return redirect(url_for("dashboard"))

    student_id = session["student_id"]

    connection = get_db()

    student = connection.execute("""
        SELECT photo FROM students
        WHERE id = ?
    """, (student_id,)).fetchone()

    filename = secure_filename(file.filename)
    unique_name = str(uuid.uuid4()) + "_" + filename

    file.save(
        os.path.join(
            app.config["UPLOAD_FOLDER"],
            unique_name
        )
    )

    if student and student["photo"]:

        old_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            student["photo"]
        )

        if os.path.exists(old_path):
            os.remove(old_path)

    connection.execute("""
        UPDATE students
        SET photo = ?
        WHERE id = ?
    """, (unique_name, student_id))

    connection.commit()
    connection.close()

    flash("Profile photo updated successfully!")

    return redirect(url_for("dashboard"))


# ---------------- ADD SKILL ----------------

@app.route("/add-skill", methods=["POST"])
@student_required
def add_skill():

    skill_name = request.form.get(
        "skill_name", ""
    ).strip()

    if not skill_name:

        flash("Enter a skill name.")
        return redirect(url_for("dashboard"))

    connection = get_db()

    connection.execute("""
        INSERT OR IGNORE INTO skills (skill_name)
        VALUES (?)
    """, (skill_name,))

    skill = connection.execute("""
        SELECT id FROM skills
        WHERE skill_name = ?
    """, (skill_name,)).fetchone()

    connection.execute("""
        INSERT INTO student_skills
        (student_id, skill_id)
        SELECT ?, ?
        WHERE NOT EXISTS (
            SELECT 1 FROM student_skills
            WHERE student_id = ? AND skill_id = ?
        )
    """, (
        session["student_id"],
        skill["id"],
        session["student_id"],
        skill["id"]
    ))

    connection.commit()
    connection.close()

    flash("Skill added successfully!")

    return redirect(url_for("dashboard"))


# ---------------- EDIT SKILL ----------------

@app.route("/edit-skill/<int:id>", methods=["GET", "POST"])
@student_required
def edit_skill(id):

    connection = get_db()

    student_id = session["student_id"]

    skill = connection.execute("""
        SELECT
            ss.id,
            ss.skill_id,
            s.skill_name
        FROM student_skills ss
        JOIN skills s ON ss.skill_id = s.id
        WHERE ss.id = ? AND ss.student_id = ?
    """, (id, student_id)).fetchone()

    if not skill:

        connection.close()
        flash("Skill not found.")

        return redirect(url_for("dashboard"))

    if request.method == "POST":

        skill_name = request.form.get(
            "skill_name", ""
        ).strip()

        if not skill_name:

            flash("Enter a skill name.")
            connection.close()

            return redirect(url_for("edit_skill", id=id))

        connection.execute("""
            INSERT OR IGNORE INTO skills (skill_name)
            VALUES (?)
        """, (skill_name,))

        new_skill = connection.execute("""
            SELECT id FROM skills
            WHERE skill_name = ?
        """, (skill_name,)).fetchone()

        connection.execute("""
            UPDATE student_skills
            SET skill_id = ?
            WHERE id = ? AND student_id = ?
        """, (new_skill["id"], id, student_id))

        connection.commit()
        connection.close()

        flash("Skill updated successfully!")

        return redirect(url_for("dashboard"))

    connection.close()

    return render_template(
        "edit_skill.html",
        skill=skill
    )


# ---------------- DELETE SKILL ----------------

@app.route("/delete-skill/<int:id>", methods=["POST"])
@student_required
def delete_skill(id):

    connection = get_db()

    connection.execute("""
        DELETE FROM student_skills
        WHERE id = ? AND student_id = ?
    """, (id, session["student_id"]))

    connection.commit()
    connection.close()

    flash("Skill deleted successfully!")

    return redirect(url_for("dashboard"))


# ---------------- ADD INTERNSHIP ----------------

@app.route("/add-internship", methods=["POST"])
@student_required
def add_internship():

    company = request.form.get("company", "").strip()
    role = request.form.get("role", "").strip()
    duration = request.form.get("duration", "").strip()

    connection = get_db()

    connection.execute("""
        INSERT INTO internships
        (student_id, company, role, duration)
        VALUES (?, ?, ?, ?)
    """, (
        session["student_id"],
        company, role, duration
    ))

    connection.commit()
    connection.close()

    flash("Internship added successfully!")

    return redirect(url_for("dashboard"))


# ---------------- EDIT INTERNSHIP ----------------

@app.route("/edit-internship/<int:id>", methods=["GET", "POST"])
@student_required
def edit_internship(id):

    connection = get_db()

    internship = connection.execute("""
        SELECT * FROM internships
        WHERE id = ? AND student_id = ?
    """, (id, session["student_id"])).fetchone()

    if not internship:

        connection.close()
        flash("Internship not found.")

        return redirect(url_for("dashboard"))

    if request.method == "POST":

        company = request.form.get("company", "").strip()
        role = request.form.get("role", "").strip()
        duration = request.form.get("duration", "").strip()

        connection.execute("""
            UPDATE internships
            SET company = ?, role = ?, duration = ?
            WHERE id = ? AND student_id = ?
        """, (
            company, role, duration,
            id, session["student_id"]
        ))

        connection.commit()
        connection.close()

        flash("Internship updated successfully!")

        return redirect(url_for("dashboard"))

    connection.close()

    return render_template(
        "edit_internship.html",
        internship=internship
    )


# ---------------- DELETE INTERNSHIP ----------------

@app.route("/delete-internship/<int:id>", methods=["POST"])
@student_required
def delete_internship(id):

    connection = get_db()

    connection.execute("""
        DELETE FROM internships
        WHERE id = ? AND student_id = ?
    """, (id, session["student_id"]))

    connection.commit()
    connection.close()

    flash("Internship deleted successfully!")

    return redirect(url_for("dashboard"))


# ---------------- ADD CERTIFICATE ----------------

@app.route("/add-certificate", methods=["POST"])
@student_required
def add_certificate():

    certificate_name = request.form.get(
        "certificate_name", ""
    ).strip()

    issuer = request.form.get("issuer", "").strip()
    year = request.form.get("year", "").strip()

    connection = get_db()

    connection.execute("""
        INSERT INTO certifications
        (student_id, certificate_name, issuer, year)
        VALUES (?, ?, ?, ?)
    """, (
        session["student_id"],
        certificate_name,
        issuer,
        year
    ))

    connection.commit()
    connection.close()

    flash("Certificate added successfully!")

    return redirect(url_for("dashboard"))


# ---------------- EDIT CERTIFICATE ----------------

@app.route("/edit-certificate/<int:id>", methods=["GET", "POST"])
@student_required
def edit_certificate(id):

    connection = get_db()

    certificate = connection.execute("""
        SELECT * FROM certifications
        WHERE id = ? AND student_id = ?
    """, (id, session["student_id"])).fetchone()

    if not certificate:

        connection.close()
        flash("Certificate not found.")

        return redirect(url_for("dashboard"))

    if request.method == "POST":

        certificate_name = request.form.get(
            "certificate_name", ""
        ).strip()

        issuer = request.form.get("issuer", "").strip()
        year = request.form.get("year", "").strip()

        connection.execute("""
            UPDATE certifications
            SET certificate_name = ?,
                issuer = ?,
                year = ?
            WHERE id = ? AND student_id = ?
        """, (
            certificate_name,
            issuer,
            year,
            id,
            session["student_id"]
        ))

        connection.commit()
        connection.close()

        flash("Certificate updated successfully!")

        return redirect(url_for("dashboard"))

    connection.close()

    return render_template(
        "edit_certificate.html",
        certificate=certificate
    )


# ---------------- DELETE CERTIFICATE ----------------

@app.route("/delete-certificate/<int:id>", methods=["POST"])
@student_required
def delete_certificate(id):

    connection = get_db()

    connection.execute("""
        DELETE FROM certifications
        WHERE id = ? AND student_id = ?
    """, (id, session["student_id"]))

    connection.commit()
    connection.close()

    flash("Certificate deleted successfully!")

    return redirect(url_for("dashboard"))


# ---------------- ADMIN DASHBOARD ----------------

@app.route("/admin-dashboard")
@admin_required
def admin_dashboard():

    connection = get_db()

    total_students = connection.execute("""
        SELECT COUNT(*) FROM students
    """).fetchone()[0]

    total_internships = connection.execute("""
        SELECT COUNT(*) FROM internships
    """).fetchone()[0]

    total_certificates = connection.execute("""
        SELECT COUNT(*) FROM certifications
    """).fetchone()[0]

    total_skills = connection.execute("""
        SELECT COUNT(*) FROM student_skills
    """).fetchone()[0]

    connection.close()

    return render_template(
        "admin_dashboard.html",
        total_students=total_students,
        total_internships=total_internships,
        total_certificates=total_certificates,
        total_skills=total_skills
    )


# ---------------- ADMIN VIEW STUDENTS ----------------

@app.route("/admin-students")
@admin_required
def admin_students():

    connection = get_db()

    students = connection.execute("""
        SELECT * FROM students
        ORDER BY id DESC
    """).fetchall()

    connection.close()

    return render_template(
        "admin_students.html",
        students=students
    )


# ---------------- ADMIN STUDENT DETAILS ----------------

@app.route("/admin-student/<int:id>")
@admin_required
def admin_student_detail(id):

    connection = get_db()

    student = connection.execute("""
        SELECT * FROM students
        WHERE id = ?
    """, (id,)).fetchone()

    if not student:

        connection.close()
        flash("Student not found.")

        return redirect(url_for("admin_students"))

    skills = connection.execute("""
        SELECT s.skill_name
        FROM student_skills ss
        JOIN skills s ON ss.skill_id = s.id
        WHERE ss.student_id = ?
    """, (id,)).fetchall()

    internships = connection.execute("""
        SELECT * FROM internships
        WHERE student_id = ?
    """, (id,)).fetchall()

    certificates = connection.execute("""
        SELECT * FROM certifications
        WHERE student_id = ?
    """, (id,)).fetchall()

    connection.close()

    return render_template(
        "admin_student_detail.html",
        student=student,
        skills=skills,
        internships=internships,
        certificates=certificates
    )


# ---------------- ADMIN DELETE STUDENT ----------------

@app.route("/admin-delete-student/<int:id>", methods=["POST"])
@admin_required
def admin_delete_student(id):

    connection = get_db()

    student = connection.execute("""
        SELECT photo FROM students
        WHERE id = ?
    """, (id,)).fetchone()

    if not student:

        connection.close()
        flash("Student not found.")

        return redirect(url_for("admin_students"))

    connection.execute("""
        DELETE FROM student_skills
        WHERE student_id = ?
    """, (id,))

    connection.execute("""
        DELETE FROM internships
        WHERE student_id = ?
    """, (id,))

    connection.execute("""
        DELETE FROM projects
        WHERE student_id = ?
    """, (id,))

    connection.execute("""
        DELETE FROM certifications
        WHERE student_id = ?
    """, (id,))

    connection.execute("""
        DELETE FROM students
        WHERE id = ?
    """, (id,))

    connection.commit()
    connection.close()

    if student["photo"]:

        photo_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            student["photo"]
        )

        if os.path.exists(photo_path):
            os.remove(photo_path)

    flash("Student deleted successfully!")

    return redirect(url_for("admin_students"))


# ---------------- STUDENT LIST ACCESS BLOCK ----------------

@app.route("/students")
@student_required
def students():

    flash("You cannot view other students.")

    return redirect(url_for("dashboard"))


# ---------------- LOGOUT ----------------

@app.route("/logout")
def logout():

    session.clear()

    flash("Logged out successfully.")

    return redirect(url_for("index"))


# ---------------- RUN APPLICATION ----------------

create_tables()

if __name__ == "__main__":
    app.run(debug=True)
