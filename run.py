import json
import logging
import multiprocessing
import signal
import tempfile
from multiprocessing.connection import wait
from pathlib import Path
from threading import Thread
from time import monotonic

from rules import check_run
from scheduler import Scheduler


context = multiprocessing.get_context("spawn")


def schedule_ids(schedule):
    result = []
    for team in schedule:
        result.append([doctor.id for doctor in team])
    return result


class Control:
    def __init__(self, mode, amount, start_time):
        self.running = context.Event()
        self.running.set()
        self.stopped = context.Event()
        self.expired = context.Event()
        self.deadline = None
        self.limit = None

        if mode == "TIMEOUT":
            self.deadline = start_time + amount

        if mode == "LIMIT":
            self.limit = amount
            self.accepted = context.Value("q", 0)

    def check_time(self):
        if self.deadline is not None and monotonic() >= self.deadline:
            self.expired.set()
            self.stopped.set()

    def checkpoint(self):
        self.check_time()

        while not self.stopped.is_set():
            if self.running.wait(0.05):
                if not self.stopped.is_set():
                    return
            self.check_time()

        raise InterruptedError

    def accept_result(self):
        if self.deadline is not None:
            self.check_time()
            if self.stopped.is_set():
                raise InterruptedError

        if self.limit is not None:
            with self.accepted.get_lock():
                if self.accepted.value >= self.limit:
                    raise InterruptedError

                self.accepted.value += 1
                if self.accepted.value == self.limit:
                    self.stopped.set()


def worker(hospital, connection, control, save_limit):
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    found = 0
    last_report = monotonic()

    def checkpoint():
        nonlocal last_report
        if monotonic() - last_report >= 0.2 or not control.running.is_set():
            connection.send(("pracuje", found, scheduler.checked, None))
            last_report = monotonic()

        control.checkpoint()

    scheduler = Scheduler(hospital, checkpoint)

    try:
        while True:
            connection.send(("čeká", found, scheduler.checked, None))
            prefix = connection.recv()

            if prefix is None:
                break

            checkpoint()
            for team_ids in prefix:
                team = [hospital.doctors[doctor_id] for doctor_id in team_ids]
                scheduler.add_team(team)

            for schedule in scheduler.search():
                control.accept_result()
                found += 1

                if save_limit == "ALL" or found <= save_limit:
                    result = schedule_ids(schedule)
                    connection.send(("pracuje", found, scheduler.checked, result))

            for team_ids in prefix:
                scheduler.remove_last_team()

    except InterruptedError:
        return
    except Exception as error:
        connection.send(("chyba", found, scheduler.checked, str(error)))
    finally:
        connection.send(("hotovo", found, scheduler.checked, None))
        connection.close()


