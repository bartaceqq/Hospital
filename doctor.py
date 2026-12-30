class Doctor:
    def __init__(self, doctor_id, name, surname="", limits=None):
        self.id = doctor_id
        self.name = name
        self.surname = surname
        self.intern = None

        self.qualifications: list[str] = []
        self.required_partners = []
        self.preferred_shift = None

        self.unavailable_days = []
        self.unavailable_shifts = []

        if limits is None:
            limits = {}

        self.max_shifts_per_day = limits.get("max_shifts_per_day")
        self.min_shifts_per_week = limits.get("min_shifts_per_week")
        self.max_shifts_per_week = limits.get("max_shifts_per_week")
        self.min_day_shifts_per_week = limits.get("min_day_shifts_per_week")

        self.min_shifts = limits.get("min_shifts")
        self.max_shifts = limits.get("max_shifts")
        self.min_day_shifts = limits.get("min_day_shifts")
        self.max_day_shifts = limits.get("max_day_shifts")
        self.min_night_shifts = limits.get("min_night_shifts")
        self.max_night_shifts = limits.get("max_night_shifts")

        self.max_repeating_days = limits.get("max_repeating_days")
        self.min_rest_hours = limits.get("min_rest_hours")
        self.no_day_after_night = limits.get("no_day_after_night", False)
        self.no_repeating_nights = limits.get("no_repeating_nights", False)

    def __str__(self):
        full_name = f"{self.name} {self.surname}".strip()
        return f"{full_name} [{self.id}]"

    def is_available(self, shift):
        if self.max_shifts_per_day == 0:
            return False
        return shift.date not in self.unavailable_days and shift not in self.unavailable_shifts

    def has_required_partner(self, team_ids):
        if not self.required_partners:
            return True
        for partner_id in self.required_partners:
            if partner_id in team_ids:
                return True
        return False
