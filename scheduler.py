class Scheduler:
    def __init__(self, hospital, checkpoint=None):
        self.hospital = hospital
        self.schedule = []
        self.history = {}
        self.checked = 0
        self.checkpoint = checkpoint

    def search(self, stop_after=None):
        first_shift = len(self.schedule)
        if stop_after is None:
            stop_after = len(self.hospital.shifts)

        if first_shift == stop_after:
            yield self.schedule.copy()
            return

        if first_shift == 0 and not self.hospital.has_enough_doctors():
            return

        choices = {}
        try:
            while True:
                shift_id = len(self.schedule)
                shift = self.hospital.shifts[shift_id]

                if shift_id not in choices:
                    choices[shift_id] = self.find_teams(shift)

                team = next(choices[shift_id], None)
                if team is None:
                    del choices[shift_id]
                    if shift_id == first_shift:
                        return
                    self.remove_last_team()
                    continue

                self.add_team(team)
                if not self.meets_minimums(shift):
                    self.remove_last_team()
                elif len(self.schedule) == stop_after:
                    yield self.schedule.copy()
                    self.remove_last_team()
        finally:
            while len(self.schedule) > first_shift:
                self.remove_last_team()

    def add_team(self, team):
        shift_id = len(self.schedule)
        self.schedule.append(team)
        for doctor in team:
            if doctor.id not in self.history:
                self.history[doctor.id] = []
            self.history[doctor.id].append(shift_id)

    def remove_last_team(self):
        team = self.schedule.pop()
        for doctor in team:
            self.history[doctor.id].pop()
            if not self.history[doctor.id]:
                del self.history[doctor.id]

    def find_teams(self, shift):
        preferred = []
        others = []
        for doctor in self.hospital.doctors.values():
            if not self.can_work(doctor, shift):
                continue
            if doctor.preferred_shift == shift.shift_type:
                preferred.append(doctor)
            else:
                others.append(doctor)

        candidates = preferred + others
        for team in self.create_teams(candidates, shift.required_doctors):
            self.checked += 1
            if self.checkpoint is not None and self.checked % 256 == 0:
                self.checkpoint()
            if shift.has_enough_specialists(team) and shift.can_work_together(team):
                yield team

    def create_teams(self, candidates, required):
        if required < 0:
            raise ValueError("Počet lékařů nesmí být záporný.")

        positions = []
        next_position = 0

        while True:
            missing = required - len(positions)
            available = len(candidates) - next_position

            if missing == 0:
                team = []
                for position in positions:
                    team.append(candidates[position])
                yield tuple(team)

            elif available >= missing:
                positions.append(next_position)
                next_position += 1
                continue

            if not positions:
                return

            last_position = positions.pop()
            next_position = last_position + 1

    def can_work(self, doctor, shift):
        if not doctor.is_available(shift):
            return False

        worked = self.history.get(doctor.id, [])
        if shift.shift_type == "day":
            if doctor.no_day_after_night and shift.id - 1 in worked:
                return False
            limit = doctor.max_day_shifts
        else:
            if doctor.max_shifts_per_day == 1 and shift.id - 1 in worked:
                return False
            if doctor.no_repeating_nights and shift.id - 2 in worked:
                return False
            limit = doctor.max_night_shifts

        if limit is not None:
            count = self.count_shifts(worked, shift.shift_type)
            if count >= limit:
                return False

        if worked and doctor.min_rest_hours:
            rest = (shift.id - worked[-1] - 1) * shift.duration_hours
            if rest < doctor.min_rest_hours:
                return False
        return self.within_limits(doctor, shift, worked)

    def within_limits(self, doctor, shift, worked):
        if doctor.max_shifts is not None and len(worked) >= doctor.max_shifts:
            return False

        if doctor.max_shifts_per_week is not None:
            week = self.shifts_this_week(worked, shift)
            if len(week) >= doctor.max_shifts_per_week:
                return False

        if doctor.max_repeating_days is not None:
            days = self.count_repeating_days(worked, shift)
            if days > doctor.max_repeating_days:
                return False
        return True

    def meets_minimums(self, shift):
        last_shift = shift.id == len(self.hospital.shifts) - 1
        sunday_night = shift.date.weekday() == 6 and shift.shift_type == "night"
        if not last_shift and not sunday_night:
            return True

        for doctor in self.hospital.doctors.values():
            worked = self.history.get(doctor.id, [])
            if doctor.min_shifts_per_week or doctor.min_day_shifts_per_week:
                week = self.shifts_this_week(worked, shift)
                if not self.enough_shifts(week, doctor.min_shifts_per_week,
                                          doctor.min_day_shifts_per_week):
                    return False

            if last_shift:
                if not self.enough_shifts(worked, doctor.min_shifts,
                                          doctor.min_day_shifts, doctor.min_night_shifts):
                    return False
        return True

    def enough_shifts(self, worked, minimum, min_day_shifts, min_night_shifts=None):
        if minimum and len(worked) < minimum:
            return False
        if min_day_shifts or min_night_shifts:
            days = self.count_shifts(worked, "day")
            nights = len(worked) - days
            if min_day_shifts and days < min_day_shifts:
                return False
            if min_night_shifts and nights < min_night_shifts:
                return False
        return True

    def shifts_this_week(self, worked, shift):
        today = shift.id // 2
        monday = today - shift.date.weekday()
        if monday <= 0:
            return worked
        week = []
        for shift_id in worked:
            day = shift_id // 2
            if day >= monday:
                week.append(shift_id)
        return week

    def count_shifts(self, worked, shift_type):
        count = 0
        for shift_id in worked:
            if self.hospital.shifts[shift_id].shift_type == shift_type:
                count += 1
        return count

    def count_repeating_days(self, worked, shift):
        worked_days = set()
        for shift_id in worked:
            worked_days.add(shift_id // 2)

        today = shift.id // 2
        days = 1
        while today - days in worked_days:
            days += 1
        return days
