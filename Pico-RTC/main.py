# Desk clock for the Raspberry Pi Pico W with a 16x2 I2C LCD.
# Settings are changed from a web page: the address is shown at start-up.
import asyncio
import json
import socket
import struct
import time

import machine
import network
from machine import I2C, Pin

import clockface
import settings
import tzrules
import webserver
from pico_i2c_lcd import I2cLcd
from secrets import WIFI_SSID, WIFI_PASSWORD

HOSTNAME = "deskclock"          # http://deskclock.local on most networks
WEB_PORT = 80
NTP_HOSTS = ("0.uk.pool.ntp.org", "1.uk.pool.ntp.org", "2.uk.pool.ntp.org", "pool.ntp.org")
NTP_DELTA = 2208988800          # seconds from 1900 to 1970
RESYNC_SECONDS = 6 * 3600       # the Pico drifts, so check the time regularly
RETRY_SECONDS = 60
REDETECT_SECONDS = 15 * 60     # if finding the time zone failed
# Finds the country and time zone of your internet connection. Free for
# non-commercial use, no key needed.
GEO_HOST = "ip-api.com"
GEO_PATH = "/json/?fields=status,countryCode,timezone"

BELL_CHAR = [0x00, 0x04, 0x0E, 0x0E, 0x0E, 0x1F, 0x00, 0x04]

# Some MicroPython builds count from 2000 rather than 1970
EPOCH = 946684800 if time.gmtime(0)[0] == 2000 else 0


def utc_now():
    return int(time.time()) + EPOCH


class Screen:
    # Sends only the characters that changed, which avoids flicker
    def __init__(self):
        i2c = I2C(0, sda=Pin(0), scl=Pin(1), freq=100000)
        devices = i2c.scan()
        if not devices:
            raise Exception("No I2C devices found. Check wiring and power.")
        self.lcd = I2cLcd(i2c, devices[0], 2, 16)
        self.lcd.custom_char(0, BELL_CHAR)
        self.lcd.hide_cursor()
        self.shown = [" " * 16, " " * 16]
        self.lit = True

    def show(self, top, bottom=""):
        for y, text in enumerate((top, bottom)):
            text = "{:<16}".format(text)[:16]
            old = self.shown[y]
            at = -1
            for x in range(16):
                if text[x] != old[x]:
                    if at != x:
                        self.lcd.move_to(x, y)
                    self.lcd.putchar(text[x])
                    at = x + 1
            self.shown[y] = text

    def light(self, on):
        if on != self.lit:
            if on:
                self.lcd.backlight_on()
            else:
                self.lcd.backlight_off()
            self.lit = on


