import secrets
from datetime import timedelta

from .extensions import db
from .models import QRToken, AttendanceSession, utcnow

# The QR changes every 5 seconds, but a token stays valid a bit longer
# so students have time to focus the camera and load the page.
TOKEN_LIFETIME_SECONDS = 12


def issue_token(session_id):
    """Create a new short-lived token for a session."""
    now = utcnow()

    # Tidy up: delete tokens that expired more than a minute ago
    QRToken.query.filter(
        QRToken.session_id == session_id,
        QRToken.expires_at < now - timedelta(minutes=1),
    ).delete()

    token = QRToken(
        session_id=session_id,
        token=secrets.token_urlsafe(16),
        issued_at=now,
        expires_at=now + timedelta(seconds=TOKEN_LIFETIME_SECONDS),
    )
    db.session.add(token)
    db.session.commit()
    return token


def validate_token(value):
    """Return the active AttendanceSession this token belongs to, or None."""
    token = QRToken.query.filter_by(token=value).first()
    if not token or token.expires_at < utcnow():
        return None

    session = db.session.get(AttendanceSession, token.session_id)
    if not session or session.status != "active":
        return None
    return session