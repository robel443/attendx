from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from .extensions import db, login_manager


def utcnow():
    # Current time in UTC (stored without timezone info, so everything is consistent)
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(UserMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = (
        db.CheckConstraint("role IN ('teacher','student')", name="ck_user_role"),
    )

    id = db.Column(db.Integer, primary_key=True)
    role = db.Column(db.String(10), nullable=False)
    student_code = db.Column(db.String(30), unique=True)  # empty for teachers
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    must_change_pw = db.Column(db.Boolean, default=True, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    # login lockout
    failed_logins = db.Column(db.Integer, default=0, server_default="0", nullable=False)
    locked_until = db.Column(db.DateTime)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class Classroom(db.Model):
    __tablename__ = "classrooms"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class Enrollment(db.Model):
    __tablename__ = "enrollments"
    __table_args__ = (
        db.UniqueConstraint("classroom_id", "student_id", name="uq_enrollment"),
    )

    id = db.Column(db.Integer, primary_key=True)
    classroom_id = db.Column(db.Integer, db.ForeignKey("classrooms.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)


class AttendanceSession(db.Model):
    __tablename__ = "attendance_sessions"
    __table_args__ = (
        db.CheckConstraint("status IN ('active','closed')", name="ck_session_status"),
        # Only one 'active' session per classroom at a time
        db.Index(
            "one_active_per_class",
            "classroom_id",
            unique=True,
            sqlite_where=db.text("status = 'active'"),
            postgresql_where=db.text("status = 'active'"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    classroom_id = db.Column(db.Integer, db.ForeignKey("classrooms.id"), nullable=False)
    title = db.Column(db.String(120))
    status = db.Column(db.String(10), default="active", nullable=False)
    started_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    ended_at = db.Column(db.DateTime)
    # NEW: minutes after the start when students count as late (empty = no late marking)
    grace_minutes = db.Column(db.Integer)


class QRToken(db.Model):
    __tablename__ = "qr_tokens"
    __table_args__ = (
        db.Index("idx_tokens_session_expiry", "session_id", "expires_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("attendance_sessions.id"), nullable=False)
    token = db.Column(db.String(64), unique=True, nullable=False)
    issued_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)


class AttendanceRecord(db.Model):
    __tablename__ = "attendance_records"
    __table_args__ = (
        db.CheckConstraint("method IN ('qr','manual')", name="ck_record_method"),
        # The once-per-session guarantee
        db.UniqueConstraint("session_id", "student_id", name="uq_session_student"),
    )

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("attendance_sessions.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    marked_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    method = db.Column(db.String(10), default="qr", nullable=False)
    # NEW: 'present' (on time) or 'late'. Older records count as present.
    status = db.Column(db.String(10), default="present", server_default="present", nullable=False)
    ip_address = db.Column(db.String(45))
    user_agent = db.Column(db.String(255))