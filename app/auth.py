from datetime import timedelta

from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user

from .extensions import db
from .models import User, utcnow

bp = Blueprint("auth", __name__)

MAX_FAILED = 5       # wrong passwords allowed in a row
LOCK_MINUTES = 5     # how long the account stays locked afterwards


@bp.before_app_request
def force_password_change():
    """Runs before every request: block users who still need to change their password."""
    allowed = ("auth.change_password", "auth.logout", "static")
    if (
        current_user.is_authenticated
        and current_user.must_change_pw
        and request.endpoint not in allowed
    ):
        return redirect(url_for("auth.change_password"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter(
            (User.email == identifier.lower()) | (User.student_code == identifier)
        ).first()

        # Locked accounts are refused even if the password is right
        if user and user.locked_until and user.locked_until > utcnow():
            flash("Too many failed attempts. Please try again in a few minutes.")
            return render_template("login.html")

        if user and user.is_active and user.check_password(password):
            user.failed_logins = 0
            user.locked_until = None
            db.session.commit()
            login_user(user)
            return redirect(url_for("main.home"))

        if user:
            user.failed_logins += 1
            if user.failed_logins >= MAX_FAILED:
                user.locked_until = utcnow() + timedelta(minutes=LOCK_MINUTES)
                user.failed_logins = 0
            db.session.commit()

        flash("Invalid ID/email or password.")
    return render_template("login.html")


@bp.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        current = request.form.get("current_password", "")
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")

        if not current_user.check_password(current):
            flash("Current password is incorrect.")
        elif len(new) < 8:
            flash("New password must be at least 8 characters.")
        elif new != confirm:
            flash("New passwords do not match.")
        elif new == current or new == current_user.student_code:
            flash("Choose a password different from your ID or old password.")
        else:
            current_user.set_password(new)
            current_user.must_change_pw = False
            db.session.commit()
            flash("Password changed.")
            return redirect(url_for("main.home"))

    return render_template("change_password.html")


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))