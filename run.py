import json
import os
from datetime import datetime
from pathlib import Path
from threading import Lock, Thread, current_thread
from time import perf_counter, sleep

from rules import check_run
from scheduler import Scheduler
from worker import Control, Worker, context, restore_teams, schedule_ids


log_lock = Lock()


def write_log(folder, message):
    with log_lock:
        with open(folder / "hospital.log", "a", encoding="utf-8") as file:
            file.write(f"{datetime.now()} {current_thread().name} {message}\n")


def new_folder(parent, name):
    parent.mkdir(parents=True, exist_ok=True)
    number = 1
    while True:
        folder = parent / f"{name}-{os.getpid()}-{number}"
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            number += 1


class Run:
    def __init__(self, hospital, folder="runs"):
        self.hospital = hospital
        self.folder = Path(folder)
        self.thread = None
        if hospital.run_options is None:
            self.configure({})
        else:
            self.settings, self.mode, self.amount = hospital.run_options
        self.reset_stats()

    def configure(self, settings):
        if self.active():
            raise ValueError("Před změnou nastavení ukonči výpočet příkazem STOP.")
        self.settings, self.mode, self.amount = check_run(settings)

    def reset_stats(self):
        self.workers = []
        self.connections = {}
        self.worker_stats = {}
        self.start_time = None
        self.end_time = None
        self.stop_reason = None
        self.saved = 0

    def active(self):
        if self.thread is None:
            return False
        return self.thread.is_alive()

    def start(self):
        if self.active():
            raise ValueError("Výpočet už běží.")

        self.output_folder = self.prepare_folder()
        self.reset_stats()
        self.started_mode = self.settings["mode"]
        self.save_limit = self.settings["save"]
        self.start_time = perf_counter()
        self.control = Control(self.mode, self.amount, self.start_time)
        self.thread = Thread(target=self.manage, name="Rozdělení práce")
        self.thread.start()

    def pause(self):
        if not self.active():
            raise ValueError("Výpočet neběží.")
        self.control.running.clear()
        write_log(self.folder, "PAUSE")

    def resume(self):
        if not self.active():
            raise ValueError("Výpočet neběží.")
        self.control.running.set()
        write_log(self.folder, "RESUME")

    def stop(self):
        if self.active():
            if not self.control.should_stop():
                self.stop_reason = "Ručně ukončeno"
            self.control.stopped.set()
            self.control.running.set()
            self.thread.join()

    def restart(self):
        write_log(self.folder, "RESTART")
        self.stop()
        self.start()

    def manage(self):
        try:
            count = self.settings["processes"]
            write_log(self.folder, f"START {self.started_mode}, procesů {count}, {self.output_folder}")
            path = self.output_folder / "rozpisy.jsonl"
            with open(path, "w", encoding="utf-8") as file:
                self.start_workers()
                self.distribute(file)
        except Exception as error:
            self.stop_reason = f"Chyba – {error}"
        finally:
            self.finish()

    def start_workers(self):
        process_count = self.settings["processes"]
        for number in range(1, process_count + 1):
            if self.control.should_stop():
                break

            parent, child = context.Pipe()
            worker = Worker(self.hospital, child, self.control, self.save_limit)
            process = context.Process(target=worker.receive_jobs)
            process.start()
            child.close()

            pid = process.pid
            self.workers.append(process)
            self.connections[parent] = pid
            self.worker_stats[pid] = ("startuje", 0, 0)
            write_log(self.folder, f"Start pracovníka {number}, PID {pid}")

    def distribute(self, file):
        planner = Scheduler(self.hospital, self.control.wait_if_paused)
        prefix_length = 0
        if len(self.workers) > 1:
            prefix_length = min(4, self.hospital.days)
        jobs = planner.search(prefix_length)

        last_log = perf_counter()
        while self.connections:
            received = False
            for connection in list(self.connections):
                if connection.poll():
                    self.read_message(connection, jobs, file)
                    received = True
            if not received:
                sleep(0.01)

            if perf_counter() - last_log >= 5:
                write_log(self.folder, f"Statistika {self.worker_stats}")
                last_log = perf_counter()

    def read_message(self, connection, jobs, file):
        pid = self.connections[connection]
        try:
            state, found, checked, result = connection.recv()
        except EOFError:
            raise RuntimeError(f"Ztraceno spojení s PID {pid}.") from None

        if state == "čeká":
            job = self.next_job(jobs)
            if job is not None:
                write_log(self.folder, f"PID {pid}, prověřeno týmů {checked}, přiděleno {job}")
                state = "pracuje"
            connection.send(job)
        elif state == "hotovo":
            write_log(self.folder, f"Konec PID {pid}, týmů {checked}, rozpisů {found}")
            connection.close()
            del self.connections[connection]

        self.worker_stats[pid] = (state, found, checked)
        if state == "chyba":
            raise RuntimeError(f"PID {pid} – {result}")
        if result is not None:
            self.save_result(file, result)

    def next_job(self, jobs):
        try:
            self.control.wait_if_paused()
            job = next(jobs)
            return schedule_ids(job)
        except (StopIteration, InterruptedError):
            return None

    def finish(self):
        time_expired = self.control.time_is_up()
        self.control.stopped.set()
        for connection in self.connections:
            connection.close()
        for process in self.workers:
            process.join(1)
            if process.is_alive():
                process.terminate()
                process.join()
            if process.exitcode != 0 and self.stop_reason is None:
                self.stop_reason = f"Chyba pracovníka PID {process.pid}"

        if self.stop_reason is None:
            if time_expired:
                self.stop_reason = "Vypršel čas"
            elif self.mode == "LIMIT" and self.found == self.amount:
                self.stop_reason = "Dosažen limit"
            else:
                self.stop_reason = "Kompletně prohledáno"

        self.end_time = perf_counter()
        write_log(self.folder, f"{self.stop_reason}, nalezeno {self.found}, uloženo {self.saved}")

    def prepare_folder(self):
        folder = new_folder(self.folder, "vypocet")
        config = self.hospital.config.copy()
        config["run"] = self.settings
        with open(folder / "config.json", "w", encoding="utf-8") as file:
            json.dump(config, file, ensure_ascii=False, indent=2)
        return folder

    def save_result(self, file, schedule):
        if self.save_limit != "ALL" and self.saved >= self.save_limit:
            return
        file.write(json.dumps(schedule, ensure_ascii=False) + "\n")
        file.flush()
        self.saved += 1

    def load_result(self, number):
        if number < 1 or number > self.saved:
            raise ValueError(f"Uložených rozpisů je {self.saved}.")

        path = self.output_folder / "rozpisy.jsonl"
        with open(path, encoding="utf-8") as file:
            current = 0
            for line in file:
                current += 1
                if current == number:
                    schedule = json.loads(line)
                    return restore_teams(self.hospital, schedule)
        raise ValueError("Rozpis v souboru chybí.")

    @property
    def found(self):
        stats = self.worker_stats.copy()
        total = 0
        for pid in stats:
            state, found, checked = stats[pid]
            total += found
        return total

    def status(self):
        if self.start_time is None:
            print("Výpočet ještě nebyl spuštěn.")
            return

        state = self.stop_reason
        if self.active():
            if self.control.running.is_set():
                state = "Běží"
            else:
                state = "Pauza"

        if self.end_time is None:
            elapsed = perf_counter() - self.start_time
        else:
            elapsed = self.end_time - self.start_time

        print(f"{state} | {self.started_mode} | {elapsed:.2f} s")
        print(f"Nalezeno {self.found} | uloženo {self.saved} | procesů {len(self.workers)}")

        stats = self.worker_stats.copy()
        for pid in stats:
            activity, found, checked = stats[pid]
            if state == "Pauza" and activity != "hotovo":
                activity = "pauza"
            print(f"PID {pid} | {activity} | prověřeno týmů {checked} | rozpisů {found}")

        if not self.active() and self.found == 0:
            if self.stop_reason == "Kompletně prohledáno":
                print("Žádný přípustný rozpis neexistuje.")
            else:
                print("Žádný rozpis nebyl nalezen. Existence řešení zůstává otevřená.")
