"""All the clinic logic. There is no web code in this file, so it is easy to test.

Where each data structure / algorithm is used:
    self.patients   list kept sorted by patient number  -> Binary Search by ID
    self.by_name    list kept sorted by name            -> Binary Search by name (prefix)
    self.queue      MinHeap (priority queue)            -> waiting line
    patient.visits  LinkedList                          -> visit history
    self.deleted    Stack                               -> Undo delete patient
    sorted_patients Bubble Sort or Merge Sort           -> the patient list page
    plan_home_visits    Greedy (earliest finish time)   -> home visit schedule
    plan_benefits       Greedy / Dynamic Programming / Exhaustive Search -> benefits budget
"""
import json
import os
import time
from datetime import date, datetime

from algorithms import (EXHAUSTIVE_LIMIT, binary_prefix_search, binary_search, bubble_sort,
                        greedy_schedule, insert_sorted, knapsack_dp, knapsack_exhaustive,
                        knapsack_greedy, linear_prefix_search, linear_search, merge_sort)
from structures import LinkedList, MinHeap, Stack

TIERS = {
    1: "Emergency / severe",
    2: "Bedridden or wheelchair",
    3: "PWD or senior (regular)",
    4: "Walk-in",
}
CATEGORIES = ("Senior", "PWD", "Senior and PWD")
SEXES = ("Male", "Female")
SENIOR_MIN_AGE = 60
MAX_AGE = 120
BUBBLE_LIMIT = 3000        # Bubble Sort is slow, so the web page refuses very long lists

# Free benefits: cost in pesos (always a multiple of 50) and how many days a patient
# must wait before claiming the same item again. These are SAMPLE values: confirm the
# real rules with the barangay health office.
BENEFITS = {
    "Free checkup": {"cost": 300, "wait_days": 365},
    "Lab test": {"cost": 500, "wait_days": 365},
    "Cane": {"cost": 400, "wait_days": 730},
    "Walker": {"cost": 1200, "wait_days": 1825},
    "Wheelchair": {"cost": 3500, "wait_days": 1825},
}
METHOD_NAMES = {"dp": "Dynamic Programming", "greedy": "Greedy", "exhaustive": "Exhaustive Search"}
MIN_BUDGET = 100
MAX_BUDGET = 50000


# ---------------------------------------------------------------- errors

class ClinicError(Exception):
    """A problem the staff should be told about. The message is shown on the screen."""


class ValidationError(ClinicError):
    """The form has one or more wrong values. `errors` is the list of messages."""

    def __init__(self, errors):
        ClinicError.__init__(self, " ".join(errors))
        self.errors = errors


class DuplicateError(ClinicError):
    """The patient is already registered. `patient` is the existing record."""

    def __init__(self, patient):
        ClinicError.__init__(self, "Record Exists.")
        self.patient = patient


# --------------------------------------------------------- small helpers

def clean_text(text):
    """Remove extra spaces at the start, at the end and in the middle."""
    return " ".join((text or "").split())


def is_valid_name(text):
    """A name starts with a letter and has only letters, spaces, . ' and -"""
    if text == "" or len(text) > 50 or not text[0].isalpha():
        return False
    for character in text:
        if not (character.isalpha() or character in " .'-"):
            return False
    return True


def calculate_age(birthdate_text):
    born = date.fromisoformat(birthdate_text)
    today = date.today()
    age = today.year - born.year
    if (today.month, today.day) < (born.month, born.day):
        age -= 1                                   # birthday has not happened yet this year
    return age


def parse_patient_number(text):
    """'P-0007', 'p7' and '7' all give 7. Anything else gives None."""
    text = clean_text(text).upper()
    if text.startswith("P"):
        text = text[1:]
    if text.startswith("-"):
        text = text[1:]
    if text.isdigit():
        return int(text)
    return None


def parse_time(text):
    """'08:30' -> 510 (minutes after midnight). Returns None if the text is not a valid time."""
    parts = clean_text(text).split(":")
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        return None
    hours = int(parts[0])
    minutes = int(parts[1])
    if hours > 23 or minutes > 59:
        return None
    return hours * 60 + minutes


