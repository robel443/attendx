import csv
import io

from flask import Blueprint, render_template, request, redirect, url_for, flash

from .extensions import db
from .main import role_required
from .models import User, Classroom, Enrollment, AttendanceRecord

bp = Blueprint("students", __name__, url_prefix="/teacher/students")


def get_classroom():
    # For now there is one classroom: the first one in the database
    return Classroom.query.first()


def add_student(classroom, code, name, password=None):
    """Create (or bring back) a student and enroll them. Returns an error message or None."""
    code = (code or "").strip()
    name = (name or "").strip()
    if not code or not name:
        return "ID and name are required."

    existing = User.query.filter_by(student_code=code).first()
    if existing:
        # A student who was removed earlier can be added again
        if existing.role == "student" and not existing.is_active:
            existing.is_active = True
            existing.full_name = name
            existing.set_password(password or code)
            existing.must_change_pw = True
            if not Enrollment.query.filter_by(
                classroom_id=classroom.id, student_id=existing.id
            ).first():
                db.session.add(Enrollment(classroom_id=classroom.id, student_id=existing.id))
            return None
        return f"Student ID {code} already exists."

    student = User(role="student", student_code=code, full_name=name, must_change_pw=True)
    student.set_password(password or code)
    db.session.add(student)
    db.session.flush()
    db.session.add(Enrollment(classroom_id=classroom.id, student_id=student.id))
    return None


@bp.route("/")
@role_required("teacher")
def list_students():
    classroom = get_classroom()
    students = (
        User.query.join(Enrollment, Enrollment.student_id == User.id)
        .filter(Enrollment.classroom_id == classroom.id, User.is_active == True)  # noqa: E712
        .order_by(User.full_name)
        .all()
    )
    return render_template("students.html", students=students)


@bp.route("/add", methods=["POST"])
@role_required("teacher")
def add():
    error = add_student(
        get_classroom(),
        request.form.get("student_code"),
        request.form.get("full_name"),
    )
    if error:
        flash(error)
    else:
        db.session.commit()
        flash("Student added. Their starting password is their student ID.")
    return redirect(url_for("students.list_students"))


@bp.route("/import", methods=["POST"])
@role_required("teacher")
def import_csv():
    file = request.files.get("file")
    if not file or not file.filename.lower().endswith(".csv"):
        flash("Please choose a .csv file.")
        return redirect(url_for("students.list_students"))

    classroom = get_classroom()
    text = file.read().decode("utf-8-sig")  # utf-8-sig handles files saved by Excel
    reader = csv.DictReader(io.StringIO(text))

    added, errors = 0, []
    for line_no, row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): v for k, v in row.items()}
        error = add_student(classroom, row.get("student_id"), row.get("full_name"))
        if error:
            errors.append(f"Row {line_no}: {error}")
        else:
            added += 1

    db.session.commit()
    flash(f"Imported {added} student(s).")
    for e in errors[:10]:
        flash(e)
    return redirect(url_for("students.list_students"))


@bp.route("/<int:student_id>/reset-password", methods=["POST"])
@role_required("teacher")
def reset_password(student_id):
    student = db.session.get(User, student_id)
    if student and student.role == "student":
        student.set_password(student.student_code)
        student.must_change_pw = True
        student.failed_logins = 0
        student.locked_until = None
        db.session.commit()
        flash(f"{student.full_name}'s password was reset to their student ID.")
    return redirect(url_for("students.list_students"))


@bp.route("/<int:student_id>/remove", methods=["POST"])
@role_required("teacher")
def remove(student_id):
    student = db.session.get(User, student_id)
    if student and student.role == "student":
        # We deactivate instead of deleting, so past attendance records stay intact
        student.is_active = False
        db.session.commit()
        flash(f"{student.full_name} was removed.")
    return redirect(url_for("students.list_students"))


@bp.route("/<int:student_id>/delete", methods=["POST"])
@role_required("teacher")
def delete(student_id):
    """Permanently delete one student and everything that belongs to them."""
    student = db.session.get(User, student_id)
    if student and student.role == "student":
        name = student.full_name
        # Children first, then the student
        AttendanceRecord.query.filter_by(student_id=student.id).delete()
        Enrollment.query.filter_by(student_id=student.id).delete()
        db.session.delete(student)
        db.session.commit()
        flash(f"{name} was deleted, along with their attendance records.")
    return redirect(url_for("students.list_students"))


@bp.route("/delete-all", methods=["POST"])
@role_required("teacher")
def delete_all():
    """Permanently delete every student account. The teacher account is never touched."""
    ids = [u.id for u in User.query.filter_by(role="student").all()]
    if ids:
        AttendanceRecord.query.filter(AttendanceRecord.student_id.in_(ids)).delete(synchronize_session=False)
        Enrollment.query.filter(Enrollment.student_id.in_(ids)).delete(synchronize_session=False)
        User.query.filter(User.id.in_(ids)).delete(synchronize_session=False)
        db.session.commit()
    flash(f"Deleted {len(ids)} student(s).")
    return redirect(url_for("students.list_students"))