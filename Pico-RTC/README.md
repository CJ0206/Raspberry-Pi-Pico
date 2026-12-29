# Pico RTC <a href='https://ko-fi.com/christianjameswatkins' target='_blank'><img height='35' align='right' style='border:0px;height:46px;' src='https://storage.ko-fi.com/cdn/kofi1.png?v1' border='0' alt='Buy Me a Coffee at ko-fi.com' /></a>

This project uses a 16x2 I2C LCD display connected to a Pico W to show the current date and time synchronized from an NTP host, with a counter for the working day. It finds its own time zone, applies daylight saving, and is set up from a web page.

<img src="images/web-interface.png" width="450" alt="The settings page, with a live copy of the LCD, time zone, working week and display options">

## 16×2 I2C LCD Display

A 16×2 I2C LCD Display is a type of liquid crystal display (LCD) that can display information. Each of its two lines can contain up to 16 characters. It is called an I2C LCD because it uses the I2C communication protocol to communicate with other devices, such as microcontrollers like Raspberry Pi Pico or Arduino.

## Connecting the I2C LCD to the Pico W

The connection between the Raspberry Pi Pico and I2C LCD is straightforward as shown below in the schematic:

![image](https://github.com/CJ0206/Raspberry-Pi-Pico/assets/8594588/86e343ee-9220-401e-8f7f-2fea7113c469)

| I2C LCD Display | Raspberry Pi Pico W |
| ------------- | ------------- |
| VCC | VBUS (5 volts from the USB port) |
| SDA	| GP0 (I2C0 SDA) |
| SCL	| GP1 (I2C0 SCL) |
| GND	| GND |

## MicroPython Code

You need MicroPython 1.21 or newer on the Pico W.

1. Update the Wi-Fi SSID and password in `secrets.py` with your network details.
2. Copy `main.py`, `secrets.py`, the `lib` folder and the `web` folder to the top level of the Pico W. The `images` and `tools` folders are not needed on the Pico.
3. Restart the Pico. The LCD shows the address of the settings page for 5 seconds, and it is also printed in the Thonny console:

```
IP address: 192.168.1.42
Settings page: http://192.168.1.42  or  http://deskclock.local
```

Open that address on any device on the same Wi-Fi. The `deskclock.local` name works on most networks.

If you are updating from an older version, close any old `main.py` tabs in Thonny first. The Run button runs the open tab, not the file on the Pico.

## Web Interface

There is no password, so anyone on your network can change the settings. Don't make the clock available from the internet.

### Time zone

The clock can detect its time zone from its internet connection, or you can choose a country, and an area for countries with more than one time zone. Daylight saving is applied automatically, and the page shows when the clocks next change.

<img src="images/country-and-area.png" width="450" alt="Choosing United States and Los Angeles as the country and area">

Detection uses [ip-api.com](https://ip-api.com), which is free for non-commercial use. A VPN on your router will give it the wrong location; choose the country yourself in that case.

### Working week

Set the working days, with separate hours for each day. A finish time earlier than the start time means the shift ends the next day.

During work the counter next to the bell counts down to home time. Before work it can show one of these:

| Option | Example at 07:30 for a 09:00 start |
| ------------- | ------------- |
| Count up to work | `-01:30`, rising to zero |
| Time left until work | `01:30`, falling to zero |
| Time since you finished | `14:30`, and rising |

Gaps of 100 hours or more show as days and hours, such as `-4d06h`. The backlight can also flash at work time and home time.

### Display

- Date as DD/MM/YYYY, MM/DD/YYYY or YYYY/MM/DD, with a 2 or 4 digit year.
- 12 or 24 hour clock. In 12 hour mode the time ends in `a` or `p`.
- Seconds on the time, on the counter, or on neither. There isn't room on the LCD for both.
- The last part of the IP address at the top right, so `192.168.1.42` shows as `42`.
- The hours when the backlight is off, 23:00 to 07:30 by default, or always on.

## How It Works

- The time is synced from NTP when the Pico starts and every 6 hours after that. You can change this with `RESYNC_SECONDS` in `main.py`, and the time servers with `NTP_HOSTS`.
- The Pico keeps the time in UTC and converts it using the rules in `web/zones.txt`. If a country changes its rules, run `pip install -U tzdata` and `python tools/make_zones.py` on a computer, then copy the new `web/zones.txt` to the Pico.
- Settings are saved in `settings.json` on the Pico. Delete it to go back to the defaults.
