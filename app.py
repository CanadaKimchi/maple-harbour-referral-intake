"""Local hospital intake and patient status views for fictional referrals."""

import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path

from flask import (
    Flask, abort, flash, g, jsonify, redirect, render_template, request, send_file,
    session, url_for,
)
from werkzeug.exceptions import SecurityError
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

import store
from referral_checks import CHART, MAX_PDF_BYTES, evaluate, read_pdf


ROOT = Path(__file__).resolve().parent
PATIENTS = {
    "avery": {"name": "Avery Example", "chart_id": "DEMO-MH-0107"},
    "riley": {"name": "Riley Example", "chart_id": "DEMO-MH-0108"},
}
ACCOUNTS = {
    "intake": {"name": "Intake Coordinator", "role": "staff"},
    **{username: {"name": patient["name"], "role": "patient"} for username, patient in PATIENTS.items()},
}
FIXTURES = {
    "complete": ("01-complete-referral.pdf", "Complete referral · Avery", "avery"),
    "missing": ("02-referral-missing-ecg.pdf", "Missing ECG · Avery", "avery"),
    "unreadable": ("03-referral-unreadable-attachment.pdf", "Unreadable attachment · Riley", "riley"),
    "followup": ("04-ecg-follow-up.pdf", "Follow-up ECG · Avery", "avery"),
}
STATUSES = {
    "received": ("Received", "The specialist clinic has your referral and will check your paperwork."),
    "waiting": ("Waiting for information", "The specialist clinic has asked your referring clinic for more information. Your next update will appear here."),
    "ready": ("Ready for specialist review", "Your paperwork is complete. The specialist team will review your referral next."),
}


def fixture_options(keys):
    return [{"key": key, "label": FIXTURES[key][1]} for key in keys]


def fixture_content(key):
    name, _, _ = FIXTURES[key]
    return name, (ROOT / "fixtures" / name).read_bytes()


def display_time(value):
    date = datetime.fromisoformat(value).astimezone(timezone.utc)
    return date.strftime("%b %d, %Y · %H:%M UTC")


def projection(row):
    label, message = STATUSES[row["status"]]
    return {
        "reference": row["reference"], "status": row["status"], "status_label": label,
        "message": message, "updated_at": row["updated_at"],
    }


def require_role(role):
    if g.account is None:
        return redirect(url_for("login"))
    if g.account["role"] != role:
        abort(403)
    return None


def validated_pdf(patient, *, attachment=False):
    file = request.files.get("pdf")
    fixture_id = request.form.get("fixture", "")
    if bool(file) == bool(fixture_id):
        raise ValueError("Choose one sample or upload one synthetic PDF.")
    if fixture_id:
        fixture = FIXTURES.get(fixture_id)
        if fixture is None or fixture[2] != patient or (not attachment and fixture_id == "followup"):
            raise ValueError("Choose a sample for the assigned patient and this intake step.")
        name, data = fixture_content(fixture_id)
    else:
        name = secure_filename(file.filename) or "synthetic-referral.pdf"
        data = file.stream.read(MAX_PDF_BYTES + 1)

    pages = read_pdf(data)
    expected = PATIENTS[patient]["chart_id"].casefold()
    chart_ids = {chart.casefold() for page in pages for chart in CHART.findall(page["text"])}
    synthetic = any("SYNTHETIC DATA / DEMO ONLY" in page["text"] for page in pages)
    if not synthetic or chart_ids != {expected}:
        raise ValueError("Use a labeled synthetic PDF for the assigned demo chart ID.")
    if not attachment and not any("Outpatient referral" in page["text"].splitlines() for page in pages):
        raise ValueError("The first upload must include the outpatient referral form.")
    return name, data, pages


def reviewed_record(db, reference):
    row = store.referral_record(db, reference)
    if row is None:
        abort(404)
    documents = store.referral_documents(db, reference)
    patient = PATIENTS[row["patient"]]
    checklist = evaluate(documents, patient["chart_id"])
    return dict(row, patient_name=patient["name"], chart_id=patient["chart_id"]), documents, checklist


def current_version(row):
    # Compare inside the transaction so a stale tab cannot overwrite a later review.
    if str(row["version"]) != request.form.get("version"):
        raise ValueError("This referral changed. Review the latest record and try again.")
    if row["status"] == "ready":
        raise ValueError("This packet has already been marked ready for specialist review.")


