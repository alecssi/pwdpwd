import os
from datetime import date
from pathlib import Path
import hashlib

from flask import Flask, abort, flash, redirect, render_template, request, url_for

from import_patients import import_csv

from clinic import (BENEFITS, CATEGORIES, METHOD_NAMES, SEXES, TIERS, Clinic, ClinicError,
                    DuplicateError, ValidationError)

LOGO_FILES = ("logo.png", "logo.jpg", "logo.jpeg", "logo.webp", "logo.svg")
PAGE_SIZE = 25


def create_app(data_file=None):
    app = Flask(__name__)
    app.secret_key = os.environ.get("SECRET_KEY", "dev-only-secret-change-me")
    path = data_file or os.path.join(app.root_path, "data", "clinic_data.json")
    clinic = Clinic(path)
    # Seed only a brand-new default installation; never overwrite existing records.
    if data_file is None and not os.path.exists(path):
        if os.environ.get("QUEUE_NIOR_DEMO", "1") != "0":
            import_csv(clinic, os.path.join(app.root_path, "sample_patients.csv"))
        else:
            clinic.save()
    app.extensions["clinic"] = clinic
    static_dir = os.path.join(app.root_path, "static")

    def file_stamp(filename):
        """Time the file was changed, so the browser reloads it after you edit it."""
        try:
            return hashlib.sha256(Path(static_dir, filename).read_bytes()).hexdigest()[:12]
        except OSError:
            return 0

    @app.context_processor
    def inject_assets():
        logo_url = None
        for name in LOGO_FILES:
            if os.path.exists(os.path.join(static_dir, name)):
                logo_url = url_for("static", filename=name, v=file_stamp(name))
                break
        return {"logo_url": logo_url, "css_v": file_stamp("style.css"), "js_v": file_stamp("app.js"), "today_label": date.today().strftime("%B %d, %Y")}

    def choose(value, allowed, default):
        """Use value only if it is one of the allowed choices (a simple input check)."""
        return value if value in allowed else default

    # ------------------------------------------------------- Dashboard

    @app.route("/")
    def index():
        rows = clinic.waiting_list()
        return render_template("index.html", patient_count=clinic.patient_count,
                               waiting_count=len(rows), next_row=rows[0] if rows else None,
                               category_counts={c: sum(p.category == c for p in clinic.patients) for c in CATEGORIES},
                               recent_patients=clinic.patients[-5:][::-1],
                               pending_count=len(clinic.benefit_requests),
                               home_count=len(clinic.plan_home_visits()["chosen"]))

    # -------------------------------------------------------- Register

    @app.post("/demo/import")
    def demo_import():
        # Explicit recovery; duplicate detection preserves existing patient records.
        report = import_csv(clinic, os.path.join(app.root_path, "sample_patients.csv"))
        flash(f"{len(report['imported'])} sample patients imported; {len(report['duplicates'])} already registered.", "success")
        return redirect(url_for("patients"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        form, errors, duplicate = {}, [], None
        if request.method == "POST":
            form = request.form.to_dict()
            try:
                patient = clinic.register(
                    form.get("last_name", ""), form.get("first_name", ""),
                    form.get("birthdate", ""), form.get("category", ""),
                    form.get("contact", ""), form.get("address", ""), sex=form.get("sex", ""))
            except ValidationError as error:
                errors = error.errors                       # show the list of mistakes
            except DuplicateError as error:
                duplicate = error.patient                   # "Record Exists."
            else:
                flash("New profile registered: " + patient.full_name + " (ID " + patient.patient_id + ").", "success")
                return redirect(url_for("patient", patient_id=patient.patient_id))
        return render_template("register.html", form=form, errors=errors, duplicate=duplicate,
                               categories=CATEGORIES, sexes=SEXES, today=date.today().isoformat())

    # -------------------------------------------------------- Patients

    @app.route("/patients")
    def patients():
        query = request.args.get("q", "").strip()
        sort_by = choose(request.args.get("sort"), ("id", "name", "birthdate"), "name")
        order = choose(request.args.get("order"), ("asc", "desc"), "asc")
        listing = clinic.sorted_patients(sort_by, order, "bubble" if clinic.patient_count <= 8 else "merge")
        matches = {p.patient_id for p in clinic.find_patients(query)} if query else None
        records = [p for p in listing["patients"] if matches is None or p.patient_id in matches]
        category = choose(request.args.get("category"), CATEGORIES, "")
        if category:
            records = [p for p in records if p.category == category]
        total = len(records)
        pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        page = min(max(request.args.get("page", 1, type=int), 1), pages)
        return render_template("patients.html", query=query, sort_by=sort_by, order=order,
                               shown=records[(page-1)*PAGE_SIZE:page*PAGE_SIZE], total=total,
                               page=page, pages=pages, category=category, categories=CATEGORIES, last_deleted=clinic.last_deleted())

    @app.route("/patient/<patient_id>")
    def patient(patient_id):
        found = clinic.find_by_id(patient_id)
        if found is None:
            abort(404)
        visits = [clinic.describe_visit(r) for r in clinic.home_visits if r["patient_id"] == found.patient_id]
        scheduled_ids = {r["id"] for r in clinic.plan_home_visits()["chosen"]}
        for visit in visits:
            visit["scheduled"] = visit["id"] in scheduled_ids
        pending = [clinic.describe_benefit(r) for r in clinic.benefit_requests if r["patient_id"] == found.patient_id]
        claims = sorted(found.claims, key=lambda c: c["date"], reverse=True)
        return render_template("patient.html", p=found, tiers=TIERS, visits=visits, pending=pending, claims=claims)

    @app.route("/patient/<patient_id>/delete", methods=["POST"])
    def delete_patient(patient_id):
        try:
            removed = clinic.delete_patient(patient_id)
        except ClinicError as error:
            flash(str(error), "error")
            return redirect(url_for("patient", patient_id=patient_id))
        flash(removed.full_name + " was deleted. You can undo this on the Patients page.", "success")
        return redirect(url_for("patients"))

    @app.route("/patients/undo", methods=["POST"])
    def undo_delete():
        try:
            brought_back = clinic.undo_delete()
        except ClinicError as error:
            flash(str(error), "error")
        else:
            flash(brought_back.full_name + " was brought back.", "success")
        return redirect(url_for("patients"))

    # ----------------------------------------------------------- Queue

    @app.route("/queue")
    def queue():
        return render_template("queue.html", rows=clinic.waiting_list(), tiers=TIERS,
                               prefill=request.args.get("patient_id", ""), patients=clinic.by_name)

    @app.route("/queue/add", methods=["POST"])
    def queue_add():
        patient_id = request.form.get("patient_id", "")
        try:
            added = clinic.add_to_queue(patient_id, request.form.get("condition", "routine"))
        except ClinicError as error:
            flash(str(error), "error")
            return redirect(url_for("queue", patient_id=patient_id))
        flash(added.full_name + " was added to the queue.", "success")
        return redirect(url_for("queue"))

    @app.route("/queue/serve", methods=["POST"])
    def queue_serve():
        try:
            served, tier = clinic.serve_next()
        except ClinicError as error:
            flash(str(error), "error")
        else:
            flash("Now serving " + served.full_name + " (" + served.patient_id + "). Visit logged to history.", "success")
        return redirect(url_for("queue"))

    @app.route("/queue/cancel/<patient_id>", methods=["POST"])
    def queue_cancel(patient_id):
        try:
            cancelled = clinic.cancel_queue(patient_id)
        except ClinicError as error:
            flash(str(error), "error")
        else:
            flash(cancelled.full_name + " was removed from the queue.", "success")
        return redirect(url_for("queue"))

    # -------------------------------------------- Home visit schedule

    @app.route("/schedule")
    def schedule():
        plan = clinic.plan_home_visits()
        requests = [clinic.describe_visit(request_) for request_ in clinic.home_visits]
        return render_template("schedule.html", plan=plan, requests=requests, patients=clinic.by_name, prefill=request.args.get("patient_id", ""))

    @app.route("/schedule/add", methods=["POST"])
    def schedule_add():
        try:
            clinic.add_home_visit(request.form.get("patient_id", ""), request.form.get("start", ""),
                                  request.form.get("end", ""))
        except ClinicError as error:
            flash(str(error), "error")
        else:
            flash("Home-visit request added.", "success")
        return redirect(url_for("schedule"))

    @app.route("/schedule/remove/<int:request_id>", methods=["POST"])
    def schedule_remove(request_id):
        try:
            clinic.remove_home_visit(request_id)
        except ClinicError as error:
            flash(str(error), "error")
        else:
            flash("Request removed.", "success")
        return redirect(url_for("schedule"))

    # ---------------------------------------------- Benefits planner

    @app.route("/benefits")
    def benefits():
        budget = request.args.get("budget", "5000")
        method = "dp"
        plan, comparison, error = None, None, None
        if clinic.benefit_requests:
            try:
                plan = clinic.plan_benefits(budget, method)
                comparison = None
            except ClinicError as problem:
                error = str(problem)
        pending = [clinic.describe_benefit(request_) for request_ in clinic.benefit_requests]
        return render_template("benefits.html", budget=budget, method=method, plan=plan,
                               comparison=comparison, error=error, pending=pending,
                               items=BENEFITS, patients=clinic.by_name, prefill=request.args.get("patient_id", ""))

    @app.route("/benefits/add", methods=["POST"])
    def benefits_add():
        try:
            clinic.add_benefit_request(request.form.get("patient_id", ""), request.form.get("item", ""))
        except ClinicError as error:
            flash(str(error), "error")
        else:
            flash("Benefit request added.", "success")
        return redirect(url_for("benefits"))

    @app.route("/benefits/remove/<int:request_id>", methods=["POST"])
    def benefits_remove(request_id):
        try:
            clinic.remove_benefit_request(request_id)
        except ClinicError as error:
            flash(str(error), "error")
        else:
            flash("Request removed.", "success")
        return redirect(url_for("benefits"))

    @app.route("/benefits/approve", methods=["POST"])
    def benefits_approve():
        budget = request.form.get("budget", "")
        method = "dp"
        try:
            plan = clinic.approve_benefits(budget, method)
        except ClinicError as error:
            flash(str(error), "error")
            return redirect(url_for("benefits"))
        flash(str(len(plan["chosen"])) + " request(s) approved and recorded.", "success")
        return redirect(url_for("benefits", budget=budget, method=method))

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("not_found.html"), 404

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", "5054")), threaded=False)
