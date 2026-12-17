from getpass import getpass

from app import create_app
from app.extensions import db
from app.models import User

app = create_app()

with app.app_context():
    teacher = User.query.filter_by(role="teacher").first()

    if not teacher:
        print("No teacher found. Run seed.py instead.")
        raise SystemExit

    print(f"Teacher found: {teacher.full_name} ({teacher.email})")
    new_email = input("New email (press Enter to keep the same): ").strip().lower()
    new_password = getpass("New password (typing is hidden): ")

    if new_email:
        teacher.email = new_email
    teacher.set_password(new_password)
    db.session.commit()
    print("Done. You can log in now.")