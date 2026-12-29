class Doctor:
    def __init__(self, doctor_id, name, surname=""):
        self.id = doctor_id
        self.name = name
        self.surname = surname

        self.qualifications: list[str] = []
        self.required_partners = []
        self.preferred_shift = None

        self.unavailable_days = []
        self.unavailable_shifts = []

        self.max_shifts_per_day = None

        self.min_shifts_per_week = None
        self.max_shifts_per_week = None
        self.min_day_shifts_per_week = None

        self.min_shifts = None
        self.max_shifts = None

        self.min_day_shifts = None
        self.max_day_shifts = None

        self.min_night_shifts = None
        self.max_night_shifts = None

        self.max_consecutive_days = None
        self.min_rest_hours = None

        self.no_day_after_night = False
        self.no_consecutive_nights = False

    def is_available(self, shift):
        if shift.date in self.unavailable_days:
            return False

        if shift in self.unavailable_shifts:
            return False

        return True

    def has_qualification(self, qualification):
        return qualification in self.qualifications

    def has_required_partner(self, team_ids):
        if not self.required_partners:
            return True

        for partner_id in self.required_partners:
            if partner_id in team_ids:
                return True

        return False
