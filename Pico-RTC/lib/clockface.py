# Works out what the two 16-character lines of the LCD should say.
# No hardware in here, so it can be tested on a computer.
from tzrules import civil, days_from_civil

BELL = "\x00"
DAY = 86400


def date_text(c, s):
    y = "{:04}".format(c[0]) if s["year_digits"] == 4 else "{:02}".format(c[0] % 100)
    m = "{:02}".format(c[1])
    d = "{:02}".format(c[2])
    return "/".join({"DMY": (d, m, y), "MDY": (m, d, y), "YMD": (y, m, d)}[s["date_order"]])


def time_text(c, s):
    h = c[3]
    tail = ""
    if s["hours"] == 12:
        tail = "a" if h < 12 else "p"
        text = "{:2}:{:02}".format(h % 12 or 12, c[4])
    else:
        text = "{:02}:{:02}".format(h, c[4])
    if s["seconds"] == "clock":
        text += ":{:02}".format(c[5])
    return text + tail


def span_text(secs, seconds, sign="", round_up=True):
    # HH:MM or HH:MM:SS, switching to days and hours from 100 hours
    if not seconds and round_up:
        secs = (secs + 59) // 60 * 60  # so that time now + time left = the target
    h = secs // 3600
    m = secs % 3600 // 60
    if h >= 100:
        return "{}{}d{:02}h".format(sign, h // 24, h % 24)
    text = "{}{:02}:{:02}".format(sign, h, m)
    return text + ":{:02}".format(secs % 60) if seconds else text


class Shifts:
    # Finds the current or next working period. The answer is remembered until
    # the clock passes it, because looking it up every second would be slow.
    def __init__(self, zone, days):
        self.zone = zone
        self.days = days
        self.valid = (1, 0)

    def _shift(self, day):
        d = self.days[(day + 3) % 7]
        if not d["on"]:
            return None
        end = d["end"] + (1440 if d["end"] <= d["start"] else 0)  # finishes next day
        return (self.zone.to_utc(day * DAY + d["start"] * 60),
                self.zone.to_utc(day * DAY + end * 60))

    def state(self, now):
        # ("home", when) at work, ("work", when, last finish) otherwise, or None
        a, b = self.valid
        if not a <= now < b:
            self._find(now)
        return self.answer

    def _find(self, now):
        today = (now + self.zone.offset(now)) // DAY
        last = 0
        for day in range(today - 8, today + 9):
            sh = self._shift(day)
            if sh is None or sh[1] <= sh[0]:
                continue
            if sh[1] <= now:
                last = max(last, sh[1])
            elif sh[0] <= now:
                self.answer = ("home", sh[1])
                self.valid = (sh[0], sh[1])
                return
            else:
                self.answer = ("work", sh[0], last)
                self.valid = (max(last, 1), sh[0])
                return
        self.answer = None
        self.valid = (now, now + 3600)


def counter_text(now, s, shifts):
    st = shifts.state(now)
    secs = s["seconds"] == "counter"
    if st is None:
        return ""  # no working days set
    if st[0] == "home":
        return span_text(st[1] - now, secs)
    if s["before_work"] == "since":
        return span_text(now - st[2], secs, "", False)
    return span_text(st[1] - now, secs, "-" if s["before_work"] == "up" else "")


def lines(now, s, zone, shifts, ip=""):
    c = civil(now + zone.offset(now))
    left = time_text(c, s)
    right = counter_text(now, s, shifts)
    if right:
        right = BELL + right
    gap = " " * max(0, 16 - len(left) - len(right))
    corner = ip.split(".")[-1] if s["show_ip"] else ""
    return "{:<13}{:>3}".format(date_text(c, s), corner), (left + gap + right)[:16]


def light_on(now, s, zone):
    if not s["light_auto"] or s["light_off"] == s["light_on"]:
        return True
    c = civil(now + zone.offset(now))
    m = c[3] * 60 + c[4]
    off, on = s["light_off"], s["light_on"]
    dark = off <= m < on if off < on else (m >= off or m < on)
    return not dark
