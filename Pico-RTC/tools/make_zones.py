#!/usr/bin/env python3
"""Rebuild web/zones.txt from the official time zone database.

Run on a computer, not the Pico, when a country changes its rules:
    pip install -U tzdata
    python tools/make_zones.py
then copy web/zones.txt to the Pico.
"""
import os, struct, sys
import tzdata
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from tzrules import Zone

DB = os.path.join(os.path.dirname(tzdata.__file__), "zoneinfo")
START = int(datetime.now(timezone.utc).timestamp())
END = int(datetime(2038, 1, 1, tzinfo=timezone.utc).timestamp())


def tzif(name):
    b = open(os.path.join(DB, *name.split("/")), "rb").read()
    def head(o):
        return struct.unpack(">6l", b[o + 20:o + 44])
    a = head(0)
    o = 44 + a[3] * 5 + a[4] * 6 + a[5] + a[2] * 8 + a[1] + a[0]
    _, _, leap, nt, ntype, nchar = head(o)
    isut, isstd = head(o)[0], head(o)[1]
    o += 44
    times = struct.unpack(">%dq" % nt, b[o:o + 8 * nt]); o += 8 * nt
    idx = b[o:o + nt]; o += nt
    types = [struct.unpack(">lbb", b[o + 6 * i:o + 6 * i + 6]) for i in range(ntype)]
    o += 6 * ntype + nchar + 12 * leap + isstd + isut
    return [(t, types[i][0]) for t, i in zip(times, idx)], b[o:].strip().decode()


def exceptions(trans, rule):
    """Periods up to 2038 where the published data differs from the yearly rule."""
    z = Zone(rule)
    # every time either side changes, so each period has one offset on both sides
    cuts = {START, END} | {t for t, _ in trans if START < t < END}
    t = START
    while True:
        t = z.next_change(t)
        if t is None or t >= END:
            break
        cuts.add(t)
    cuts = sorted(cuts)
    last = trans[-1][0] if trans else None
    out = []
    for a, b in zip(cuts, cuts[1:]):
        if last is None or a >= last:
            break  # from here on the rule is authoritative
        real = [o for t, o in trans if t <= a]
        if not real or real[-1] == z.offset(a):
            continue
        if out and out[-1][1] == a and out[-1][2] == real[-1]:
            out[-1][1] = b
        else:
            out.append([a, b, real[-1]])
    if out and out[0][0] == START:
        out[0][0] = 0
    return " ".join("%d,%d,%d" % tuple(e) for e in out)


def rows(fn):
    for line in open(os.path.join(DB, fn), encoding="utf-8"):
        if line.strip() and line[0] != "#":
            yield line.rstrip("\n").split("\t")


SHORT = {"GB": "United Kingdom", "US": "United States"}
names = {r[0]: SHORT.get(r[0], r[1]) for r in rows("iso3166.tab")}
lines, zones = [], set()
for r in rows("zone.tab"):
    cc, name, area = r[0], r[2], r[3] if len(r) > 3 else ""
    trans, rule = tzif(name)
    lines.append((names[cc], len(lines), "|".join((cc, names[cc], area, name, rule, exceptions(trans, rule)))))
    zones.add(name)

# Old spellings: browsers still report some of these (Asia/Calcutta...)
links = {}
for line in open(os.path.join(DB, "tzdata.zi"), encoding="utf-8"):
    if line.startswith("L "):
        _, target, old = line.split()
        links[old] = target
aliases = []
for old, target in sorted(links.items()):
    if old in zones or "/" not in old or old.startswith("Etc/"):
        continue
    if target in links and target not in zones:
        target = links[target]
    if target in zones:
        aliases.append("=|%s|%s" % (old, target))

import unicodedata
key = lambda x: (unicodedata.normalize("NFD", x[0]).encode("ascii", "ignore").lower(), x[1])
with open(os.path.join(HERE, "..", "web", "zones.txt"), "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join([l[2] for l in sorted(lines, key=key)] + aliases) + "\n")
print(len(lines), "zones,", len(names), "countries,", len(aliases), "old names")