class Run:
    def __init__(self, hospital, folder="runs"):
        self.hospital = hospital
        self.folder = Path(folder)
        self.thread = None
        self.output_folder = None
        self.workers = []
        self.worker_stats = {}
        self.start_time = None
        self.end_time = None
        self.stop_reason = None
        self.saved = 0
        self.configure(hospital.config.get("run", {}))

    def configure(self, settings):
        if self.active():
            raise ValueError("Před změnou nastavení ukonči výpočet příkazem STOP.")

        self.mode, self.amount = check_run(settings)
        self.process_count = settings.get("processes", 1)
        self.save_limit = settings.get("save", 10)

    def active(self):
        return self.thread is not None and self.thread.is_alive()

    @property
    def found(self):
        total = 0
        for state, found, checked in self.worker_stats.copy().values():
            total += found
        return total

    def start(self):
        if self.active():
            raise ValueError("Výpočet už běží.")

        if not self.hospital.shifts:
            raise ValueError("Nemocnice nemá žádné směny.")

        self.folder.mkdir(parents=True, exist_ok=True)
        output_folder = Path(tempfile.mkdtemp(prefix="vypocet-", dir=self.folder))
        started_mode = self.mode
        if self.amount is not None:
            started_mode += f" {self.amount}"

        config = self.hospital.config.copy()
        config["run"] = {"mode": started_mode, "processes": self.process_count,
                         "save": self.save_limit}
        with open(output_folder / "config.json", "w", encoding="utf-8") as file:
            json.dump(config, file, ensure_ascii=False, indent=2)

        self.started_mode = started_mode
        self.output_folder = output_folder
        self.start_time = monotonic()
        self.end_time = None
        self.stop_reason = None
        self.saved = 0
        self.workers = []
        self.worker_stats = {}
        self.control = Control(self.mode, self.amount, self.start_time)
        self.thread = Thread(target=self.manage, name="Rozdělení práce")
        self.thread.start()

    def save_result(self, schedule):
        if self.save_limit != "ALL" and self.saved >= self.save_limit:
            return

        self.output.write(json.dumps(schedule, ensure_ascii=False) + "\n")
        self.output.flush()
        self.saved += 1

    def load_result(self, number):
        if number < 1 or number > self.saved:
            raise ValueError(f"Uložených rozpisů je {self.saved}.")

        path = self.output_folder / "rozpisy.jsonl"
        with open(path, encoding="utf-8") as file:
            for current, line in enumerate(file, 1):
                if current == number:
                    schedule = []
                    for team_ids in json.loads(line):
                        team = [self.hospital.doctors[key] for key in team_ids]
                        schedule.append(team)
                    return schedule

        raise ValueError("Rozpis v souboru chybí.")

    def manage(self):
        connections = {}
        logging.info("START %s %s, procesů %s, %s", self.mode, self.amount,
                     self.process_count, self.output_folder)

        try:
            path = self.output_folder / "rozpisy.jsonl"
            with open(path, "w", encoding="utf-8") as self.output:
                self.distribute(connections)

        except Exception as error:
            self.stop_reason = f"Chyba – {error}"
            logging.exception("Chyba výpočtu")

        finally:
            self.control.stopped.set()
            self.control.running.set()

            for connection in connections:
                connection.close()

            for process in self.workers:
                process.join(1)
                if process.is_alive():
                    process.terminate()
                    process.join()

                if process.exitcode != 0 and not self.stop_reason:
                    self.stop_reason = f"Chyba pracovníka PID {process.pid}"

            if self.stop_reason is None:
                if self.control.expired.is_set():
                    self.stop_reason = "Vypršel čas"
                elif self.mode == "LIMIT" and self.found == self.amount:
                    self.stop_reason = "Dosažen limit"
                else:
                    self.stop_reason = "Kompletně prohledáno"

            self.end_time = monotonic()
            logging.info("%s, nalezeno %s, uloženo %s", self.stop_reason, self.found, self.saved)

    def distribute(self, connections):
        planner = Scheduler(self.hospital, self.control.checkpoint)
        depth = min(4, len(self.hospital.shifts) // 2)
        if self.process_count == 1:
            depth = 0

        prefixes = planner.search(depth)
        for worker_number in range(self.process_count):
            self.control.check_time()
            if self.control.stopped.is_set():
                break

            parent, child = context.Pipe()
            arguments = (self.hospital, child, self.control, self.save_limit)
            process = context.Process(target=worker, args=arguments)
            process.start()
            child.close()
            self.workers.append(process)
            connections[parent] = process.pid
            self.worker_stats[process.pid] = ("startuje", 0, 0)
            logging.info("Start pracovníka %s, PID %s", worker_number + 1, process.pid)

        last_log = monotonic()

        while connections:
            self.control.check_time()

            for connection in wait(list(connections), timeout=0.05):
                pid = connections[connection]
                try:
                    state, found, checked, result = connection.recv()
                except EOFError:
                    raise RuntimeError(f"Ztraceno spojení s PID {pid}.") from None
                self.worker_stats[pid] = (state, found, checked)

                if state == "chyba":
                    raise RuntimeError(f"PID {pid} – {result}")

                if result is not None:
                    self.save_result(result)

                if state == "hotovo":
                    logging.info("Konec PID %s, týmů %s, rozpisů %s", pid, checked, found)
                    connection.close()
                    del connections[connection]

                if state == "čeká":
                    try:
                        self.control.checkpoint()
                        prefix = next(prefixes, None)
                    except InterruptedError:
                        prefix = None

                    if prefix is None:
                        connection.send(None)
                    else:
                        job = schedule_ids(prefix)
                        logging.info("PID %s, dokončeno %s týmů, přiděleno %s", pid, checked, job)
                        self.worker_stats[pid] = ("pracuje", found, checked)
                        connection.send(job)

            if monotonic() - last_log >= 5:
                logging.info("Statistika %s", self.worker_stats)
                last_log = monotonic()

    def status(self):
        if self.start_time is None:
            print("Výpočet ještě nebyl spuštěn.")
            return

        state = self.stop_reason
        if self.active():
            state = "Běží" if self.control.running.is_set() else "Pauza"

        elapsed = (self.end_time or monotonic()) - self.start_time
        print(f"{state} | {self.started_mode} | {elapsed:.2f} s")
        print(f"Nalezeno {self.found} | uloženo {self.saved} | procesů {len(self.workers)}")

        for pid, (activity, found, checked) in self.worker_stats.copy().items():
            if state == "Pauza" and activity != "hotovo":
                activity = "pauza"
            print(f"PID {pid} | {activity} | prověřeno týmů {checked} | rozpisů {found}")

        if not self.active() and self.found == 0:
            if self.stop_reason == "Kompletně prohledáno":
                print("Žádný přípustný rozpis neexistuje.")
            else:
                print("Žádný rozpis nebyl nalezen. Existence řešení zůstává otevřená.")

    def pause(self):
        if not self.active():
            raise ValueError("Výpočet neběží.")
        self.control.running.clear()
        logging.info("PAUSE")

    def resume(self):
        if not self.active():
            raise ValueError("Výpočet neběží.")
        self.control.running.set()
        logging.info("RESUME")

    def stop(self):
        if self.active():
            if not self.control.stopped.is_set():
                self.stop_reason = "Ručně ukončeno"
            self.control.stopped.set()
            self.control.running.set()
            self.thread.join()

    def restart(self):
        logging.info("RESTART")
        self.stop()
        self.start()