class Clock:
    def __init__(self):
        self.screen = Screen()
        self.wlan = network.WLAN(network.STA_IF)
        self.settings = settings.load()
        self.synced = None        # UTC time of the last good sync
        self.detected = False     # has the time zone been detected since start-up?
        self.detecting = False
        self.ip = ""
        self.flashing = False
        self.running = False      # start-up finished, showing the time
        self.asked = 0            # when the time zone was last looked up
        self.wake = asyncio.Event()
        found = tzrules.find(self.settings["zone"]) or tzrules.find("Europe/London")
        self.use(self.settings, found)

    def use(self, s, found):
        self.country, s["zone"], self.zone = found
        self.settings = s
        self.shifts = clockface.Shifts(self.zone, s["days"])

    # ---- called by the web server ----

    def status(self):
        now = utc_now()
        ok = self.synced is not None
        change = self.zone.next_change(now) if ok else None
        return {
            "lines": self.screen.shown,
            "lit": self.screen.lit,
            "country": self.country,
            "ip": self.ip,
            "zone": self.settings["zone"],
            "offset": self.zone.offset(now),
            "dst": self.zone.is_dst(now),
            "change": change + self.zone.offset(change - 1) if change else None,
            "change_by": self.zone.offset(change) - self.zone.offset(change - 1) if change else 0,
            "detected": self.detected,
            "detecting": self.detecting,
            "synced": now - self.synced if ok else None,
        }

    async def apply(self, new):
        s = settings.check(new, self.settings)
        found = tzrules.find(s["zone"])
        if found is None:
            raise ValueError("Unknown time zone")
        s["zone"] = found[1]
        settings.save(s)
        if s["tz_mode"] == "auto" and self.settings["tz_mode"] != "auto":
            self.detected = False
            self.detecting = True
            self.asked = 0
            self.wake.set()
        self.use(s, found)
        if self.running:
            self.redraw()

    # ---- network ----

    async def connect(self):
        self.wlan.active(True)
        try:
            self.wlan.config(pm=0xA11140)  # no power saving: a quicker web page
        except Exception:
            pass
        self.wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        for _ in range(40):
            if self.wlan.isconnected():
                return True
            if self.wlan.status() < 0:
                break  # wrong password, or no such network
            await asyncio.sleep(0.5)
        print("Wi-Fi failed, status", self.wlan.status())
        self.wlan.disconnect()
        return False

    def check_ip(self):
        # Note the address, and print it in Thonny whenever it is new
        ip = self.wlan.ifconfig()[0] if self.wlan.isconnected() else ""
        if ip != self.ip:
            self.ip = ip
            if ip:
                print("IP address:", ip)
                print("Settings page: http://{}  or  http://{}.local".format(ip, HOSTNAME))
            else:
                print("Wi-Fi connection lost")

    async def sync(self):
        # Set the Pico's clock to UTC. True if it worked.
        for host in NTP_HOSTS:
            s = None
            try:
                addr = socket.getaddrinfo(host, 123)[0][-1]
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.setblocking(False)
                s.sendto(b"\x1b" + bytes(47), addr)
                msg = None
                for _ in range(40):  # wait up to 2 seconds
                    await asyncio.sleep(0.05)
                    try:
                        msg = s.recv(48)
                        break
                    except OSError:
                        pass  # nothing yet
                if msg is None or len(msg) < 48 or msg[1] == 0:
                    print("No answer from", host)
                    continue
                secs, frac = struct.unpack("!II", msg[40:48])
                if secs < 0x80000000:
                    secs += 0x100000000  # the NTP counter restarts in 2036
                # Wait for the next whole second so the clock is not up to 1s slow
                await asyncio.sleep(1 - frac / 4294967296)
                t = tzrules.civil(secs + 1 - NTP_DELTA)
                machine.RTC().datetime((t[0], t[1], t[2], t[6] + 1, t[3], t[4], t[5], 0))
                self.synced = utc_now()
                print("Time set from", host, t[:6], "UTC")
                return True
            except OSError as e:
                print("Time server", host, "failed:", e)
            finally:
                if s:
                    s.close()
        return False

    async def _ask_location(self):
        r, w = await asyncio.open_connection(GEO_HOST, 80)
        try:
            w.write("GET {} HTTP/1.0\r\nHost: {}\r\n\r\n".format(GEO_PATH, GEO_HOST).encode())
            await w.drain()
            data = b""
            while len(data) < 2048:
                part = await r.read(512)
                if not part:
                    break
                data += part
        finally:
            w.close()
            await w.wait_closed()
        return json.loads(data[data.index(b"\r\n\r\n") + 4:])

    async def detect(self):
        # Set the time zone from the internet connection's location
        self.detecting = True
        self.asked = utc_now()
        try:
            name = (await asyncio.wait_for(self._ask_location(), 8))["timezone"]
            found = tzrules.find(name)
            if found is None:
                raise ValueError("unknown zone " + name)
            if self.settings["tz_mode"] != "auto":
                return  # changed to manual while we were asking
            self.detected = True
            print("Time zone detected:", found[1])
            if found[1] != self.settings["zone"]:
                s = dict(self.settings)
                self.use(s, found)
                settings.save(s)
        except (OSError, ValueError, KeyError, EOFError, asyncio.TimeoutError) as e:
            print("Time zone not detected:", repr(e))
        finally:
            self.detecting = False

    # ---- tasks ----

    async def keep_time(self):
        # Stay connected, stay in sync, and detect the time zone when asked
        while True:
            await asyncio.sleep(0)
            try:
                self.check_ip()
                if self.wlan.isconnected() or await self.connect():
                    self.check_ip()
                    auto = self.settings["tz_mode"] == "auto"
                    if auto and not self.detected and abs(utc_now() - self.asked) >= REDETECT_SECONDS:
                        await self.detect()
                    if self.synced is None or utc_now() - self.synced >= RESYNC_SECONDS:
                        await self.sync()
            except Exception as e:
                print("Network error:", repr(e))
            self.detecting = False
            try:
                await asyncio.wait_for(self.wake.wait(), RETRY_SECONDS)
            except asyncio.TimeoutError:
                pass
            self.wake.clear()

    def redraw(self):
        now = utc_now()
        s = self.settings
        self.screen.show(*clockface.lines(now, s, self.zone, self.shifts, self.ip))
        if not self.flashing:
            self.screen.light(clockface.light_on(now, s, self.zone))

    async def draw(self):
        self.running = True
        last = 0
        target = shifts = None
        while True:
            now = utc_now()
            if now != last:
                self.redraw()
                # Flash when the clock ticks past a start or finish time, but not
                # when a settings change or a time sync jumps over one
                if (target and shifts is self.shifts and last < target <= now
                        and now - last <= 5 and self.settings["flash"]):
                    print("Work time" if self.shifts.state(now)[0] == "home" else "Home time")
                    asyncio.create_task(self.flash(10))
                shifts = self.shifts
                st = shifts.state(now)
                target = st[1] if st else None
                last = now
            await asyncio.sleep(0.05)

    async def flash(self, times=5):
        # Starts from the opposite of the current state, so it also shows at night
        if self.flashing:
            return
        self.flashing = True
        try:
            lit = self.screen.lit
            for _ in range(times):
                self.screen.light(not lit)
                await asyncio.sleep(0.2)
                self.screen.light(lit)
                await asyncio.sleep(0.4)
        finally:
            self.flashing = False

    async def run(self):
        show = self.screen.show
        try:
            network.hostname(HOSTNAME)
        except Exception:
            pass  # older MicroPython
        show("Connecting to", WIFI_SSID)
        while not await self.connect():
            show("WiFi failed", "Trying again...")
            await self.flash()
            show("Connecting to", WIFI_SSID)
        await webserver.start(self, WEB_PORT)
        self.check_ip()
        ip = self.ip
        show("Syncing time...", ip)
        if self.settings["tz_mode"] == "auto":
            await self.detect()
        while not await self.sync():
            show("Time sync failed", ip)
            await self.flash()
        show("Settings page:", ip)
        await asyncio.sleep(5)
        asyncio.create_task(self.keep_time())
        await self.draw()


asyncio.run(Clock().run())
