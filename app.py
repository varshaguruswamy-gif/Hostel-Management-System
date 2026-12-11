from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
from pathlib import Path

app = Flask(__name__)
app.secret_key = "change-this-secret-key"
DB_PATH = Path(__file__).with_name("hostel.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_tables():
    with get_db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS rooms (
            room_no TEXT PRIMARY KEY,
            capacity INTEGER NOT NULL CHECK(capacity > 0)
        );
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT NOT NULL,
            room_no TEXT,
            FOREIGN KEY(room_no) REFERENCES rooms(room_no)
        );
        CREATE TABLE IF NOT EXISTS fees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            amount REAL NOT NULL CHECK(amount > 0),
            status TEXT NOT NULL CHECK(status IN ('Paid', 'Pending')),
            FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS complaints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_name TEXT NOT NULL,
            complaint TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending'
        );
        """)
        if conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO rooms (room_no, capacity) VALUES (?, ?)",
                [("101", 3), ("102", 3), ("103", 2), ("104", 2)]
            )
create_tables()

@app.route("/")
def dashboard():
    with get_db() as conn:
        students = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        rooms = conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
        complaints = conn.execute("SELECT COUNT(*) FROM complaints").fetchone()[0]
        pending_fees = conn.execute("SELECT COUNT(*) FROM fees WHERE status='Pending'").fetchone()[0]
    return render_template("dashboard.html", students=students, rooms=rooms,
                           complaints=complaints, pending_fees=pending_fees)


@app.route("/students", methods=["GET", "POST"])
def students():
    with get_db() as conn:
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip()
            phone = request.form.get("phone", "").strip()
            if name and email and phone:
                conn.execute("INSERT INTO students (name, email, phone) VALUES (?, ?, ?)",
                             (name, email, phone))
                flash("Student registered successfully.")
                return redirect(url_for("students"))
            flash("Please complete all student fields.")
        data = conn.execute("SELECT * FROM students ORDER BY id DESC").fetchall()
    return render_template("students.html", students=data)


@app.route("/resolve_complaint/<int:complaint_id>", methods=["POST"])
def resolve_complaint(complaint_id):
    with get_db() as conn:
        conn.execute(
            "UPDATE complaints SET status = ? WHERE id = ?",
            ("Resolved", complaint_id)
        )
    flash("Complaint marked as resolved.")
    return redirect(url_for("complaints"))


@app.route("/edit_student/<int:id>", methods=["GET", "POST"])
def edit_student(id):
    with get_db() as conn:
        student = conn.execute("SELECT * FROM students WHERE id = ?", (id,)).fetchone()
        if student is None:
            return "Student not found", 404
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip()
            phone = request.form.get("phone", "").strip()
            if not name or not email or not phone:
                flash("Please complete all student fields.")
                return render_template("edit_student.html", student=student)
            conn.execute("UPDATE students SET name = ?, email = ?, phone = ? WHERE id = ?",
                         (name, email, phone, id))
            flash("Student details updated successfully.")
            return redirect(url_for("students"))
    return render_template("edit_student.html", student=student)


@app.route("/delete_student/<int:student_id>", methods=["POST"])
def delete_student(student_id):
    with get_db() as conn:
        conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
    flash("Student record deleted.")
    return redirect(url_for("students"))


@app.route("/rooms", methods=["GET", "POST"])
def rooms():
    if request.method == "POST":
        student_id = request.form.get("student_id", type=int)
        room_no = request.form.get("room_no", "").strip()
        with get_db() as conn:
            student = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
            room = conn.execute("""SELECT rooms.room_no, rooms.capacity,
                (SELECT COUNT(*) FROM students WHERE room_no = rooms.room_no) AS occupied
                FROM rooms WHERE room_no = ?""", (room_no,)).fetchone()
            if not student or not room:
                flash("Select a valid student and room.")
            elif student["room_no"]:
                flash("This student already has a room allocated.")
            elif room["occupied"] >= room["capacity"]:
                flash("This room is full.")
            else:
                conn.execute("UPDATE students SET room_no = ? WHERE id = ?", (room_no, student_id))
                flash(f"Room {room_no} allocated successfully.")
        return redirect(url_for("rooms"))
    with get_db() as conn:
        room_data = conn.execute("""SELECT rooms.room_no, rooms.capacity,
            COUNT(students.id) AS occupied FROM rooms LEFT JOIN students
            ON rooms.room_no = students.room_no GROUP BY rooms.room_no ORDER BY rooms.room_no""").fetchall()
        student_data = conn.execute("SELECT id, name FROM students WHERE room_no IS NULL ORDER BY name").fetchall()
    return render_template("rooms.html", rooms=room_data, students=student_data)


@app.route("/fees", methods=["GET", "POST"])
def fees():
    with get_db() as conn:
        if request.method == "POST":
            student_id = request.form.get("student_id", type=int)
            amount = request.form.get("amount", type=float)
            status = request.form.get("status", "Pending")
            student = conn.execute("SELECT id FROM students WHERE id = ?", (student_id,)).fetchone()
            if student and amount and amount > 0 and status in ("Paid", "Pending"):
                conn.execute("INSERT INTO fees (student_id, amount, status) VALUES (?, ?, ?)",
                             (student_id, amount, status))
                flash("Fee record saved.")
                return redirect(url_for("fees"))
            flash("Enter a valid student and fee amount.")
        data = conn.execute("""SELECT fees.*, students.name FROM fees
            JOIN students ON fees.student_id = students.id ORDER BY fees.id DESC""").fetchall()
        student_list = conn.execute("SELECT id, name FROM students ORDER BY name").fetchall()
    return render_template("fees.html", fees=data, students=student_list)


@app.route("/complaints", methods=["GET", "POST"])
def complaints():
    with get_db() as conn:
        if request.method == "POST":
            name = request.form.get("student_name", "").strip()
            complaint = request.form.get("complaint", "").strip()
            if name and complaint:
                conn.execute("INSERT INTO complaints (student_name, complaint) VALUES (?, ?)",
                             (name, complaint))
                flash("Complaint submitted.")
                return redirect(url_for("complaints"))
            flash("Enter the student name and complaint.")
        data = conn.execute("SELECT * FROM complaints ORDER BY id DESC").fetchall()
    return render_template("complaints.html", complaints=data)


if __name__ == "__main__":
    create_tables()
    app.run(debug=True)
