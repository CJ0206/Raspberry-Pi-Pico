# Settings: defaults, checking, and saving to settings.json on the Pico.
import json
import os

FILE = "settings.json"


def defaults():
    work = [{"on": d < 5, "start": 540, "end": 1020} for d in range(7)]  # Mon-Fri 09:00-17:00
    return {
        "tz_mode": "auto",           # "auto" or "manual"
        "zone": "Europe/London",     # used until detection has worked once
        "date_order": "DMY",         # "DMY", "MDY" or "YMD"
        "year_digits": 4,            # 4 or 2
        "hours": 24,                 # 24 or 12
        "seconds": "clock",          # "clock", "counter" or "none" - never both
        "before_work": "up",         # "up", "left" or "since"
        "days": work,                # Monday first; times are minutes after midnight
        "flash": False,              # flash the backlight at work time and home time
        "show_ip": False,            # last part of the IP address, top right
        "light_auto": True,          # turn the backlight off overnight
        "light_off": 1380,           # 23:00
        "light_on": 450,             # 07:30
    }


CHOICES = {
    "tz_mode": ("auto", "manual"),
    "date_order": ("DMY", "MDY", "YMD"),
    "year_digits": (4, 2),
    "hours": (24, 12),
    "seconds": ("clock", "counter", "none"),
    "before_work": ("up", "left", "since"),
    "light_auto": (True, False),
    "flash": (True, False),
    "show_ip": (True, False),
}


def _minutes(v):
    return type(v) is int and 0 <= v < 1440


def check(new, base):
    # Merge new values into a copy of base. Raises ValueError on anything odd.
    if not isinstance(new, dict):
        raise ValueError("Settings must be an object")
    out = dict(base)
    for k, v in new.items():
        if k in CHOICES:
            if not any(v == c and type(v) is type(c) for c in CHOICES[k]):
                raise ValueError("Bad value for " + k)
        elif k in ("light_off", "light_on"):
            if not _minutes(v):
                raise ValueError("Bad value for " + k)
        elif k == "zone":
            if not isinstance(v, str) or len(v) > 40:
                raise ValueError("Bad time zone")
        elif k == "days":
            if not isinstance(v, list) or len(v) != 7:
                raise ValueError("Seven days are needed")
            days = []
            for d in v:
                if (not isinstance(d, dict) or type(d.get("on")) is not bool
                        or not _minutes(d.get("start")) or not _minutes(d.get("end"))):
                    raise ValueError("Bad working hours")
                if d["on"] and d["start"] == d["end"]:
                    raise ValueError("Start and finish cannot be the same time")
                days.append({"on": d["on"], "start": d["start"], "end": d["end"]})
            v = days
        else:
            continue  # ignore anything unknown
        out[k] = v
    return out


def load():
    s = defaults()
    try:
        with open(FILE) as f:
            return check(json.load(f), s)
    except OSError:
        pass  # first run
    except ValueError as e:
        print("settings.json ignored:", e)
    return s


def save(s):
    # Write a new file, then swap it in, so a power cut cannot leave half a file
    with open(FILE + ".new", "w") as f:
        json.dump(s, f)
    try:
        os.rename(FILE + ".new", FILE)
    except OSError:
        os.remove(FILE)
        os.rename(FILE + ".new", FILE)