def draft_for(row, checklist):
    missing = [item for item in checklist if item["state"] == "missing"]
    if not missing:
        return ""
    items = [f"- {item['label']}" for item in missing]
    return (
        f"Hello,\n\nFor referral {row['reference']}, please provide the following so intake can finish reviewing the packet:\n\n"
        + "\n".join(items) + "\n\nThank you,\nMaple Harbour Hospital Intake"
    )


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("REFERRAL_SECRET_KEY") or secrets.token_hex(32),
        DATABASE=os.environ.get("REFERRAL_DATABASE") or str(ROOT / "instance" / "referrals.sqlite3"),
        TRUSTED_HOSTS=["localhost", "127.0.0.1"],
        MAX_CONTENT_LENGTH=MAX_PDF_BYTES + 64 * 1024,
        SESSION_COOKIE_NAME="maple_referral_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )
    if test_config:
        app.config.update(test_config)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    app.teardown_appcontext(store.close)
    app.add_template_filter(display_time, "datetime")
    password_hashes = {
        username: generate_password_hash(f"maple-{kind}-demo")
        for username, kind in (("intake", "staff"), ("avery", "avery"), ("riley", "riley"))
    }

    with app.app_context():
        samples = []
        for key in ("missing", "unreadable"):
            name, data = fixture_content(key)
            samples.append((FIXTURES[key][2], name, data, read_pdf(data)))
        store.initialize(samples)

    @app.before_request
    def load_account():
        # The documented demo logins are shared, so allow only local connections.
        if request.remote_addr not in {"127.0.0.1", "::1", "::ffff:127.0.0.1"}:
            return "Open this demo on the computer running it.", 403
        username = session.get("account")
        g.account = dict(ACCOUNTS[username], username=username) if username in ACCOUNTS else None
        if request.method == "POST":
            supplied = request.form.get("csrf", "")
            token = session.get("csrf")
            if not token or not secrets.compare_digest(supplied.encode(), token.encode()):
                abort(400, "This form has expired. Reload the page and try again.")

    @app.context_processor
    def view_context():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return {"account": g.account, "csrf": session["csrf"],
                "statuses": {key: value[0] for key, value in STATUSES.items()}}

    @app.after_request
    def protect_response(response):
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        return response

    @app.route("/", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            username = request.form.get("username", "").strip().lower()
            password = request.form.get("password", "")
            if (username not in password_hashes or len(password) > 128
                    or not check_password_hash(password_hashes[username], password)):
                return render_template("login.html", error="Check your demo username and password."), 401
            session.clear()
            session["account"] = username
            session.permanent = True
            return redirect(url_for("queue" if ACCOUNTS[username]["role"] == "staff" else "patient_home"))
        if g.account:
            return redirect(url_for("queue" if g.account["role"] == "staff" else "patient_home"))
        return render_template("login.html", error=None)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/help")
    def help_page():
        return render_template("help.html")

    @app.get("/hospital")
    def queue():
        denied = require_role("staff")
        if denied:
            return denied
        query = request.args.get("q", "").strip()[:100]
        status = request.args.get("status", "")
        if status not in STATUSES:
            status = ""
        rows = [dict(row, patient_name=PATIENTS[row["patient"]]["name"])
                for row in store.list_referrals(store.connect())]
        counts = {code: sum(row["status"] == code for row in rows) for code in STATUSES}
        counts["total"] = len(rows)
        rows = [row for row in rows
                if (not status or row["status"] == status)
                and query.casefold() in f"{row['reference']} {row['patient_name']}".casefold()]
        return render_template(
            "queue.html", referrals=rows, counts=counts, query=query, status=status,
            patients=[dict(patient, username=key) for key, patient in PATIENTS.items()],
            fixtures=fixture_options(("complete", "missing", "unreadable")),
        )

    @app.post("/hospital/referrals")
    def new_referral():
        denied = require_role("staff")
        if denied:
            return denied
        patient = request.form.get("patient", "")
        try:
            if patient not in PATIENTS:
                raise ValueError("Choose the patient to assign this referral to.")
            name, content, pages = validated_pdf(patient)
            db = store.connect()
            with db:
                reference = store.add_referral(db, patient, name, content, pages)
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("queue"))
        flash("Referral added to the intake queue.", "success")
        return redirect(url_for("detail", reference=reference))

    @app.get("/hospital/referrals/<reference>")
    def detail(reference):
        denied = require_role("staff")
        if denied:
            return denied
        db = store.connect()
        referral, documents, checklist = reviewed_record(db, reference)
        events = db.execute(
            "SELECT title, note, created_at FROM events WHERE reference = ? ORDER BY id DESC", (reference,),
        ).fetchall()
        draft = draft_for(referral, checklist) if referral["status"] == "received" else ""
        return render_template(
            "detail.html", referral=referral, documents=documents, checklist=checklist, events=events,
            draft=draft, can_ready=referral["status"] != "ready" and all(item["state"] == "present" for item in checklist),
            fixtures=fixture_options(key for key in FIXTURES if key == "followup" and FIXTURES[key][2] == referral["patient"]),
        )

    @app.get("/hospital/referrals/<reference>/documents/<int:document_id>")
    def document(reference, document_id):
        denied = require_role("staff")
        if denied:
            return denied
        row = store.connect().execute(
            "SELECT name, content FROM documents WHERE id = ? AND reference = ?", (document_id, reference),
        ).fetchone()
        if row is None:
            abort(404)
        return send_file(BytesIO(row["content"]), mimetype="application/pdf",
                         as_attachment=True, download_name=row["name"], max_age=0)

    @app.post("/hospital/referrals/<reference>/attachment")
    def attach(reference):
        denied = require_role("staff")
        if denied:
            return denied
        db = store.connect()
        row = store.referral_record(db, reference)
        if row is None:
            abort(404)
        try:
            name, content, pages = validated_pdf(row["patient"], attachment=True)
            with db:
                db.execute("BEGIN IMMEDIATE")
                row = store.referral_record(db, reference)
                current_version(row)
                at = store.timestamp()
                store.add_document(db, reference, name, content, pages, at)
                # Patient dates represent status changes, so attaching a report only updates staff history.
                db.execute("UPDATE referrals SET version = version + 1 WHERE reference = ?", (reference,))
                store.add_event(db, reference, "Follow-up document added", at, name)
            flash("Follow-up added. Review the updated checklist before changing the status.", "success")
        except ValueError as error:
            flash(str(error), "error")
        return redirect(url_for("detail", reference=reference))

    def change_status(reference, target):
        denied = require_role("staff")
        if denied:
            return denied
        db = store.connect()
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                row, _, checklist = reviewed_record(db, reference)
                current_version(row)
                message = ""
                if target == "waiting":
                    if row["status"] != "received" or not draft_for(row, checklist):
                        raise ValueError("Record a request after confirming a missing item on a received referral.")
                    message = request.form.get("message", "").strip()
                    if not 1 <= len(message) <= 4000:
                        raise ValueError("Enter a request of up to 4,000 characters.")
                    event = "Information request recorded as sent"
                else:
                    if not all(item["state"] == "present" for item in checklist):
                        raise ValueError("Complete and verify the referral checklist first.")
                    event = "Ready for specialist review"
                at = store.timestamp()
                db.execute(
                    "UPDATE referrals SET status = ?, updated_at = ?, version = version + 1 WHERE reference = ?",
                    (target, at, reference),
                )
                store.add_event(db, reference, event, at, message)
            flash("Patient status updated.", "success")
        except ValueError as error:
            flash(str(error), "error")
        return redirect(url_for("detail", reference=reference))

    @app.post("/hospital/referrals/<reference>/request")
    def record_request(reference):
        return change_status(reference, "waiting")

    @app.post("/hospital/referrals/<reference>/ready")
    def mark_ready(reference):
        return change_status(reference, "ready")

    def owned_referral(reference):
        rows = store.patient_records(store.connect(), g.account["username"], reference)
        if not rows:
            abort(404)
        return projection(rows[0])

    @app.get("/patient")
    def patient_home():
        denied = require_role("patient")
        if denied:
            return denied
        reference = request.args.get("reference", "").strip().upper()
        if reference:
            if not re.fullmatch(r"MH-[0-9A-F]{12}", reference):
                abort(404)
            owned_referral(reference)
            return redirect(url_for("patient_detail", reference=reference))
        referrals = store.patient_records(store.connect(), g.account["username"])
        return render_template("patient_home.html", referrals=[projection(row) for row in referrals])

    @app.get("/patient/referrals/<reference>")
    def patient_detail(reference):
        denied = require_role("patient")
        if denied:
            return denied
        return render_template("patient_detail.html", referral=owned_referral(reference))

    @app.get("/api/patient/referrals/<reference>")
    def patient_status(reference):
        if g.account is None:
            return jsonify(error="Sign in to check a referral."), 401
        require_role("patient")
        return jsonify(owned_referral(reference))

    @app.errorhandler(SecurityError)
    def untrusted_host(_error):
        return "Use localhost or 127.0.0.1 to open this demo.", 400

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def request_error(error):
        messages = {400: "That request could not be processed.", 403: "This page is unavailable for this account.",
                    404: "That referral or page could not be found.", 413: "Choose a PDF file of 10 MB or less."}
        message = error.description if error.code == 400 else messages[error.code]
        if request.path.startswith("/api/"):
            return jsonify(error=message), error.code
        return render_template("error.html", code=error.code, message=message), error.code

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", "5050")))
