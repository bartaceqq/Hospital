import json
from datetime import date, timedelta

from doctor import Doctor
from shift import Shift


class Hospital:
    def __init__(self, start_date=None, days=0):
        self.start_date = start_date
        self.days = days

        self.doctors = {}
        self.shifts = []

    def add_doctor(self, doctor):
        if doctor.id in self.doctors:
            raise ValueError(f"Lékař s ID {doctor.id} už existuje.")

        self.doctors[doctor.id] = doctor

    def create_shifts(self, day_staff, night_staff):
        self.shifts.clear()

        for i in range(self.days):
            current_date = self.start_date + timedelta(days=i)

            day_shift = Shift(i * 2, current_date, "day", day_staff)
            night_shift = Shift(i * 2 + 1, current_date, "night", night_staff)

            self.shifts.append(day_shift)
            self.shifts.append(night_shift)

    def load_config(self, file_path):
        with open(file_path, "r", encoding="utf-8") as file:
            data = json.load(file)

        self.check_config(data)

        start_date = date.fromisoformat(data["start_date"])
        new_hospital = Hospital(start_date, data["days"])
        new_hospital.create_shifts(data["day_staff"], data["night_staff"])

        daily_limit = data.get("max_shifts_per_day")
        for person in data["doctors"]:
            new_hospital.load_doctor(person, daily_limit)


        self.start_date = new_hospital.start_date
        self.days = new_hospital.days
        self.shifts = new_hospital.shifts
        self.doctors = new_hospital.doctors

    def check_config(self, data):
        if not isinstance(data, dict):
            raise ValueError("Konfigurace musí být objekt JSON.")

        required_keys = ["start_date", "days", "day_staff", "night_staff", "doctors"]
        for key in required_keys:
            if key not in data:
                raise ValueError(f"V konfiguraci chybí {key}.")

        for key in ["days", "day_staff", "night_staff"]:
            if type(data[key]) is not int or data[key] < 0:
                raise ValueError(f"{key} musí být nezáporné celé číslo.")

        if data["days"] == 0:
            raise ValueError("Plán musí mít alespoň jeden den.")

        if not isinstance(data["doctors"], list):
            raise ValueError("doctors musí být seznam lékařů.")

    def load_doctor(self, person, daily_limit):
        if not isinstance(person, dict):
            raise ValueError("Každý lékař musí být objekt JSON.")

        if "id" not in person or "name" not in person:
            raise ValueError("Každý lékař musí mít id a name.")

        surname = person.get("surname", "")
        doctor = Doctor(person["id"], person["name"], surname)
        doctor.qualifications = person.get("qualifications", [])

        limit = person.get("max_shifts_per_day", daily_limit)
        if limit is not None:
            if type(limit) is not int or limit < 0:
                raise ValueError("Denní limit musí být nezáporné celé číslo.")
            doctor.max_shifts_per_day = limit

        for day in person.get("unavailable_days", []):
            doctor.unavailable_days.append(date.fromisoformat(day))

        for index in person.get("unavailable_shifts", []):
            if type(index) is not int or index < 0 or index >= len(self.shifts):
                raise ValueError(f"Neplatné číslo směny {index}.")

            doctor.unavailable_shifts.append(self.shifts[index])

        self.add_doctor(doctor)

    def available_doctors(self, shift):
        available = []

        for doctor in self.doctors.values():
            if doctor.max_shifts_per_day == 0:
                continue

            if doctor.is_available(shift):
                available.append(doctor)

        return available

    def has_enough_doctors(self):
        for i in range(self.days):
            day = self.shifts[i * 2]
            night = self.shifts[i * 2 + 1]

            day_doctors = self.available_doctors(day)
            night_doctors = self.available_doctors(night)

            if len(day_doctors) < day.required_doctors:
                return False

            if len(night_doctors) < night.required_doctors:
                return False


            total = len(day_doctors) + len(night_doctors)

            for doctor in day_doctors:
                if doctor in night_doctors and doctor.max_shifts_per_day == 1:
                    total -= 1

            if total < day.required_doctors + night.required_doctors:
                return False

        return True
