import json
from datetime import date, timedelta

from doctor import Doctor
from shift import Shift
from rules import CALENDAR_KEYS, FLAGS, LIMITS, check_keys, check_limits
from rules import check_number, check_run, check_text, matching_shifts, read_date, read_list


class Hospital:
    def __init__(self, start_date=None, days=0):
        self.start_date = start_date
        self.days = days
        self.doctors = {}
        self.shifts = []
        self.config = {}
        self.run_options = None

    def add_doctor(self, doctor):
        for existing_id in self.doctors:
            if str(existing_id) == str(doctor.id):
                raise ValueError(f"Lékař s ID {doctor.id} už existuje.")
        self.doctors[doctor.id] = doctor

    def create_shifts(self, day_staff, night_staff):
        self.shifts.clear()
        for day_number in range(self.days):
            current_date = self.start_date + timedelta(days=day_number)
            day_shift_id = day_number * 2
            self.shifts.append(Shift(day_shift_id, current_date, "day", day_staff))
            self.shifts.append(Shift(day_shift_id + 1, current_date, "night", night_staff))

    def load_config(self, file_path):
        with open(file_path, "r", encoding="utf-8-sig") as file:
            config = json.load(file)

        start_date = self.check_config(config)
        run_options = check_run(config.get("run", {}))
        people = read_list(config, "doctors")
        new_hospital = Hospital(start_date, config["days"])
        new_hospital.config = config
        new_hospital.create_shifts(config["day_staff"], config["night_staff"])

        defaults = config.get("defaults", {}).copy()
        if "max_shifts_per_day" not in defaults:
            defaults["max_shifts_per_day"] = config.get("max_shifts_per_day")

        for person in people:
            new_hospital.load_doctor(person, defaults)
        new_hospital.apply_rules()

        self.run_options = run_options
        self.start_date = new_hospital.start_date
        self.days = new_hospital.days
        self.shifts = new_hospital.shifts
        self.doctors = new_hospital.doctors
        self.config = config

    def check_config(self, data):
        required = ["start_date", "days", "day_staff", "night_staff", "doctors"]
        optional = ["max_shifts_per_day", "defaults", "shift_rules", "run"]
        check_keys(data, optional, required)
        check_number(data["days"], "days", 1)
        check_number(data["day_staff"], "day_staff")
        check_number(data["night_staff"], "night_staff")
        check_limits(data)

        defaults = data.get("defaults", {})
        check_keys(defaults, LIMITS + FLAGS)
        check_limits(defaults)

        start = read_date(data["start_date"])
        if data["days"] - 1 > (date.max - start).days:
            raise ValueError("Plánované období přesahuje konec kalendáře.")
        return start

    def load_doctor(self, person, defaults):
        optional = ["surname", "intern", "qualifications", "preferred_shift", "required_partners",
                    "unavailable_days", "unavailable_shifts", "unavailable"]
        check_keys(person, optional + LIMITS + FLAGS, required=["id", "name"])

        doctor_id = person["id"]
        if type(doctor_id) is not int:
            check_text(doctor_id, "ID lékaře")
            if doctor_id != doctor_id.strip():
                raise ValueError("ID nesmí začínat ani končit mezerou.")

        check_text(person["name"], "Jméno")
        surname = person.get("surname", "")
        if not isinstance(surname, str):
            raise ValueError("Příjmení musí být text.")

        check_limits(person)
        limits = defaults.copy()
        for name in LIMITS + FLAGS:
            if name in person:
                limits[name] = person[name]

        doctor = Doctor(doctor_id, person["name"], surname, limits)
        if person.get("intern") is not None:
            check_text(person["intern"], "Jméno stážisty")
            doctor.intern = person["intern"].strip()

        doctor.qualifications = read_list(person, "qualifications")
        doctor.required_partners = read_list(person, "required_partners")
        doctor.preferred_shift = person.get("preferred_shift")
        for qualification in doctor.qualifications:
            check_text(qualification, "Kvalifikace")
        if doctor.preferred_shift not in (None, "day", "night"):
            raise ValueError("Preference musí být day nebo night.")

        for day in read_list(person, "unavailable_days"):
            doctor.unavailable_days.append(read_date(day))

        for shift_id in read_list(person, "unavailable_shifts"):
            check_number(shift_id, "Číslo směny", 0, len(self.shifts) - 1)
            doctor.unavailable_shifts.append(self.shifts[shift_id])

        for rule in read_list(person, "unavailable"):
            check_keys(rule, CALENDAR_KEYS)
            for shift in matching_shifts(self.shifts, rule):
                doctor.unavailable_shifts.append(shift)

        self.add_doctor(doctor)

    def check_doctor_id(self, doctor_id):
        if type(doctor_id) not in (int, str) or doctor_id not in self.doctors:
            raise ValueError(f"Neznámé ID lékaře {doctor_id}.")

    def apply_rules(self):
        for doctor in self.doctors.values():
            for partner_id in doctor.required_partners:
                self.check_doctor_id(partner_id)
                if doctor.id == partner_id:
                    raise ValueError("Lékař nemůže být sám sobě partnerem.")

        for rule in read_list(self.config, "shift_rules"):
            check_keys(rule, CALENDAR_KEYS + ["staff", "qualifications", "forbidden_pairs"])
            if "staff" in rule:
                check_number(rule["staff"], "staff")

            qualifications = rule.get("qualifications", {})
            if not isinstance(qualifications, dict):
                raise ValueError("Požadavky na kvalifikace musí být dictionary.")
            for name in qualifications:
                check_text(name, "Kvalifikace")
                check_number(qualifications[name], name)

            pairs = read_list(rule, "forbidden_pairs")
            for pair in pairs:
                if not isinstance(pair, list) or len(pair) != 2 or pair[0] == pair[1]:
                    raise ValueError("Zakázaná dvojice musí obsahovat dvě různá ID.")
                self.check_doctor_id(pair[0])
                self.check_doctor_id(pair[1])

            for shift in matching_shifts(self.shifts, rule):
                if "staff" in rule:
                    shift.required_doctors = rule["staff"]
                if "qualifications" in rule:
                    shift.required_qualifications = qualifications.copy()
                for pair in pairs:
                    shift.forbidden_pairs.append(pair)

    def available_doctors(self, shift):
        available = []
        for doctor in self.doctors.values():
            if doctor.is_available(shift):
                available.append(doctor)
        return available

    def has_enough_doctors(self):
        for day_id in range(0, len(self.shifts), 2):
            day = self.shifts[day_id]
            night = self.shifts[day_id + 1]
            day_doctors = self.available_doctors(day)
            night_doctors = self.available_doctors(night)

            if len(day_doctors) < day.required_doctors:
                return False
            if len(night_doctors) < night.required_doctors:
                return False

            available_slots = len(day_doctors) + len(night_doctors)
            for doctor in day_doctors:
                if doctor in night_doctors and doctor.max_shifts_per_day == 1:
                    available_slots -= 1

            if available_slots < day.required_doctors + night.required_doctors:
                return False
        return True
