from itertools import combinations

from doctor import Doctor


class Scheduler:
    def __init__(self, hospital, checkpoint=None):
        self.hospital = hospital
        self.schedule = []
        self.history = {}
        self.checked = 0
        self.checkpoint = checkpoint

    def count_shifts(self, shift_ids, shift_type=None, start_shift_id=0):
        if shift_type is None and start_shift_id <= 0:
            return len(shift_ids)

        count = 0

        for shift_id in shift_ids:
            if shift_id < start_shift_id:
                continue

            shift = self.hospital.shifts[shift_id]

            if shift_type is None or shift.shift_type == shift_type:
                count += 1

        return count

    def count_weekly_shifts(self, shift_ids, shift, shift_type=None):
        day_number = shift.id // 2
        days_since_monday = shift.date.weekday()
        monday = day_number - days_since_monday

        return self.count_shifts(shift_ids, shift_type, start_shift_id=monday * 2)

    def has_reached_shift_limit(self, doctor, shift):
        shift_ids = self.history.get(doctor.id, [])

        if doctor.max_shifts is not None:
            if len(shift_ids) >= doctor.max_shifts:
                return True

        if doctor.max_shifts_per_day == 0:
            return True

        if doctor.max_shifts_per_day == 1 and shift.shift_type == "night":
            day_shift_id = shift.id - 1
            if day_shift_id in shift_ids:
                return True

        if doctor.max_shifts_per_week is not None:
            shifts_this_week = self.count_weekly_shifts(shift_ids, shift)

            if shifts_this_week >= doctor.max_shifts_per_week:
                return True

        if shift.shift_type == "day" and doctor.max_day_shifts is not None:
            day_shifts = self.count_shifts(shift_ids, "day")

            if day_shifts >= doctor.max_day_shifts:
                return True

        if shift.shift_type == "night" and doctor.max_night_shifts is not None:
            night_shifts = self.count_shifts(shift_ids, "night")

            if night_shifts >= doctor.max_night_shifts:
                return True

        return False

    def count_consecutive_days(self, shift_ids, shift):
        worked_days = set()

        for shift_id in shift_ids:
            day_number = shift_id // 2
            worked_days.add(day_number)

        current_day = shift.id // 2
        previous_day = current_day - 1
        consecutive_days = 1

        while previous_day in worked_days:
            consecutive_days += 1
            previous_day -= 1

        return consecutive_days

    def can_work(self, doctor, shift):
        if not doctor.is_available(shift):
            return False

        if self.has_reached_shift_limit(doctor, shift):
            return False

        shift_ids = self.history.get(doctor.id, [])

        if doctor.no_day_after_night and shift.shift_type == "day":
            previous_night_id = shift.id - 1

            if previous_night_id in shift_ids:
                return False

        if doctor.no_consecutive_nights and shift.shift_type == "night":
            previous_night_id = shift.id - 2

            if previous_night_id in shift_ids:
                return False

        if doctor.min_rest_hours is not None and shift_ids:
            last_shift_id = shift_ids[-1]
            shifts_between = shift.id - last_shift_id - 1
            rest_hours = shifts_between * shift.duration_hours

            if rest_hours < doctor.min_rest_hours:
                return False

        if doctor.max_consecutive_days is not None:
            consecutive_days = self.count_consecutive_days(shift_ids, shift)

            if consecutive_days > doctor.max_consecutive_days:
                return False

        return True

    def find_teams(self, shift):
        preferred_doctors = []
        other_doctors = []

        for doctor in self.hospital.doctors.values():
            if self.checkpoint and len(self.hospital.doctors) > 256:
                self.checkpoint()

            if not self.can_work(doctor, shift):
                continue

            if doctor.preferred_shift == shift.shift_type:
                preferred_doctors.append(doctor)
            else:
                other_doctors.append(doctor)

        available_doctors = preferred_doctors + other_doctors

        for team in combinations(available_doctors, shift.required_doctors):
            self.checked += 1
            if self.checkpoint and self.checked % 256 == 0:
                self.checkpoint()

            if shift.required_qualifications and not shift.has_enough_specialists(team):
                continue

            if not shift.can_work_together(team):
                continue

            yield team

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
            shift_ids = self.history[doctor.id]
            shift_ids.pop()

            if not shift_ids:
                del self.history[doctor.id]

    def meets_weekly_minimums(self, doctor, shift):
        shift_ids = self.history.get(doctor.id, [])

        if doctor.min_shifts_per_week is not None:
            shifts_this_week = self.count_weekly_shifts(shift_ids, shift)

            if shifts_this_week < doctor.min_shifts_per_week:
                return False

        if doctor.min_day_shifts_per_week is not None:
            day_shifts_this_week = self.count_weekly_shifts(shift_ids, shift, "day")

            if day_shifts_this_week < doctor.min_day_shifts_per_week:
                return False

        return True

    def meets_period_minimums(self, doctor):
        shift_ids = self.history.get(doctor.id, [])

        if doctor.min_shifts is not None:
            if len(shift_ids) < doctor.min_shifts:
                return False

        if doctor.min_day_shifts is not None:
            day_shifts = self.count_shifts(shift_ids, "day")

            if day_shifts < doctor.min_day_shifts:
                return False

        if doctor.min_night_shifts is not None:
            night_shifts = self.count_shifts(shift_ids, "night")

            if night_shifts < doctor.min_night_shifts:
                return False

        return True

    def meets_minimums(self, shift):
        is_sunday = shift.date.weekday() == 6
        end_of_week = is_sunday and shift.shift_type == "night"
        end_of_schedule = shift.id == len(self.hospital.shifts) - 1

        if not end_of_week and not end_of_schedule:
            return True

        for doctor in self.hospital.doctors.values():
            if not self.meets_weekly_minimums(doctor, shift):
                return False

            if end_of_schedule and not self.meets_period_minimums(doctor):
                return False

        return True

    def search(self, depth=None):
        if not self.schedule and not self.hospital.has_enough_doctors():
            return

        next_shift_id = len(self.schedule)

        if next_shift_id == len(self.hospital.shifts) or next_shift_id == depth:
            yield self.schedule.copy()
            return

        shift = self.hospital.shifts[next_shift_id]

        for team in self.find_teams(shift):
            self.add_team(team)

            try:
                if self.meets_minimums(shift):
                    yield from self.search(depth)
            finally:
                self.remove_last_team()

    def is_valid(self, schedule):
        if not isinstance(schedule, (list, tuple)):
            return False

        if len(schedule) != len(self.hospital.shifts):
            return False

        checker = Scheduler(self.hospital)

        for shift in self.hospital.shifts:
            team = schedule[shift.id]

            if not isinstance(team, (list, tuple)):
                return False

            if len(team) != shift.required_doctors:
                return False

            checked_team = []

            for member in team:
                if not isinstance(member, Doctor):
                    return False

                doctor = self.hospital.doctors.get(member.id)

                if doctor is None or doctor in checked_team:
                    return False

                if not checker.can_work(doctor, shift):
                    return False

                checked_team.append(doctor)

            if not shift.has_enough_specialists(checked_team):
                return False

            if not shift.can_work_together(checked_team):
                return False

            checker.add_team(checked_team)

            if not checker.meets_minimums(shift):
                return False

        return True

    def find_replacements(self, schedule, shift_id, doctor_id):
        if not isinstance(schedule, (list, tuple)) or len(schedule) != len(self.hospital.shifts):
            raise ValueError("Rozpis musí obsahovat všechny směny.")

        if type(shift_id) is not int or shift_id < 0 or shift_id >= len(schedule):
            raise ValueError("Neplatné číslo směny.")

        if doctor_id not in self.hospital.doctors:
            raise ValueError("Lékař v nemocnici neexistuje.")

        team = schedule[shift_id]
        team_ids = []

        for doctor in team:
            team_ids.append(doctor.id)

        if doctor_id not in team_ids:
            raise ValueError("Vybraný lékař na této směně neslouží.")

        position = team_ids.index(doctor_id)
        new_schedule = list(schedule)
        new_team = list(team)
        new_schedule[shift_id] = new_team

        replacements = []

        for candidate in self.hospital.doctors.values():
            if candidate.id in team_ids:
                continue

            new_team[position] = candidate

            if self.is_valid(new_schedule):
                replacements.append(candidate)

        return replacements
