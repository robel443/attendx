import csv
import io
import time
from datetime import timedelta

from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, jsonify, abort, Response, session as flask_session)
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from .extensions import db
from .main import role_required
from .models import (User, Classroom, AttendanceSession, AttendanceRecord,
                     Enrollment, QRToken, utcnow)
from .tokens import issue_token, validate_token

bp = Blueprint("attendance", __name__)

PENDING_SECONDS = 120  # how long a scan waits while the student logs in


def get_classroom():
    return Classroom.query.first()


def get_session_or_404(session_id):
    sess = db.session.get(AttendanceSession, session_id)
    if not sess or sess.classroom_id != get_classroom().id:
        abort(404)
    return sess


def enrolled_students(classroom_id):
    return (
        User.query.join(Enrollment, Enrollment.student_id == User.id)
        .filter(Enrollment.classroom_id == classroom_id,
                User.is_active == True)  # noqa: E712
        .order_by(User.full_name)
        .all()
    )


# ---------- Teacher side ----------

@bp.route("/teacher/sessions/start", methods=["POST"])
@role_required("teacher")
def start():
    classroom = get_classroom()
    active = AttendanceSession.query.filter_by(
        classroom_id=classroom.id, status="active"
    ).first()
    if active:
        flash("A session is already running.")
        return redirect(url_for("attendance.view", session_id=active.id))

    title = request.form.get("title", "").strip() or "Attendance"
    raw = (request.form.get("grace_minutes") or "").strip()
    grace = int(raw) if raw.isdigit() and 1 <= int(raw) <= 240 else None

    sess = AttendanceSession(classroom_id=classroom.id, title=title, grace_minutes=grace)
    db.session.add(sess)
    db.session.commit()
    return redirect(url_for("attendance.view", session_id=sess.id))


@bp.route("/teacher/sessions/<int:session_id>")
@role_required("teacher")
def view(session_id):
    sess = get_session_or_404(session_id)
    return render_template("session.html", sess=sess)


@bp.route("/teacher/sessions/<int:session_id>/close", methods=["POST"])
@role_required("teacher")
def close(session_id):
    sess = get_session_or_404(session_id)
    if sess.status == "active":
        sess.status = "closed"
        sess.ended_at = utcnow()
        # Delete its tokens so no old QR code can work anymore
        QRToken.query.filter_by(session_id=sess.id).delete()
        db.session.commit()
        flash("Session closed.")
    return redirect(url_for("main.teacher_dashboard"))


@bp.route("/teacher/sessions/<int:session_id>/delete", methods=["POST"])
@role_required("teacher")
def delete(session_id):
    """Permanently remove a session with its attendance records and tokens."""
    sess = get_session_or_404(session_id)
    # Children first, then the session itself
    AttendanceRecord.query.filter_by(session_id=sess.id).delete()
    QRToken.query.filter_by(session_id=sess.id).delete()
    db.session.delete(sess)
    db.session.commit()
    flash("Session deleted.")
    return redirect(url_for("main.teacher_dashboard"))


@bp.route("/teacher/sessions/<int:session_id>/export.csv")
@role_required("teacher")
def export_csv(session_id):
    """Download the attendance list as a CSV file."""
    sess = get_session_or_404(session_id)
    records = {
        r.student_id: r
        for r in AttendanceRecord.query.filter_by(session_id=sess.id).all()
    }

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["student_id", "full_name", "status", "marked_at_utc", "method"])
    for s in enrolled_students(sess.classroom_id):
        rec = records.get(s.id)
        if rec:
            status = "late" if rec.status == "late" else "present"
        else:
            status = "absent"
        writer.writerow([
            s.student_code,
            s.full_name,
            status,
            rec.marked_at.strftime("%Y-%m-%d %H:%M:%S") if rec else "",
            rec.method if rec else "",
        ])

    # utf-8-sig lets Excel show non-English names correctly
    data = out.getvalue().encode("utf-8-sig")
    return Response(
        data,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=attendance_{sess.id}.csv"},
    )


@bp.route("/api/sessions/<int:session_id>/qr")
@role_required("teacher")
def qr(session_id):
    """Called by the dashboard every 5 seconds to get a fresh QR link."""
    sess = get_session_or_404(session_id)
    if sess.status != "active":
        return jsonify({"error": "closed"}), 409

    token = issue_token(sess.id)
    url = request.host_url.rstrip("/") + "/s/" + token.token
    return jsonify({"url": url})


