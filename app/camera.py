from flask import Blueprint, render_template

from .main import role_required

bp = Blueprint("camera", __name__)


@bp.route("/scan")
@role_required("student")
def scan_page():
    return render_template("scan.html")