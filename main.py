import json
from pathlib import Path

from hospital import Hospital
from rules import WEEKDAYS
from run import Run, new_folder, write_log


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
STAZISTA                Přidat, změnit nebo odebrat stážistu
HELP / EXIT             Menu / ukončit program
"""


def show_team(label, team):
    names = []
    has_intern = False
    for doctor in team:
        names.append(str(doctor))
        if doctor.intern:
            has_intern = True

    if not has_intern:
        print(label, ", ".join(names) or "—")
        return

    print(label)
    for doctor in team:
        print("    ", doctor)
        if doctor.intern:
            print("       Stážista:", doctor.intern)


def set_intern(hospital):
    for doctor in hospital.doctors.values():
        print(doctor, "| Stážista:", doctor.intern or "—")

    selected = input("ID školitele > ").strip()
    for person in hospital.config["doctors"]:
        if str(person["id"]) == selected:
            doctor = hospital.doctors[person["id"]]
            name = input("Jméno stážisty (Enter pro odebrání) > ").strip()
            if name == "":
                doctor.intern = None
            else:
                doctor.intern = name
            person["intern"] = doctor.intern
            print(doctor, "| Stážista:", doctor.intern or "—")
            return
    raise ValueError("Lékař s tímto ID neexistuje.")


def show_schedule(run, number):
    schedule = run.load_result(number)
    print(f"\nROZPIS {number}")
    for day in range(run.hospital.days):
        day_id = day * 2
        date = run.hospital.shifts[day_id].date
        print(f"{date:%d.%m.%Y}  {WEEKDAYS[date.weekday()]}")
        show_team("  Denní  ", schedule[day_id])
        show_team("  Noční  ", schedule[day_id + 1])


def settings(run):
    if run.active():
        raise ValueError("Nejdřív použij STOP.")

    processes = int(input("Počet procesů > "))
    mode = input("ALL, LIMIT počet nebo TIMEOUT sekundy > ").strip().upper()
    save = input("Kolik uložit (0, počet nebo ALL) > ").strip().upper()
    if save != "ALL":
        save = int(save)

    run.configure({"processes": processes, "mode": mode, "save": save})
    run.hospital.config["run"] = run.settings
    print("Nastavení změněno pro další spuštění.")


def handle_command(run, command, argument):
    if command == "SHOW":
        print(json.dumps(run.hospital.config, ensure_ascii=False, indent=2))
    elif command == "SET":
        settings(run)
    elif command in ("START", "RESTART"):
        if command == "RESTART":
            run.restart()
        else:
            run.start()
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
        if argument == "":
            argument = "1"
        show_schedule(run, int(argument))
    elif command in ("STAZISTA", "STÁŽISTA"):
        set_intern(run.hospital)
    else:
        print("Neznámý příkaz. Menu zobrazíš pomocí HELP.")


def main():
    folder = new_folder(Path("runs"), "hospital")
    write_log(folder, "Spuštění aplikace")
    print(MENU)
    print("Složka výsledků a logů", folder)
    run = None

    try:
        while True:
            line = input("\nHospital > ").strip()
            command, space, argument = line.partition(" ")
            command = command.upper()
            if command == "EXIT":
                break

            try:
                if command == "HELP" or not command:
                    print(MENU)
                elif command == "LOAD":
                    path = argument.strip()
                    if path == "":
                        path = input("Cesta k JSON > ").strip()
                    hospital = Hospital()
                    hospital.load_config(path)
                    new_run = Run(hospital, folder)
                    if run:
                        run.stop()
                    run = new_run
                    write_log(folder, f"LOAD {path}")
                    print(f"Lékařů {len(hospital.doctors)} | dní {hospital.days}")
                    options = run.settings
                    print(options["mode"], "| procesů", options["processes"],
                          "| uložit", options["save"])
                elif run is None:
                    print("Nejdřív načti nemocnici příkazem LOAD.")
                else:
                    handle_command(run, command, argument.strip())
            except json.JSONDecodeError as error:
                print(f"Neplatný JSON na řádku {error.lineno}, sloupec {error.colno}.")
                write_log(folder, f"Neplatný JSON {error}")
            except (ValueError, OSError) as error:
                print("Chyba –", error)
                write_log(folder, f"Chyba {error}")

    except (EOFError, KeyboardInterrupt):
        print()
    finally:
        if run:
            run.stop()
        write_log(folder, "Konec aplikace")


if __name__ == "__main__":
    main()
