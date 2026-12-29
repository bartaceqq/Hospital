from calendar import monthrange
from datetime import date
from math import isfinite


LIMITS = [
    "min_shifts", "max_shifts", "max_shifts_per_day",
    "min_shifts_per_week", "max_shifts_per_week", "min_day_shifts_per_week",
    "min_day_shifts", "max_day_shifts", "min_night_shifts", "max_night_shifts",
    "max_consecutive_days", "min_rest_hours"
]

FLAGS = ["no_day_after_night", "no_consecutive_nights"]
CALENDAR_KEYS = ["date", "from", "to", "weekdays", "shift", "except_last"]
WEEKDAYS = ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"]


def check_keys(data, allowed):
    if not isinstance(data, dict):
        raise ValueError("Očekávám objekt JSON.")

    for key in data:
        if key not in allowed:
            raise ValueError(f"Neznámý parametr {key}.")


def check_number(number, name, minimum=0):
    if type(number) is not int or number < minimum:
        raise ValueError(f"{name} musí být celé číslo alespoň {minimum}.")


def check_text(text, name):
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"{name} musí být neprázdný text.")


def read_list(data, key):
    items = data.get(key, [])

    if not isinstance(items, list):
        raise ValueError(f"{key} musí být seznam.")

    return items


def read_date(text):
    check_text(text, "Datum")

    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"Neplatné datum {text}. Použij RRRR-MM-DD.") from None


def check_limits(data):
    for name in LIMITS:
        if data.get(name) is not None:
            check_number(data[name], name)

    for name in FLAGS:
        if name in data and type(data[name]) is not bool:
            raise ValueError(f"{name} musí být true nebo false.")


def check_run(settings):
    check_keys(settings, ["processes", "mode", "save"])

    processes = settings.get("processes", 1)
    check_number(processes, "Počet procesů", 1)
    if processes > 64:
        raise ValueError("Použij nejvýše 64 procesů.")

    save = settings.get("save", 10)
    if save != "ALL":
        check_number(save, "Počet uložených rozpisů")

    mode = settings.get("mode", "ALL")
    check_text(mode, "Režim")
    parts = mode.upper().split()

    if parts == ["ALL"]:
        return "ALL", None

    if len(parts) == 2:
        if parts[0] == "LIMIT" and parts[1].isdecimal():
            limit = int(parts[1])
            if 0 < limit < 2 ** 63:
                return "LIMIT", limit

        if parts[0] == "TIMEOUT":
            try:
                seconds = float(parts[1])
            except ValueError:
                seconds = 0

            if isfinite(seconds) and seconds > 0:
                return "TIMEOUT", seconds

    raise ValueError("Použij ALL, LIMIT 10 nebo TIMEOUT 5. Číslo musí být kladné.")


def matching_shifts(shifts, rule):
    first_day = read_date(rule.get("from", "0001-01-01"))
    last_day = read_date(rule.get("to", "9999-12-31"))

    if first_day > last_day:
        raise ValueError("Začátek období musí být před jeho koncem nebo v tentýž den.")

    if "date" in rule:
        if "from" in rule or "to" in rule:
            raise ValueError("Použij buď date, nebo interval from a to.")
        first_day = read_date(rule["date"])
        last_day = first_day

    weekdays = rule.get("weekdays", [1, 2, 3, 4, 5, 6, 7])
    if not isinstance(weekdays, list) or not weekdays:
        raise ValueError("weekdays musí být seznam dnů od 1 do 7.")

    for day in weekdays:
        if type(day) is not int or day not in range(1, 8):
            raise ValueError("Dny v týdnu jsou čísla 1 až 7.")

    if "shift" in rule and rule["shift"] not in ("day", "night"):
        raise ValueError("Směna musí být day nebo night.")

    if type(rule.get("except_last", False)) is not bool:
        raise ValueError("except_last musí být true nebo false.")

    for shift in shifts:
        day = shift.date

        if day < first_day or day > last_day:
            continue

        if day.isoweekday() not in weekdays:
            continue

        if "shift" in rule and rule["shift"] != shift.shift_type:
            continue

        if rule.get("except_last", False):
            days_in_month = monthrange(day.year, day.month)[1]
            if day.day + 7 > days_in_month:
                continue

        yield shift
