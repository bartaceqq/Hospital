from datetime import date, timedelta
from math import isfinite


LIMITS = [
    "min_shifts", "max_shifts", "max_shifts_per_day",
    "min_shifts_per_week", "max_shifts_per_week", "min_day_shifts_per_week",
    "min_day_shifts", "max_day_shifts", "min_night_shifts", "max_night_shifts",
    "max_repeating_days", "min_rest_hours"
]
FLAGS = ["no_day_after_night", "no_repeating_nights"]
CALENDAR_KEYS = ["date", "from", "to", "weekdays", "shift", "except_last"]
WEEKDAYS = ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"]


def check_keys(data, allowed, required=()):
    if not isinstance(data, dict):
        raise ValueError("Očekávám objekt JSON.")
    for key in required:
        if key not in data:
            raise ValueError(f"V konfiguraci chybí {key}.")
    for key in data:
        if key not in allowed and key not in required:
            raise ValueError(f"Neznámý parametr {key}.")


def check_number(number, name, minimum=0, maximum=None):
    if type(number) is not int or number < minimum:
        raise ValueError(f"{name} musí být celé číslo alespoň {minimum}.")
    if maximum is not None and number > maximum:
        raise ValueError(f"{name} může být nejvýše {maximum}.")


def check_text(text, name):
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"{name} musí být neprázdný text.")


def read_list(data, key):
    items = data.get(key, [])
    if not isinstance(items, list):
        raise ValueError(f"{key} musí být seznam.")
    return items


def read_date(text):
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        raise ValueError(f"Neplatné datum {text}. Použij RRRR-MM-DD.") from None


def check_limits(data):
    for name in data:
        value = data[name]
        if name in LIMITS and value is not None:
            check_number(value, name)
        if name in FLAGS and type(value) is not bool:
            raise ValueError(f"{name} musí být true nebo false.")


def check_run(settings):
    options = {"mode": "ALL", "processes": 1, "save": 10}
    check_keys(settings, options)

    for key in settings:
        options[key] = settings[key]

    check_number(options["processes"], "Počet procesů", 1, 64)
    if options["save"] != "ALL":
        check_number(options["save"], "Počet uložených rozpisů")

    check_text(options["mode"], "Režim")
    options["mode"] = options["mode"].strip().upper()
    mode, amount = read_mode(options["mode"])
    return options, mode, amount


def read_mode(text):
    if text == "ALL":
        return "ALL", None

    parts = text.split()
    if len(parts) != 2:
        raise ValueError("Použij ALL, LIMIT 10 nebo TIMEOUT 5.")

    mode = parts[0]
    value = parts[1]

    if mode == "LIMIT":
        if not value.isdecimal():
            raise ValueError("LIMIT vyžaduje kladné celé číslo.")
        limit = int(value)
        check_number(limit, "Limit", 1, 2 ** 63 - 1)
        return "LIMIT", limit

    if mode == "TIMEOUT":
        try:
            seconds = float(value)
        except ValueError:
            raise ValueError("Čas zadej v sekundách, například TIMEOUT 2.5.") from None
        if not isfinite(seconds) or seconds <= 0:
            raise ValueError("Čas musí být kladné konečné číslo.")
        return "TIMEOUT", seconds

    raise ValueError("Neznámý režim. Použij ALL, LIMIT nebo TIMEOUT.")


def read_interval(rule):
    if "date" in rule:
        if "from" in rule or "to" in rule:
            raise ValueError("Použij buď date, nebo interval from a to.")
        day = read_date(rule["date"])
        return day, day

    first_day = date.min
    last_day = date.max
    if "from" in rule:
        first_day = read_date(rule["from"])
    if "to" in rule:
        last_day = read_date(rule["to"])
    if first_day > last_day:
        raise ValueError("Začátek období je po jeho konci.")
    return first_day, last_day


def matching_shifts(shifts, rule):
    first_day, last_day = read_interval(rule)
    weekdays = rule.get("weekdays", [1, 2, 3, 4, 5, 6, 7])
    except_last = rule.get("except_last", False)

    if not isinstance(weekdays, list) or not weekdays:
        raise ValueError("weekdays musí být seznam dnů od 1 do 7.")
    for day_number in weekdays:
        check_number(day_number, "Den v týdnu", 1, 7)

    if "shift" in rule and rule["shift"] not in ("day", "night"):
        raise ValueError("Směna musí být day nebo night.")
    if type(except_last) is not bool:
        raise ValueError("except_last musí být true nebo false.")

    for shift in shifts:
        day = shift.date
        if day < first_day or day > last_day:
            continue
        if day.isoweekday() not in weekdays:
            continue
        if "shift" in rule and rule["shift"] != shift.shift_type:
            continue
        if except_last:
            if (date.max - day).days < 7:
                continue
            next_week = day + timedelta(days=7)
            if next_week.month != day.month:
                continue
        yield shift
