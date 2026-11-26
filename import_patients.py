"""Load many patients from a CSV file into the clinic data file.

    python import_patients.py sample_patients.csv --dry-run     (check only, saves nothing)
    python import_patients.py sample_patients.csv               (import and save)

IMPORTANT: stop the web app (Ctrl + C) before importing, then start it again.

Every row goes through the same checks as the Register page. Bad rows are
reported with their row number, and duplicates are skipped.

CSV columns (first row = headers, any order):
    required: last_name, first_name, birthdate, sex, category
    optional: contact, address
birthdate: YYYY-MM-DD (1948-03-12) or M/D/YYYY (3/12/1948)
sex: Male or Female          category: Senior, PWD, or Senior and PWD
"""
import argparse
import csv
import os
import sys
from datetime import datetime

from clinic import Clinic, ClinicError, DuplicateError, ValidationError

REQUIRED = ("last_name", "first_name", "birthdate", "sex", "category")
OPTIONAL = ("contact", "address")
SEX_WORDS = {"male": "Male", "m": "Male", "female": "Female", "f": "Female"}
CATEGORY_WORDS = {"senior": "Senior", "pwd": "PWD", "senior and pwd": "Senior and PWD",
                  "senior & pwd": "Senior and PWD", "both": "Senior and PWD"}
DEFAULT_DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "clinic_data.json")


def header_key(text):
    return "_".join((text or "").lower().split())


def parse_birthdate(text):
    """Accept YYYY-MM-DD or M/D/YYYY. Anything else is left alone so register() reports it."""
    text = (text or "").strip()
    for pattern in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, pattern).date().isoformat()
        except ValueError:
            pass
    return text


def import_csv(clinic, csv_path, save=True):
    """Register every row. Returns a dict with the lists imported, duplicates and invalid."""
    report = {"imported": [], "duplicates": [], "invalid": []}
    with open(csv_path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames:
            raise ValueError("The file is empty.")
        headers = {}
        for name in reader.fieldnames:
            if name:
                headers[header_key(name)] = name
        missing = [name for name in REQUIRED if name not in headers]
        if missing:
            raise ValueError("Missing column(s): " + ", ".join(missing))

        saved_path = clinic.path
        clinic.path = None                       # do not save after every row; save once at the end
        try:
            for row_number, row in enumerate(reader, start=2):      # row 1 is the header
                values = {}
                for name in REQUIRED + OPTIONAL:
                    values[name] = (row.get(headers[name]) or "").strip() if name in headers else ""
                if not any(values.values()):
                    continue                                        # empty line
                sex = SEX_WORDS.get(values["sex"].lower(), values["sex"])
                category = CATEGORY_WORDS.get(" ".join(values["category"].lower().split()), values["category"])
                try:
                    patient = clinic.register(values["last_name"], values["first_name"],
                                              parse_birthdate(values["birthdate"]), category,
                                              values["contact"], values["address"], sex=sex)
                except DuplicateError as error:
                    report["duplicates"].append((row_number, error.patient))
                except ValidationError as error:
                    report["invalid"].append((row_number, error.errors))
                else:
                    report["imported"].append(patient)
        finally:
            clinic.path = saved_path
        if save:
            clinic.save()
    return report


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Import patients from a CSV file.")
    parser.add_argument("csv_file")
    parser.add_argument("--data", default=DEFAULT_DATA_FILE, help="data file to update")
    parser.add_argument("--dry-run", action="store_true", help="check the file but save nothing")
    args = parser.parse_args(arguments)

    clinic = Clinic(args.data)
    before = clinic.patient_count
    try:
        report = import_csv(clinic, args.csv_file, save=not args.dry_run)
    except (OSError, ValueError, ClinicError) as error:
        print("Error: " + str(error))
        return 1

    for row, errors in report["invalid"]:
        print("  Row " + str(row) + ": not imported - " + " ".join(errors))
    for row, patient in report["duplicates"]:
        print("  Row " + str(row) + ": skipped - already registered as " + patient.patient_id
              + " (" + patient.full_name + ")")
    print()
    print("Imported " + str(len(report["imported"])) + " patient(s), skipped "
          + str(len(report["duplicates"])) + " duplicate(s), "
          + str(len(report["invalid"])) + " row(s) with errors.")
    print("Registered patients: " + str(before) + " -> " + str(clinic.patient_count))
    print("Dry run only. Nothing was saved." if args.dry_run else "Saved. You can start the app now.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
