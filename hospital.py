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

    def add_doctor(self, doctor):
        for existing_id in self.doctors:
            if str(existing_id) == str(doctor.id).strip():
                raise ValueError(f"Lékař s ID {doctor.id} už existuje.")

        self.doctors[doctor.id] = doctor

    def create_shifts(self, day_staff, night_staff):
        self.shifts.clear()

        for day_number in range(self.days):
            current_date = self.start_date + timedelta(days=day_number)
            day_shift_id = day_number * 2
            night_shift_id = day_shift_id + 1

            day_shift = Shift(day_shift_id, current_date, "day", day_staff)
            night_shift = Shift(night_shift_id, current_date, "night", night_staff)

            self.shifts.append(day_shift)
            self.shifts.append(night_shift)

    def load_config(self, file_path):
        with open(file_path, "r", encoding="utf-8-sig") as file:
            config = json.load(file)

        self.check_config(config)

        start_date = read_date(config["start_date"])
        new_hospital = Hospital(start_date, config["days"])
        new_hospital.create_shifts(config["day_staff"], config["night_staff"])
        new_hospital.config = config

        defaults = config.get("defaults", {})
        for person in config["doctors"]:
            new_hospital.load_doctor(person, config.get("max_shifts_per_day"), defaults)

        new_hospital.apply_rules()

        self.start_date = new_hospital.start_date
        self.days = new_hospital.days
        self.shifts = new_hospital.shifts
        self.doctors = new_hospital.doctors
        self.config = config

    def check_config(self, data):
        required = ["start_date", "days", "day_staff", "night_staff", "doctors"]
        optional = ["max_shifts_per_day", "defaults", "shift_rules", "run"]
        check_keys(data, required + optional)

        for key in required:
            if key not in data:
                raise ValueError(f"V konfiguraci chybí {key}.")

        check_number(data["days"], "days", 1)
        check_number(data["day_staff"], "day_staff")
        check_number(data["night_staff"], "night_staff")
        check_limits(data)
        read_list(data, "doctors")

        start = read_date(data["start_date"])
        if data["days"] - 1 > (date.max - start).days:
            raise ValueError("Plánované období přesahuje konec kalendáře.")

        defaults = data.get("defaults", {})
        check_keys(defaults, LIMITS + FLAGS)
        check_limits(defaults)
        check_run(data.get("run", {}))

    def load_doctor(self, person, daily_limit=None, defaults=None):
        keys = ["id", "name", "surname", "qualifications", "preferred_shift",
                "unavailable_days", "unavailable_shifts", "unavailable", "required_partners"]
        check_keys(person, keys + LIMITS + FLAGS)

        if "id" not in person or "name" not in person:
            raise ValueError("Každý lékař musí mít id a name.")

        if type(person["id"]) is not int:
            check_text(person["id"], "ID lékaře")
            if person["id"] != person["id"].strip():
                raise ValueError("ID nesmí začínat ani končit mezerou.")

        check_text(person["name"], "Jméno")
        surname = person.get("surname", "")
        if not isinstance(surname, str):
            raise ValueError("Příjmení musí být text.")

        doctor = Doctor(person["id"], person["name"], surname)
        doctor.qualifications = read_list(person, "qualifications")
        doctor.required_partners = read_list(person, "required_partners")
        doctor.preferred_shift = person.get("preferred_shift")

        for qualification in doctor.qualifications:
            check_text(qualification, "Kvalifikace")

        if doctor.preferred_shift not in (None, "day", "night"):
            raise ValueError("Preference musí být day nebo night.")

        settings = {"max_shifts_per_day": daily_limit}
        if defaults:
            settings.update(defaults)
        settings.update(person)
        check_limits(settings)

        for name in LIMITS + FLAGS:
            if name in settings:
                setattr(doctor, name, settings[name])

        for date_text in read_list(person, "unavailable_days"):
            doctor.unavailable_days.append(read_date(date_text))

        for shift_id in read_list(person, "unavailable_shifts"):
            if type(shift_id) is not int or shift_id < 0 or shift_id >= len(self.shifts):
                raise ValueError(f"Neplatné číslo směny {shift_id}.")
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
                raise ValueError("Požadavky na kvalifikace musí být slovník.")

            for name, count in qualifications.items():
                check_text(name, "Kvalifikace")
                check_number(count, name)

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
                shift.forbidden_pairs.extend(pairs)

    def available_doctors(self, shift):
        available = []

        for doctor in self.doctors.values():
            if doctor.max_shifts_per_day == 0:
                continue

            if doctor.is_available(shift):
                available.append(doctor)

        return available

    def has_enough_doctors(self):
        for day_number in range(self.days):
            day_shift = self.shifts[day_number * 2]
            night_shift = self.shifts[day_number * 2 + 1]

            day_doctors = self.available_doctors(day_shift)
            night_doctors = self.available_doctors(night_shift)

            if len(day_doctors) < day_shift.required_doctors:
                return False

            if len(night_doctors) < night_shift.required_doctors:
                return False

            required_slots = day_shift.required_doctors + night_shift.required_doctors
            available_slots = len(day_doctors) + len(night_doctors)

            for doctor in day_doctors:
                if doctor in night_doctors and doctor.max_shifts_per_day == 1:
                    available_slots -= 1

            if available_slots < required_slots:
                return False

        return True
