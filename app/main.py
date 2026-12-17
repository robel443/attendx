from functools import wraps

from flask import (Blueprint, render_template, redirect, url_for, abort,
                   session as flask_session)
from flask_login import login_required, current_user

from .models import Classroom, AttendanceSession

bp = Blueprint("main", __name__)


def role_required(role):
    """Only allow users with this role; everyone else gets a 403 error."""
    def decorator(f):
        @wraps(f)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.role != role:
                abort(403)
            return f(*args, **kwargs)
        return wrapper
    return decorator


@bp.route("/")
@login_required
def home():
    if current_user.role == "teacher":
        return redirect(url_for("main.teacher_dashboard"))
    if flask_session.get("pending_session_id"):
        return redirect(url_for("attendance.checkin"))
    return redirect(url_for("main.student_home"))


@bp.route("/teacher")
@role_required("teacher")
def teacher_dashboard():
    classroom = Classroom.query.first()
    active = AttendanceSession.query.filter_by(
        classroom_id=classroom.id, status="active"
    ).first()
    recent = (
        AttendanceSession.query.filter_by(classroom_id=classroom.id, status="closed")
        .order_by(AttendanceSession.started_at.desc())
        .limit(5)
        .all()
    )
    return render_template("teacher_dashboard.html", active=active, recent=recent)


@bp.route("/student")
@role_required("student")
def student_home():
    return render_template("student_home.html")