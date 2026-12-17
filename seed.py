from getpass import getpass

from app import create_app
from app.extensions import db
from app.models import User, Classroom

app = create_app()

with app.app_context():
    if User.query.filter_by(role="teacher").first():
        print("A teacher already exists. Nothing to do.")
        raise SystemExit

    name = input("Teacher full name: ").strip()
    email = input("Teacher email: ").strip().lower()
    password = getpass("Password (typing is hidden): ")

    teacher = User(role="teacher", full_name=name, email=email, must_change_pw=False)
    teacher.set_password(password)
    db.session.add(teacher)
    db.session.flush()  # gives the teacher an id

    db.session.add(Classroom(name="My Classroom", teacher_id=teacher.id))
    db.session.commit()
    print("Teacher and classroom created.")