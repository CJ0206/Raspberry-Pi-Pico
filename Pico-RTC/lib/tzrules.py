# Time zone maths for the clock. The Pico's own clock always runs in UTC and
# these functions turn UTC into local time, daylight saving included.
#
# web/zones.txt holds one line per zone, sorted by country name:
#   country code | country name | area | zone name | rule | exceptions
# The rule is a standard POSIX TZ string such as GMT0BST,M3.5.0/1,M10.5.0
# Lines starting with = map an old zone name to its current name.

ZONES_FILE = "web/zones.txt"


def days_from_civil(y, m, d):
    # Days since 1970-01-01. Works for any date, on any MicroPython port.
    if m <= 2:
        y -= 1
        m += 12
    return 365 * y + y // 4 - y // 100 + y // 400 + (153 * (m - 3) + 2) // 5 + d - 719469


def civil(t):
    # (year, month, day, hour, minute, second, weekday), Monday = 0
    days, s = divmod(t, 86400)
    z = days + 719468
    era = z // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + 3 if mp < 10 else mp - 9
    y = yoe + era * 400 + (1 if m <= 2 else 0)
    return (y, m, d, s // 3600, s % 3600 // 60, s % 60, (days + 3) % 7)


def _name(s, i):
    if s[i] == "<":
        return s.index(">", i) + 1
    while i < len(s) and s[i].isalpha():
        i += 1
    return i


def _hms(s):
    # "5", "-2", "5:30", "24" -> seconds
    sign = 1
    if s[0] in "+-":
        sign = -1 if s[0] == "-" else 1
        s = s[1:]
    total = 0
    unit = 3600
    for part in s.split(":"):
        total += int(part) * unit
        unit //= 60
    return sign * total


class Zone:
    def __init__(self, rule, exceptions=""):
        parts = rule.split(",")
        s = parts[0]
        i = _name(s, 0)
        j = i
        while j < len(s) and s[j] in "+-:0123456789":
            j += 1
        self.std = -_hms(s[i:j])  # POSIX signs are back to front
        self.dst = None
        if j < len(s):
            i = _name(s, j)
            self.dst = -_hms(s[i:]) if i < len(s) else self.std + 3600
            self.start = self._rule(parts[1])
            self.end = self._rule(parts[2])
        # Periods that do not follow the yearly rule (Ramadan in Morocco...)
        self.exceptions = []
        for item in exceptions.split():
            a, b, off = item.split(",")
            self.exceptions.append((int(a), int(b), int(off)))
        self._year = None

    @staticmethod
    def _rule(s):
        date, _, at = s.partition("/")
        m, w, d = date[1:].split(".")
        return (int(m), int(w), int(d), _hms(at) if at else 7200)

    @staticmethod
    def _local(rule, year):
        m, w, d, at = rule
        first = days_from_civil(year, m, 1)
        # d counts from Sunday = 0; day 0 of the epoch was a Thursday
        day = first + (d - (first + 4) % 7) % 7 + (w - 1) * 7
        nxt = days_from_civil(year + 1, 1, 1) if m == 12 else days_from_civil(year, m + 1, 1)
        while day >= nxt:
            day -= 7
        return day * 86400 + at

    def _span(self, year):
        if year != self._year:
            self._year = year
            self._on = self._local(self.start, year) - self.std
            self._off = self._local(self.end, year) - self.dst
        return self._on, self._off

    def offset(self, utc):
        # Seconds to add to UTC to get local time
        for a, b, off in self.exceptions:
            if a <= utc < b:
                return off
        if self.dst is None:
            return self.std
        on, off = self._span(civil(utc + self.std)[0])
        if on < off:
            summer = on <= utc < off
        else:  # southern hemisphere
            summer = not (off <= utc < on)
        return self.dst if summer else self.std

    def is_dst(self, utc):
        return self.dst is not None and self.offset(utc) > min(self.std, self.dst)

    def to_utc(self, local):
        # Local wall time -> UTC. A time skipped by the clocks going forward
        # maps to just after the change; a repeated one to its first pass.
        a = local - self.offset(local - 86400)
        if a + self.offset(a) == local:
            return a
        b = local - self.offset(local + 86400)
        return b if b + self.offset(b) == local else a

    def next_change(self, utc):
        # UTC time of the next clock change, or None if there is none
        now = self.offset(utc)
        found = []
        for a, b, _ in self.exceptions:
            found += [a, b]
        if self.dst is not None:
            y = civil(utc)[0]
            for year in (y, y + 1):
                found += [self._local(self.start, year) - self.std,
                          self._local(self.end, year) - self.dst]
        for t in sorted(found):
            if t > utc and self.offset(t) != now:
                return t
        return None


def find(name):
    # Look a zone up in zones.txt one line at a time, to save memory.
    # Returns (country code, zone name, Zone) or None.
    for _ in range(2):
        alias = None
        with open(ZONES_FILE) as f:
            for line in f:
                p = line.rstrip("\r\n").split("|")
                if p[0] == "=":
                    if p[1] == name:
                        alias = p[2]
                        break
                elif p[3] == name:
                    return p[0], p[3], Zone(p[4], p[5])
        if alias is None:
            return None
        name = alias
    return None
