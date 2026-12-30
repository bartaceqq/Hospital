import multiprocessing
from time import perf_counter

from scheduler import Scheduler


context = multiprocessing.get_context("spawn")


def schedule_ids(schedule):
    result = []
    for team in schedule:
        team_ids = []
        for doctor in team:
            team_ids.append(doctor.id)
        result.append(team_ids)
    return result


def restore_teams(hospital, schedule):
    teams = []
    for team_ids in schedule:
        team = []
        for doctor_id in team_ids:
            doctor = hospital.doctors[doctor_id]
            team.append(doctor)
        teams.append(team)
    return teams


class Control:
    def __init__(self, mode, amount, start_time):
        self.running = context.Event()
        self.running.set()
        self.stopped = context.Event()
        self.remaining = None
        self.deadline = None

        if mode == "LIMIT":
            self.remaining = context.Value("q", amount)
        if mode == "TIMEOUT":
            self.deadline = start_time + amount

    def time_is_up(self):
        if self.deadline is None:
            return False
        return perf_counter() >= self.deadline

    def should_stop(self):
        return self.stopped.is_set() or self.time_is_up()

    def wait_if_paused(self):
        while True:
            running = self.running.wait(0.05)
            if self.should_stop():
                raise InterruptedError
            if running:
                return

    def accept_result(self):
        if self.time_is_up():
            raise InterruptedError
        if self.remaining is None:
            return

        with self.remaining.get_lock():
            if self.remaining.value == 0:
                raise InterruptedError
            self.remaining.value -= 1
            if self.remaining.value == 0:
                self.stopped.set()


class Worker:
    def __init__(self, hospital, connection, control, save_limit):
        self.hospital = hospital
        self.connection = connection
        self.control = control
        self.save_limit = save_limit
        self.found = 0

    def receive_jobs(self):
        self.scheduler = Scheduler(self.hospital, self.checkpoint)
        self.last_report = perf_counter()
        try:
            while True:
                self.send_message("čeká")
                job = self.connection.recv()
                if job is None:
                    break
                self.search_job(job)
            self.send_message("hotovo")
        except (InterruptedError, KeyboardInterrupt):
            self.send_message("hotovo")
        except Exception as error:
            self.send_message("chyba", str(error))
        finally:
            self.connection.close()

    def search_job(self, job):
        for team in restore_teams(self.hospital, job):
            self.scheduler.add_team(team)

        for schedule in self.scheduler.search():
            self.control.accept_result()
            self.found += 1
            if self.save_limit == "ALL" or self.found <= self.save_limit:
                result = schedule_ids(schedule)
                self.send_message("pracuje", result)

        for team in job:
            self.scheduler.remove_last_team()

    def send_message(self, state, result=None):
        message = (state, self.found, self.scheduler.checked, result)
        self.connection.send(message)

    def checkpoint(self):
        elapsed = perf_counter() - self.last_report
        if elapsed >= 0.2 or not self.control.running.is_set():
            self.send_message("pracuje")
            self.last_report = perf_counter()
        self.control.wait_if_paused()
