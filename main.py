import json
import logging
import random
import tempfile
from pathlib import Path

from hospital import Hospital
from rules import WEEKDAYS, read_date
from run import Run
from scheduler import Scheduler


MENU = """
=========== PLÁNOVÁNÍ SLUŽEB LÉKAŘŮ ===========
LOAD configs/VO1.json   Načíst nemocnici
SHOW                    Zobrazit konfiguraci
SET                     Nastavit výpočet a ukládání
START                   Spustit výpočet
STATUS                  Zobrazit postup nebo konečný výsledek
PAUSE / RESUME          Pozastavit / pokračovat
STOP / RESTART          Zastavit / začít znovu
RESULT 1                Zobrazit uložený rozpis
NAHRADNIK               Najít náhradu za lékaře
POTRESTAT               Vylosovat žertovný trest
HELP / EXIT             Menu / ukončit program
"""


def doctor_name(doctor):
    name = f"{doctor.name} {doctor.surname}".strip()
    return f"{name} [{doctor.id}]"


def team_names(team):
    names = []
    for doctor in team:
        names.append(doctor_name(doctor))

    return ", ".join(names) or "—"


def show_schedule(hospital, schedule, number):
    print(f"\nROZPIS {number}")

    for day in range(hospital.days):
        day_id = day * 2
        date = hospital.shifts[day_id].date
        print(f"{date:%d.%m.%Y}  {WEEKDAYS[date.weekday()]}")
        print("  Denní  ", team_names(schedule[day_id]))
        print("  Noční  ", team_names(schedule[day_id + 1]))


def choose_doctor(team):
    print(team_names(team))
    selected = input("ID lékaře > ").strip()

    for doctor in team:
        if str(doctor.id) == selected:
            return doctor

    raise ValueError("Lékař v seznamu není.")


def find_replacement(run):
    if not run.saved:
        raise ValueError("Nejprve ulož alespoň jeden rozpis.")

    number = int(input(f"Číslo rozpisu (1 až {run.saved}) > "))
    schedule = run.load_result(number)
    hospital = run.hospital
    show_schedule(hospital, schedule, number)

    date = read_date(input("Datum RRRR-MM-DD > ").strip())
    day = (date - hospital.start_date).days

    if day < 0 or day >= hospital.days:
        raise ValueError("Datum je mimo plánované období.")

    shift_type = input("D = denní, N = noční > ").strip().upper()
    if shift_type not in ("D", "N"):
        raise ValueError("Zadej D nebo N.")

    shift_id = day * 2
    if shift_type == "N":
        shift_id += 1

    if not schedule[shift_id]:
        raise ValueError("Na směně nikdo neslouží.")

    doctor = choose_doctor(schedule[shift_id])
    scheduler = Scheduler(hospital)
    replacements = scheduler.find_replacements(schedule, shift_id, doctor.id)

    if replacements:
        print("Možní náhradníci —", team_names(replacements))
    else:
        print("Přímá náhrada při zachování ostatních služeb neexistuje.")


def punish(hospital):
    print("SIMULACE – žertovný trest bez skutečných následků")
    doctor = choose_doctor(hospital.doctors.values())
    reason = input("Co lékař provedl? > ").strip()

    if not reason:
        raise ValueError("Zadej důvod trestu.")

    fine = random.randint(1, 999)
    punishments = [
        f"Z platu se strhává {fine} Kč na opravu nemocničního kávovaru.",
        "Následující tři služby musí ručně otáčet kolečkem na myši primáře.",
        "Ukládá se povinnost změřit krevní tlak všem židlím v čekárně.",
        "Na týden se zabavuje právo používat kolečka u kancelářské židle."
    ]

    print(f"Lékař {doctor_name(doctor)} byl informován o trestu za přestupek „{reason}“.")
    print(random.choice(punishments))
    print("Jde o vtip. Nikomu se nic neodeslalo ani nestrhlo.")


def settings():
    processes = int(input("Počet procesů > "))
    mode = input("ALL, LIMIT počet nebo TIMEOUT sekundy > ").strip().upper()
    save = input("Kolik uložit (0, počet nebo ALL) > ").strip().upper()

    if save != "ALL":
        save = int(save)

    return {"processes": processes, "mode": mode, "save": save}


def main():
    Path("runs").mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="hospital-", dir="runs"))
    logging.basicConfig(filename=folder / "hospital.log", encoding="utf-8",
                        level=logging.INFO, format="%(asctime)s %(threadName)s %(message)s")
    logging.info("Spuštění aplikace")
    print(MENU)
    print("Složka výsledků a logů", folder)
    run = None

    try:
        while True:
            try:
                line = input("\nHospital > ").strip()
                command, space, argument = line.partition(" ")
                command = command.upper()
                argument = argument.strip()

                if command == "EXIT":
                    break

                if command == "HELP" or not command:
                    print(MENU)
                    continue

                if command == "LOAD":
                    path = argument or input("Cesta k JSON > ").strip()
                    hospital = Hospital()
                    hospital.load_config(path)
                    new_run = Run(hospital, folder)

                    if run:
                        run.stop()

                    run = new_run
                    logging.info("LOAD %s", path)
                    print(f"Načteno {len(hospital.doctors)} lékařů, {hospital.days} dní.")
                    print("Nastavení", hospital.config.get("run", "ALL, 1 proces, uložit 10"))
                    continue

                if run is None:
                    print("Nejdřív načti nemocnici příkazem LOAD.")
                    continue

                if command == "SHOW":
                    print(json.dumps(run.hospital.config, ensure_ascii=False, indent=2))
                elif command == "SET":
                    if run.active():
                        raise ValueError("Nejdřív použij STOP.")
                    options = settings()
                    run.configure(options)
                    run.hospital.config["run"] = options
                    print("Nastavení změněno pro další spuštění.")
                elif command in ("START", "RESTART"):
                    if command == "START":
                        run.start()
                    else:
                        run.restart()
                    print("Spuštěno. Průběh i výsledek zobrazíš příkazem STATUS.")
                    print("Ukládám do", run.output_folder)
                elif command == "STATUS":
                    run.status()
                elif command == "PAUSE":
                    run.pause()
                    print("Pozastaveno. Časový limit běží dál.")
                elif command == "RESUME":
                    run.resume()
                    print("Výpočet pokračuje.")
                elif command == "STOP":
                    run.stop()
                    run.status()
                elif command == "RESULT":
                    number = int(argument or "1")
                    show_schedule(run.hospital, run.load_result(number), number)
                elif command in ("NAHRADNIK", "NÁHRADNÍK"):
                    find_replacement(run)
                elif command == "POTRESTAT":
                    punish(run.hospital)
                else:
                    print("Neznámý příkaz. Menu zobrazíš pomocí HELP.")

            except json.JSONDecodeError as error:
                print(f"Neplatný JSON na řádku {error.lineno}, sloupec {error.colno}.")
                logging.warning("Neplatný JSON %s", error)
            except (ValueError, OSError) as error:
                print("Chyba –", error)
                logging.warning("Chyba %s", error)

    except (EOFError, KeyboardInterrupt):
        print()
    finally:
        if run:
            run.stop()
        logging.info("Konec aplikace")


if __name__ == "__main__":
    main()