@bp.route("/api/sessions/<int:session_id>/attendance")
@role_required("teacher")
def attendance_feed(session_id):
    """Called every 2 seconds: the full class list with present/late/absent."""
    sess = get_session_or_404(session_id)

    students = enrolled_students(sess.classroom_id)
    records = {
        r.student_id: r
        for r in AttendanceRecord.query.filter_by(session_id=sess.id).all()
    }

    rows = []
    for s in students:
        rec = records.get(s.id)
        rows.append({
            "id": s.id,
            "code": s.student_code,
            "name": s.full_name,
            "present": rec is not None,   # checked in, on time or late
            "late": bool(rec and rec.status == "late"),
            "method": rec.method if rec else None,
            # "Z" tells the browser this is UTC, so it shows the viewer's local time
            "marked_at": rec.marked_at.isoformat() + "Z" if rec else None,
        })

    return jsonify({
        "status": sess.status,
        "present": sum(1 for r in rows if r["present"]),
        "late": sum(1 for r in rows if r["late"]),
        "total": len(rows),
        "students": rows,
    })


@bp.route("/api/sessions/<int:session_id>/manual", methods=["POST"])
@role_required("teacher")
def manual(session_id):
    """Teacher marks or unmarks one student by hand."""
    sess = get_session_or_404(session_id)
    data = request.get_json(silent=True) or {}
    student_id = data.get("student_id")
    action = data.get("action")

    enrolled = Enrollment.query.filter_by(
        classroom_id=sess.classroom_id, student_id=student_id
    ).first()
    if not enrolled or action not in ("mark", "unmark"):
        return jsonify({"error": "bad request"}), 400

    if action == "mark":
        db.session.add(AttendanceRecord(
            session_id=sess.id, student_id=student_id, method="manual", status="present"
        ))
        try:
            db.session.commit()
        except IntegrityError:  # already marked, nothing to do
            db.session.rollback()
    else:
        AttendanceRecord.query.filter_by(
            session_id=sess.id, student_id=student_id
        ).delete()
        db.session.commit()

    return jsonify({"ok": True})


# ---------- Student side ----------

def mark_attendance(sess, student):
    """Returns 'ok', 'late', 'already', or 'not_enrolled'."""
    enrolled = Enrollment.query.filter_by(
        classroom_id=sess.classroom_id, student_id=student.id
    ).first()
    if not enrolled or not student.is_active:
        return "not_enrolled"

    # Late if the session has a grace period and it has passed
    status = "present"
    if sess.grace_minutes is not None:
        if utcnow() > sess.started_at + timedelta(minutes=sess.grace_minutes):
            status = "late"

    # On Render/Vercel, the real IP arrives in the X-Forwarded-For header
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "")
    ip = ip.split(",")[0].strip()

    db.session.add(AttendanceRecord(
        session_id=sess.id,
        student_id=student.id,
        method="qr",
        status=status,
        ip_address=ip[:45],
        user_agent=(request.headers.get("User-Agent") or "")[:255],
    ))
    try:
        db.session.commit()
    except IntegrityError:  # the database says this student already checked in
        db.session.rollback()
        return "already"
    return "late" if status == "late" else "ok"


def finish(sess):
    result = mark_attendance(sess, current_user)
    return render_template("scan_result.html", status=result, sess=sess)


@bp.route("/s/<token>")
def scan(token):
    sess = validate_token(token)
    if not sess:
        return render_template("scan_result.html", status="expired")

    if not current_user.is_authenticated:
        # Remember the session (not the token) and go log in
        flask_session["pending_session_id"] = sess.id
        flask_session["pending_at"] = int(time.time())
        return redirect(url_for("auth.login"))

    if current_user.role != "student":
        return render_template("scan_result.html", status="not_student")

    return finish(sess)


@bp.route("/checkin")
@role_required("student")
def checkin():
    """After login: finish the check-in that was waiting."""
    sid = flask_session.pop("pending_session_id", None)
    started = flask_session.pop("pending_at", 0)
    if not sid:
        return redirect(url_for("main.student_home"))

    if time.time() - started > PENDING_SECONDS:
        return render_template("scan_result.html", status="timeout")

    sess = db.session.get(AttendanceSession, sid)
    if not sess or sess.status != "active":
        return render_template("scan_result.html", status="closed")
    return finish(sess)