def format_time(minutes):
    return str(minutes // 60).zfill(2) + ":" + str(minutes % 60).zfill(2)


def now_text():
    return datetime.now().isoformat(timespec="seconds")


def make_name_key(last_name, first_name):
    return last_name.lower() + ", " + first_name.lower()


# Key functions: they tell the sort / search algorithms WHAT to compare.
def get_number(patient):
    return patient.number


def name_key(patient):
    return make_name_key(patient.last_name, patient.first_name)


def get_birthdate(patient):
    return patient.birthdate


# --------------------------------------------------------------- patient

class Patient:
    def __init__(self, patient_id, last_name, first_name, birthdate, sex, category,
                 contact="", address=""):
        self.patient_id = patient_id                 # "P-0007"
        self.number = int(patient_id.split("-")[1])  # 7  (used to sort and search)
        self.last_name = last_name
        self.first_name = first_name
        self.birthdate = birthdate                   # "1950-03-12"
        self.sex = sex
        self.category = category
        self.contact = contact
        self.address = address
        self.visits = LinkedList()                   # newest visit first
        self.claims = []                             # [{"item": "Cane", "date": "2026-11-20"}]
        self.queue_tier = None                       # None = not in the queue
        self.queue_order = None
        self.queued_at = None

    @property
    def full_name(self):
        return self.last_name + ", " + self.first_name

    @property
    def age(self):
        return calculate_age(self.birthdate)

    def to_dict(self):
        return {
            "patient_id": self.patient_id,
            "last_name": self.last_name,
            "first_name": self.first_name,
            "birthdate": self.birthdate,
            "category": self.category,
            "contact": self.contact,
            "address": self.address,
            "sex": self.sex,
            "claims": self.claims,
            "visits": self.visits.to_list(),
        }

    @classmethod
    def from_dict(cls, data):
        patient = cls(data["patient_id"], data["last_name"], data["first_name"],
                      data["birthdate"], data.get("sex", ""), data["category"],
                      data.get("contact", ""), data.get("address", ""))
        patient.claims = data.get("claims", [])
        for visit in reversed(data.get("visits", [])):   # saved newest first, so add oldest first
            patient.visits.add_first(visit)
        return patient


# ---------------------------------------------------------------- clinic

class Clinic:
    def __init__(self, data_file=None):
        """data_file=None keeps everything in memory only (used by the tests)."""
        self.path = data_file
        self.patients = []              # sorted by patient number
        self.by_name = []               # the same patients, sorted by name
        self.next_number = 1
        self.queue = MinHeap()
        self.next_order = 1
        self.deleted = Stack()          # recently deleted patients (for Undo)
        self.home_visits = []           # [{"id", "patient_id", "start", "end"}]
        self.next_visit_id = 1
        self.benefit_requests = []      # [{"id", "patient_id", "item", "cost", "points"}]
        self.next_benefit_id = 1
        self.load()

    # ------------------------------------------------------- counts

    @property
    def patient_count(self):
        return len(self.patients)

    @property
    def waiting_count(self):
        return len(self.queue)

    # ----------------------------------------------- register (insertion)

    def register(self, last_name, first_name, birthdate, category, contact="",
                 address="", sex=""):
        last = clean_text(last_name)
        first = clean_text(first_name)
        birthdate = clean_text(birthdate)
        contact = clean_text(contact)
        address = clean_text(address)
        errors = []

        # --- input validation: collect ALL the problems, then show them together
        for label, value in (("Last name", last), ("First name", first)):
            if value == "":
                errors.append(label + " is required.")
            elif not is_valid_name(value):
                errors.append(label + " may only have letters, spaces, hyphens, apostrophes "
                              "and periods (50 characters max).")

        born = None
        age = None
        if birthdate == "":
            errors.append("Birthdate is required.")
        else:
            try:
                born = date.fromisoformat(birthdate)
            except ValueError:
                errors.append("Birthdate must be a real date written as YYYY-MM-DD.")
        if born is not None:
            age = calculate_age(birthdate)
            if born > date.today():
                errors.append("Birthdate cannot be in the future.")
                born = None
            elif age > MAX_AGE:
                errors.append("Birthdate is not realistic. Please check the year.")
                born = None

        if sex not in SEXES:
            errors.append("Choose Male or Female.")

        if category not in CATEGORIES:
            errors.append("Choose a category: Senior, PWD, or Senior and PWD.")
        elif born is not None and "Senior" in category and age < SENIOR_MIN_AGE:
            errors.append("A senior citizen must be at least " + str(SENIOR_MIN_AGE) + " years old.")

        if contact != "":
            digits = contact.replace(" ", "").replace("-", "")
            body = digits[1:] if digits.startswith("+") else digits
            if body.isdigit() and 7 <= len(body) <= 15:
                contact = digits
            else:
                errors.append("Contact number must have 7 to 15 digits.")
        if len(address) > 100:
            errors.append("Address must be 100 characters or fewer.")

        if len(errors) > 0:
            raise ValidationError(errors)

        # --- duplicate check: same name AND same birthdate (binary search on the sorted names)
        key = make_name_key(last, first)
        candidates, _ = binary_prefix_search(self.by_name, key, name_key)
        for other in candidates:
            if name_key(other) == key and other.birthdate == birthdate:
                raise DuplicateError(other)

        patient = Patient("P-" + str(self.next_number).zfill(4), last, first, birthdate,
                          sex, category, contact, address)
        self.next_number += 1
        self._add_to_lists(patient)
        self.save()
        return patient

    def _add_to_lists(self, patient):
        insert_sorted(self.patients, patient, get_number)
        insert_sorted(self.by_name, patient, name_key)

    def _remove_from_lists(self, patient):
        self.patients.remove(patient)
        self.by_name.remove(patient)

    # ------------------------------------------------ search and sort

    def find_by_id(self, text):
        """Binary search by patient number. Returns the Patient or None."""
        number = parse_patient_number(text)
        if number is None:
            return None
        index, _ = binary_search(self.patients, number, get_number)
        if index == -1:
            return None
        return self.patients[index]

    def search(self, mode, query, algorithm="binary"):
        """Search by "id" or "name" using "binary" or "linear" search.

        Returns a dict with the patients found, the number of comparisons and the time.
        """
        start = time.perf_counter()
        if mode == "id":
            number = parse_patient_number(query)
            if number is None:
                raise ClinicError("Enter a patient ID such as P-0001.")
            if algorithm == "linear":
                index, comparisons = linear_search(self.patients, number, get_number)
            else:
                index, comparisons = binary_search(self.patients, number, get_number)
            found = [self.patients[index]] if index != -1 else []
        else:
            text = clean_text(query).lower().replace(",", ", ")
            text = " ".join(text.split()).replace(" ,", ",")
            if text == "":
                raise ClinicError("Enter a name to search.")
            if algorithm == "linear":
                found, comparisons = linear_prefix_search(self.by_name, text, name_key)
            else:
                found, comparisons = binary_prefix_search(self.by_name, text, name_key)
        milliseconds = (time.perf_counter() - start) * 1000
        name = "Linear Search" if algorithm == "linear" else "Binary Search"
        return {"patients": found, "comparisons": comparisons, "ms": milliseconds, "algorithm": name}

    def sorted_patients(self, sort_by="id", order="asc", algorithm="merge"):
        """Sort ALL patients by "id", "name" or "birthdate" using "merge" or "bubble" sort."""
        keys = {"id": get_number, "name": name_key, "birthdate": get_birthdate}
        key = keys[sort_by]
        if algorithm == "bubble" and len(self.patients) > BUBBLE_LIMIT:
            raise ClinicError("Bubble Sort is too slow for more than " + str(BUBBLE_LIMIT)
                              + " patients. Use Merge Sort.")
        start = time.perf_counter()
        if algorithm == "bubble":
            result, comparisons = bubble_sort(self.patients, key)
        else:
            result, comparisons = merge_sort(self.patients, key)
        milliseconds = (time.perf_counter() - start) * 1000
        if order == "desc":
            result.reverse()
        name = "Bubble Sort" if algorithm == "bubble" else "Merge Sort"
        return {"patients": result, "comparisons": comparisons, "ms": milliseconds, "algorithm": name}

    # --------------------------------------- delete and undo (Stack)

    def delete_patient(self, patient_id):
        patient = self.find_by_id(patient_id)
        if patient is None:
            raise ClinicError("No patient found with that ID.")
        if patient.queue_tier is not None:
            raise ClinicError(patient.full_name + " is in the queue. Cancel the queue entry first.")
        for visit in self.home_visits:
            if visit["patient_id"] == patient.patient_id:
                raise ClinicError(patient.full_name + " has a home-visit request. Remove it first.")
        for request in self.benefit_requests:
            if request["patient_id"] == patient.patient_id:
                raise ClinicError(patient.full_name + " has a benefit request. Remove it first.")
        self._remove_from_lists(patient)
        self.deleted.push(patient)
        self.save()
        return patient

    def last_deleted(self):
        """The patient that Undo would bring back, or None."""
        if self.deleted.is_empty():
            return None
        return self.deleted.peek()

    def undo_delete(self):
        if self.deleted.is_empty():
            raise ClinicError("Nothing to undo.")
        patient = self.deleted.pop()
        self._add_to_lists(patient)
        self.save()
        return patient

    # ------------------------------------------ priority queue (MinHeap)

    def add_to_queue(self, patient_id, condition="routine"):
        patient = self.find_by_id(patient_id)
        if patient is None:
            raise ClinicError("No patient found with that ID.")
        conditions = {"urgent": 1, "mobility": 2, "routine": 3}
        if condition not in conditions:
            raise ClinicError("Select the observed patient condition.")
        tier = conditions[condition]
        if patient.queue_tier is not None:
            raise ClinicError(patient.full_name + " is already in the queue.")

        patient.queue_tier = tier
        patient.queue_order = self.next_order
        patient.queued_at = now_text()
        self.next_order += 1
        self.queue.push((tier, patient.queue_order, patient.patient_id))
        self.save()
        return patient

    def waiting_list(self):
        """The queue in serving order (the heap itself is only partly sorted)."""
        ordered, _ = merge_sort(self.queue.items)
        rows = []
        position = 1
        for tier, order, patient_id in ordered:
            patient = self.find_by_id(patient_id)
            rows.append({"position": position, "patient": patient, "tier": tier,
                         "tier_name": TIERS[tier], "joined": patient.queued_at})
            position += 1
        return rows

    def serve_next(self):
        """Serve the most urgent patient (greedy choice) and write the visit in their history."""
        if self.queue.is_empty():
            raise ClinicError("Nothing to serve.")
        tier, order, patient_id = self.queue.pop()
        patient = self.find_by_id(patient_id)
        patient.queue_tier = None
        patient.queue_order = None
        patient.queued_at = None
        patient.visits.add_first({"date": now_text(), "tier": tier})
        self.save()
        return patient, tier

    def cancel_queue(self, patient_id):
        patient = self.find_by_id(patient_id)
        if patient is None:
            raise ClinicError("No patient found with that ID.")
        if patient.queue_tier is None:
            raise ClinicError(patient.full_name + " is not in the queue.")
        self.queue.remove((patient.queue_tier, patient.queue_order, patient.patient_id))
        patient.queue_tier = None
        patient.queue_order = None
        patient.queued_at = None
        self.save()
        return patient

    # --------------------------------- home visits (GREEDY scheduling)

    def add_home_visit(self, patient_id, start_text, end_text):
        patient = self.find_by_id(patient_id)
        if patient is None:
            raise ClinicError("No patient found with that ID.")
        start = parse_time(start_text)
        end = parse_time(end_text)
        if start is None:
            raise ClinicError("Start time must look like 08:30.")
        if end is None:
            raise ClinicError("End time must look like 09:30.")
        if end <= start:
            raise ClinicError("The end time must be after the start time.")
        for visit in self.home_visits:
            if visit["patient_id"] == patient.patient_id:
                raise ClinicError(patient.full_name + " already has a home-visit request.")
        request = {"id": self.next_visit_id, "patient_id": patient.patient_id,
                   "start": start, "end": end}
        self.next_visit_id += 1
        self.home_visits.append(request)
        self.save()
        return request

    def remove_home_visit(self, request_id):
        for request in self.home_visits:
            if request["id"] == request_id:
                self.home_visits.remove(request)
                self.save()
                return request
        raise ClinicError("That home-visit request does not exist.")

    def describe_visit(self, request):
        """Add the patient and the printable times, for the web page."""
        return {"id": request["id"], "patient": self.find_by_id(request["patient_id"]),
                "start_text": format_time(request["start"]), "end_text": format_time(request["end"]),
                "minutes": request["end"] - request["start"]}

    def plan_home_visits(self):
        """Greedy plan: the most visits with no overlapping times."""
        chosen, skipped = greedy_schedule(self.home_visits)
        return {
            "chosen": [self.describe_visit(request) for request in chosen],
            "skipped": [{"visit": self.describe_visit(request), "blocked_by": self.describe_visit(blocker)}
                        for request, blocker in skipped],
        }

    # -------------- benefits budget (Greedy / DP / Exhaustive Search)

    def benefit_weight(self, patient, item):
        return 1 + int(patient.category == "Senior and PWD") + int(not any(c["item"] == item for c in patient.claims))

    def find_patients(self, query):
        text = clean_text(query).casefold()
        if not text:
            return []
        if parse_patient_number(text) is not None:
            return self.search("id", text, "linear" if self.patient_count <= 8 else "binary")["patients"]
        # Prefix lookup uses the maintained sorted index; arbitrary name fragments
        # require a linear scan to avoid missing first names or middle fragments.
        prefix = self.search("name", text, "linear" if self.patient_count <= 8 else "binary")["patients"]
        matches = {p.patient_id: p for p in prefix}
        for p in self.by_name:
            if text in p.full_name.casefold() or text in (p.first_name + " " + p.last_name).casefold():
                matches[p.patient_id] = p
        return sorted(matches.values(), key=name_key)

    def add_benefit_request(self, patient_id, item):
        patient = self.find_by_id(patient_id)
        if patient is None:
            raise ClinicError("No patient found with that ID.")
        if item not in BENEFITS:
            raise ClinicError("Choose a benefit from the list.")
        # Prototype allocation policy: equal base weight, extra weight for
        # patients belonging to both categories and first-time recipients.
        points = self.benefit_weight(patient, item)

        # no double claiming
        for request in self.benefit_requests:
            if request["patient_id"] == patient.patient_id and request["item"] == item:
                raise ClinicError(patient.full_name + " already has a pending request for " + item + ".")
        for claim in patient.claims:
            if claim["item"] == item:
                days_since = (date.today() - date.fromisoformat(claim["date"])).days
                days_left = BENEFITS[item]["wait_days"] - days_since
                if days_left > 0:
                    raise ClinicError(patient.full_name + " already claimed " + item + " on "
                                      + claim["date"] + ". The next claim is allowed in "
                                      + str(days_left) + " days.")

        request = {"id": self.next_benefit_id, "patient_id": patient.patient_id, "item": item,
                   "cost": BENEFITS[item]["cost"], "points": points}
        self.next_benefit_id += 1
        self.benefit_requests.append(request)
        self.save()
        return request

    def remove_benefit_request(self, request_id):
        for request in self.benefit_requests:
            if request["id"] == request_id:
                self.benefit_requests.remove(request)
                self.save()
                return request
        raise ClinicError("That benefit request does not exist.")

    def describe_benefit(self, request):
        return {"id": request["id"], "patient": self.find_by_id(request["patient_id"]),
                "item": request["item"], "cost": request["cost"], "points": request["points"]}

    def check_budget(self, budget_text):
        text = clean_text(str(budget_text))
        if not text.isdigit():
            raise ClinicError("The budget must be a whole number of pesos.")
        budget = int(text)
        if budget < MIN_BUDGET or budget > MAX_BUDGET:
            raise ClinicError("The budget must be from " + str(MIN_BUDGET) + " to " + str(MAX_BUDGET) + " pesos.")
        return budget

    def plan_benefits(self, budget_text, method):
        """Choose which pending requests to fund. method: "greedy", "dp" or "exhaustive"."""
        budget = self.check_budget(budget_text)
        if method not in METHOD_NAMES:
            raise ClinicError("Choose a method: Greedy, Dynamic Programming or Exhaustive Search.")
        if len(self.benefit_requests) == 0:
            raise ClinicError("There are no pending benefit requests to plan.")
        if method == "exhaustive" and len(self.benefit_requests) > EXHAUSTIVE_LIMIT:
            raise ClinicError("Exhaustive Search is only allowed for " + str(EXHAUSTIVE_LIMIT)
                              + " requests or fewer. You have " + str(len(self.benefit_requests))
                              + ". Use Dynamic Programming.")
        functions = {"greedy": knapsack_greedy, "dp": knapsack_dp, "exhaustive": knapsack_exhaustive}
        start = time.perf_counter()
        result = functions[method](self.benefit_requests, budget)
        milliseconds = (time.perf_counter() - start) * 1000
        return {"method": METHOD_NAMES[method], "key": method, "budget": budget,
                "chosen": [self.describe_benefit(request) for request in result["chosen"]],
                "chosen_requests": result["chosen"], "cost": result["cost"],
                "points": result["points"], "steps": result["steps"], "ms": milliseconds}

    def compare_benefit_methods(self, budget_text):
        """Run every method on the same requests (Exhaustive Search only when it is allowed)."""
        results = []
        for method in ("greedy", "dp", "exhaustive"):
            try:
                results.append(self.plan_benefits(budget_text, method))
            except ClinicError as error:
                if method != "exhaustive":
                    raise
                results.append({"method": METHOD_NAMES[method], "key": method, "skipped": str(error)})
        return results

    def approve_benefits(self, budget_text, method):
        """Fund the planned requests: each one becomes a claim and leaves the pending list."""
        plan = self.plan_benefits(budget_text, method)
        today = date.today().isoformat()
        for request in plan["chosen_requests"]:
            patient = self.find_by_id(request["patient_id"])
            patient.claims.append({"item": request["item"], "date": today})
            self.benefit_requests.remove(request)
        self.save()
        return plan

    # ---------------------------------------------- saving and loading

    def save(self):
        if self.path is None:
            return
        queue = []
        for tier, order, patient_id in self.queue.items:
            patient = self.find_by_id(patient_id)
            queue.append({"patient_id": patient_id, "tier": tier, "order": order,
                          "joined": patient.queued_at})
        data = {
            "next_id": self.next_number,
            "next_order": self.next_order,
            "patients": [patient.to_dict() for patient in self.patients],
            "queue": queue,
            "home_visits": self.home_visits,
            "next_visit_id": self.next_visit_id,
            "benefit_requests": self.benefit_requests,
            "next_benefit_id": self.next_benefit_id,
        }
        folder = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(folder, exist_ok=True)
        temp_path = self.path + ".tmp"          # write to a temporary file first,
        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2, ensure_ascii=False)
        os.replace(temp_path, self.path)        # then swap it in, so a crash cannot damage the data

    def load(self):
        if self.path is None or not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as file:
                data = json.load(file)
        except ValueError:
            raise RuntimeError("The data file " + self.path + " is damaged. Fix it or delete it.")
        self.next_number = data.get("next_id", 1)
        self.next_order = data.get("next_order", 1)
        for patient_data in data.get("patients", []):
            self._add_to_lists(Patient.from_dict(patient_data))
        for entry in data.get("queue", []):
            patient = self.find_by_id(entry["patient_id"])
            patient.queue_tier = entry["tier"]
            patient.queue_order = entry["order"]
            patient.queued_at = entry.get("joined")
            self.queue.push((entry["tier"], entry["order"], entry["patient_id"]))
        self.home_visits = data.get("home_visits", [])
        self.next_visit_id = data.get("next_visit_id", 1)
        self.benefit_requests = data.get("benefit_requests", [])
        self.next_benefit_id = data.get("next_benefit_id", 1)
        for request in self.benefit_requests:
            request["points"] = self.benefit_weight(self.find_by_id(request["patient_id"]), request["item"])
