# AttendX

A QR-code attendance system for classrooms, built with Flask and SQLite.

## How it works
1. The teacher starts an attendance session.
2. The dashboard shows a QR code that refreshes every 5 seconds.
3. Each QR contains a short-lived token that the server validates.
4. Students scan it, log in, and are marked present once per session.
5. The teacher sees attendance update live and can mark students manually or export a CSV.

## Features
- Role-based access (teacher / student) with hashed passwords
- Forced password change on first login
- Rotating, server-validated QR tokens (12-second lifetime, revoked when a session closes)
- Once-per-session guarantee enforced by a database unique constraint
- Live attendance list (polling every 2 seconds)
- CSV import of students and CSV export of attendance
- Deployed on Render with a persistent disk

## Tech stack
Python, Flask, SQLAlchemy, Flask-Migrate, Flask-Login, SQLite (WAL mode), HTML/CSS/JavaScript, gunicorn

## Run locally
    python -m venv venv
    venv\Scripts\activate
    pip install -r requirements.txt
    flask --app wsgi db upgrade
    python seed.py
    flask --app wsgi run --debug
