import sqlite3
from flask import Flask
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import Config
from .extensions import db, migrate, login_manager, csrf


# Runs every time SQLite opens a connection:
# WAL lets reads and writes overlap, foreign_keys makes SQLite enforce relationships.
@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_conn, _):
    if isinstance(dbapi_conn, sqlite3.Connection):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # Trust the host's proxy for the real https address and visitor IP
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"  # where to send people who aren't logged in
    csrf.init_app(app)

    from . import models  # noqa: F401  (loads the tables so migrations can see them)
    from . import auth, main, students, attendance, camera
    app.register_blueprint(auth.bp)
    app.register_blueprint(main.bp)
    app.register_blueprint(students.bp)
    app.register_blueprint(attendance.bp)
    app.register_blueprint(camera.bp)

    @app.route("/health")
    def health():
        return {"status": "ok"}

    return app