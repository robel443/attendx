from functools import wraps

from flask import (Blueprint, render_template, redirect, url_for, abort,
                   session as flask_session)
from flask_login import login_required, current_user
from sqlalchemy import func

from .extensions import db
from .models import (User, Classroom, Enrollment, AttendanceSession,
                     AttendanceRecord)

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

    sessions = (
        AttendanceSession.query.filter_by(classroom_id=classroom.id)
        .order_by(AttendanceSession.started_at.desc())
        .limit(50)
        .all()
    )

    # How many students were marked present in each session
    counts = {}
    ids = [s.id for s in sessions]
    if ids:
        rows = (
            db.session.query(AttendanceRecord.session_id, func.count(AttendanceRecord.id))
            .filter(AttendanceRecord.session_id.in_(ids))
            .group_by(AttendanceRecord.session_id)
            .all()
        )
        counts = {sid: n for sid, n in rows}

    student_total = (
        User.query.join(Enrollment, Enrollment.student_id == User.id)
        .filter(Enrollment.classroom_id == classroom.id,
                User.is_active == True)  # noqa: E712
        .count()
    )

    return render_template(
        "teacher_dashboard.html",
        active=active,
        sessions=sessions,
        counts=counts,
        student_total=student_total,
    )


@bp.route("/student")
@role_required("student")
def student_home():
    return render_template("student_home.html")