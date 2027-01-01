from __future__ import annotations

from doctor import Doctor


class Shift:
    def __init__(self, shift_id, date, shift_type, required_doctors):
        self.id = shift_id
        self.date = date
        self.shift_type = shift_type
        self.duration_hours = 12
        self.required_doctors = required_doctors
        self.required_qualifications: dict[str, int] = {}
        self.forbidden_pairs = []

    def has_enough_specialists(self, team: list[Doctor]):
        for qualification in self.required_qualifications:
            required_count = self.required_qualifications[qualification]
            specialist_count = 0
            for doctor in team:
                if qualification in doctor.qualifications:
                    specialist_count += 1
            if specialist_count < required_count:
                return False
        return True

    def can_work_together(self, team: list[Doctor]):
        team_ids = []
        for doctor in team:
            team_ids.append(doctor.id)

        for first_id, second_id in self.forbidden_pairs:
            if first_id in team_ids and second_id in team_ids:
                return False

        for doctor in team:
            if not doctor.has_required_partner(team_ids):
                return False
        return True
