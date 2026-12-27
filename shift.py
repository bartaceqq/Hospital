from doctor import Doctor


class Shift:
    def __init__(self, index, date, shift_type, required_doctors):
        self.index = index
        self.date = date
        self.shift_type = shift_type
        self.duration_hours = 12

        self.required_doctors = required_doctors
        self.required_qualifications: dict[str, int] = {}
        self.forbidden_pairs = []

    def has_enough_specialists(self, team: list[Doctor]):
        temp_qualifications = self.required_qualifications.copy()

        for doctor in team:
            for qualification in doctor.qualifications:
                if qualification in temp_qualifications:
                    if temp_qualifications[qualification] < 2:
                        temp_qualifications.pop(qualification)
                    else:
                        temp_qualifications[qualification] -= 1

        if not temp_qualifications:
            return True
        else:
            return False

    def can_work_together(self, team: list[Doctor]):
        teamids = []
        for doctor in team:
            teamids.append(doctor.id)

        for id1, id2 in self.forbidden_pairs:
            if id1 in teamids and id2 in teamids:
                return False

        return True



