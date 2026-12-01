
from flask import (
    Flask, render_template, request,
    redirect, url_for, flash
)

import pandas as pd
from database import init_db, get_connection

app = Flask(__name__)
app.secret_key = "grievance-ai-secret-key"
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

init_db()


# HOME
@app.route("/")
def home():
    return redirect(url_for("citizen"))


# CITIZEN PORTAL
@app.route("/citizen", methods=["GET", "POST"])
def citizen():

    if request.method == "POST":

        problem = request.form.get("problem", "").strip()
        state = request.form.get("state", "").strip()
        district = request.form.get("district", "").strip()
        department = request.form.get("department", "").strip()

        if not all([problem, state, district, department]):
            flash("Please fill all fields.")
            return redirect(url_for("citizen"))

        conn = get_connection()

        conn.execute("""
            INSERT INTO complaints
            (problem, state, district, department)
            VALUES (?, ?, ?, ?)
        """, (problem, state, district, department))

        conn.commit()
        conn.close()

        flash("Complaint submitted successfully!")

        return redirect(url_for("citizen"))

    return render_template("citizen.html")


# OFFICER DASHBOARD
@app.route("/officer")
def officer():

    conn = get_connection()

    complaints = conn.execute("""
        SELECT * FROM complaints
        ORDER BY created_at DESC
    """).fetchall()

    total = conn.execute(
        "SELECT COUNT(*) FROM complaints"
    ).fetchone()[0]

    pending = conn.execute(
        "SELECT COUNT(*) FROM complaints WHERE status='Pending'"
    ).fetchone()[0]

    solved = conn.execute(
        "SELECT COUNT(*) FROM complaints WHERE status='Solved'"
    ).fetchone()[0]

    conn.close()

    return render_template(
        "officer.html",
        complaints=complaints,
        total=total,
        pending=pending,
        solved=solved
    )


# CSV UPLOAD
@app.route("/upload-csv", methods=["POST"])
def upload_csv():

    file = request.files.get("csv_file")

    if not file or not file.filename:
        flash("Please select a CSV file.")
        return redirect(url_for("officer"))

    if not file.filename.lower().endswith(".csv"):
        flash("Only CSV files are allowed.")
        return redirect(url_for("officer"))

    try:

        df = pd.read_csv(file, dtype=str, encoding="utf-8-sig")

        required = [
            "problem",
            "state",
            "district",
            "department"
        ]

        missing = [
            col for col in required
            if col not in df.columns
        ]

        if missing:
            flash("Missing columns: " + ", ".join(missing))
            return redirect(url_for("officer"))

        if df.empty or len(df) > 50000:
            flash("CSV must contain 1 to 50000 complaints.")
            return redirect(url_for("officer"))

        df = df.fillna("")

        for col in required:
            df[col] = df[col].str.strip()

        if (df[required] == "").any().any():
            flash("Some rows have empty required fields.")
            return redirect(url_for("officer"))

        if "status" not in df.columns:
            df["status"] = "Pending"

        df["status"] = df["status"].str.strip().str.title()

        if not df["status"].isin(["Pending", "Solved"]).all():
            flash("Status must be Pending or Solved.")
            return redirect(url_for("officer"))

        records = df[
            required + ["status"]
        ].to_dict("records")

        conn = get_connection()

        conn.executemany("""
            INSERT INTO complaints
            (problem, state, district, department, status)
            VALUES (
                :problem,
                :state,
                :district,
                :department,
                :status
            )
        """, records)

        conn.commit()
        conn.close()

        flash(f"{len(records)} complaints uploaded successfully!")

    except Exception as e:
        flash(f"CSV upload failed: {str(e)}")

    return redirect(url_for("officer"))


# FILTER COMPLAINTS
@app.route("/filter")
def filter_complaints():

    state = request.args.get("state", "").strip()
    district = request.args.get("district", "").strip()
    department = request.args.get("department", "").strip()
    status = request.args.get("status", "").strip()

    query = "SELECT * FROM complaints WHERE 1=1"
    params = []

    for column, value in [
        ("state", state),
        ("district", district),
        ("department", department),
        ("status", status)
    ]:

        if value:
            if column == "status" and value not in ["Pending", "Solved"]:
                continue

            query += f" AND {column}=?"
            params.append(value)

    query += " ORDER BY created_at DESC"

    conn = get_connection()

    complaints = conn.execute(
        query, params
    ).fetchall()

    total = len(complaints)
    pending = sum(c["status"] == "Pending" for c in complaints)
    solved = sum(c["status"] == "Solved" for c in complaints)

    conn.close()

    return render_template(
        "officer.html",
        complaints=complaints,
        total=total,
        pending=pending,
        solved=solved
    )


# UPDATE COMPLAINT
@app.route("/update/<int:complaint_id>", methods=["POST"])
def update_complaint(complaint_id):

    status = request.form.get("status")
    note = request.form.get("officer_note", "").strip()

    if status not in ["Pending", "Solved"]:
        flash("Invalid status.")
        return redirect(url_for("officer"))

    conn = get_connection()

    conn.execute("""
        UPDATE complaints
        SET status=?,
            officer_note=?,
            solved_at=CASE
                WHEN ?='Solved' THEN CURRENT_TIMESTAMP
                ELSE NULL
            END
        WHERE id=?
    """, (status, note, status, complaint_id))

    conn.commit()
    conn.close()

    flash("Complaint updated successfully!")

    return redirect(url_for("officer"))


# AI ANALYSIS PAGE
@app.route("/analysis")
def analysis():

    return render_template("analysis.html")


# RECURRING PATTERNS
@app.route("/analysis/recurring", methods=["POST"])
def recurring_analysis():

    from ai_engine import recurring_patterns

    result = recurring_patterns()

    return render_template(
        "analysis.html",
        result=result,
        analysis_type="Recurring Pattern Detection"
    )


# ROOT CAUSE
@app.route("/analysis/root-cause", methods=["POST"])
def root_cause_route():

    from ai_engine import root_cause_analysis

    result = root_cause_analysis()

    return render_template(
        "analysis.html",
        result=result,
        analysis_type="Root Cause Analysis"
    )


# PREVENTION
@app.route("/analysis/prevention", methods=["POST"])
def prevention_route():

    from ai_engine import prevention_analysis

    result = prevention_analysis()

    return render_template(
        "analysis.html",
        result=result,
        analysis_type="Repeat Complaint Prevention"
    )


# UPLOAD SIZE ERROR
@app.errorhandler(413)
def file_too_large(error):

    flash("File is too large. Maximum size is 10 MB.")

    return redirect(url_for("officer"))


if __name__ == "__main__":
    app.run(debug=True)
