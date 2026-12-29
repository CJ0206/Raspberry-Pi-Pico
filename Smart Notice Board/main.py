import secrets
import time
import network
import socket
import rp2

from ubinascii import unhexlify

import machine
from machine import I2C
from lcd_api import LcdApi
from i2c_lcd import I2cLcd

LCD_NUM_ROWS = 2
LCD_NUM_COLS = 16
LCD_SDA = 0
LCD_SCL = 1

i2c = I2C(0, sda=machine.Pin(LCD_SDA), scl=machine.Pin(LCD_SCL), freq=400000)
found = i2c.scan()
LCD_ADDR = found[0] if found else 0x27  # Find the LCD, or try the usual address
lcd = I2cLcd(i2c, LCD_ADDR, LCD_NUM_ROWS, LCD_NUM_COLS)

WIFI_COUNTRY = 'GB'  # Your two letter country code
CLIENT_TIMEOUT = 3  # Seconds to wait for a browser to send its request
MAX_REQUEST = 4096  # Largest request to accept, in bytes

rp2.country(WIFI_COUNTRY)
wlan = network.WLAN(network.STA_IF)
wlan.active(True)

def show(line1, line2=''):
    lcd.clear()
    lcd.move_to(0, 0)
    lcd.putstr(line1)
    if line2:
        lcd.move_to(0, 1)
        lcd.putstr(line2)

def connect_wifi(use_lcd):
    # Keep trying until connected, then return the IP address
    while True:
        print('Connecting to WiFi...')
        if use_lcd:
            show('Connect to WiFi')
        wlan.connect(secrets.ssid, secrets.pwd)
        for _ in range(15):
            if wlan.status() < 0 or wlan.status() >= 3:
                break
            time.sleep(1)
        if wlan.isconnected():
            ip = wlan.ifconfig()[0]
            print('Connected with WiFi, ip = ' + ip)
            return ip
        print('Could not connect! Trying again in 5 seconds')
        if use_lcd:
            show('WiFi failed', 'Trying again...')
        wlan.disconnect()
        time.sleep(5)

ipserv = connect_wifi(True)
show(ipserv)

html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Smart Notice Board</title>
  <style>
    body {
      font-family: Arial, sans-serif;
      background-color: #1e1e1e;
      color: #fff;
      margin: 0;
      padding: 0;
    }
    .container {
      max-width: 600px;
      margin: 50px auto;
      padding: 20px;
      border-radius: 10px;
      background-color: #333;
      box-shadow: 0 0 10px rgba(0, 0, 0, 0.5);
    }
    h1 {
      text-align: center;
    }
    label {
      display: block;
      margin-bottom: 10px;
    }
    input[type="text"] {
      width: 97%;
    }
    input[type="submit"] {
      width: 100%;
    }
    input[type="text"], input[type="submit"] {
      padding: 10px;
      margin-bottom: 20px;
      border: none;
      border-radius: 5px;
      background-color: #555;
      color: #fff;
      cursor: pointer;
    }
    input[type="submit"] {
      background-color: #007bff;
    }
    table {
      width: 100%;
      margin-bottom: 20px;
      border-collapse: collapse;
    }
    td {
      padding: 5px;
    }
    th, td {
      padding: 10px;
      text-align: center;
    }
    th {
      color: #fff;
    }
    th:first-child {
      border-top-left-radius: 5px;
    }
    th:last-child {
      border-top-right-radius: 5px;
    }
    th, td {
      border-bottom: 1px solid #444;
    }
    tr:last-child td {
      border-bottom: none;
    }
    p {
      text-align: center;
      font-size: 20px;
    }
  </style>
</head>
<body>
  <div class="container">
    <h1>Smart Notice Board</h1>
    <form method="post">
      <label for="msg">Custom message:</label>
      <input type="text" id="msg" name="Message" placeholder="Hello world!" maxlength="16">
      <input type="submit" value="Send">
    </form>
    <table>
      <tr>
        <th><form method="post"><input type="hidden" name="free" value="true"><input type="submit" value="Free &#x1F513;"></form></th>
        <th><form method="post"><input type="hidden" name="away" value="true"><input type="submit" value="Away &#128276;"></form></th>
        <th><form method="post"><input type="hidden" name="brb" value="true"><input type="submit" value="BRB &#128276;"></form></th>
      </tr>
      <tr>
        <th><form method="post"><input type="hidden" name="call" value="true"><input type="submit" value="Call &#128274;"></form></th>
        <th><form method="post"><input type="hidden" name="busy" value="true"><input type="submit" value="Busy &#128274;"></form></th>
        <th><form method="post"><input type="hidden" name="dnd" value="true"><input type="submit" value="DND &#128274;"></form></th>
      </tr>
    </table>
    <form method="post"><input type="hidden" name="reset" value="true"><input type="submit" value="Reset &circlearrowleft;"></form>
    <!-- Display current content here -->
    <p>Current Message:</p>
    <p>{current_display_content}</p>
  </div>
</body>
</html>

"""

current_display_content = ipserv  # Initialize current display content

def txtDecode(txt):
    res = ''
    i = 0
    while i < len(txt):
        car = txt[i]
        if car == '+':
            car = ' '
        elif car == '%':
            code = txt[i + 1:i + 3]
            try:
                car = unhexlify(code).decode('utf-8')
            except ValueError:
                car = '?'
            i += 2
        if (car >= ' ') and (car <= '~'):
            res += car
        else:
            res += '?'
        i += 1
    return res

def read_request(cl):
    # Read a whole request, which can arrive in several parts.
    # Returns the first line and the body.
    data = b''
    while b'\r\n\r\n' not in data:
        part = cl.recv(1024)
        if not part or len(data) > MAX_REQUEST:
            return '', ''
        data += part
    head, body = data.split(b'\r\n\r\n', 1)
    lines = head.split(b'\r\n')
    length = 0
    for line in lines[1:]:
        if line.lower().startswith(b'content-length:'):
            length = min(int(line.split(b':', 1)[1]), MAX_REQUEST)
    while len(body) < length:
        part = cl.recv(1024)
        if not part:
            break
        body += part
    return to_text(lines[0]), to_text(body)

def to_text(data):
    return ''.join(chr(b) for b in data)

def read_form(body):
    # Turn "free=true&Message=Hello" into {"free": "true", "Message": "Hello"}
    form = {}
    for pair in body.split('&'):
        if '=' in pair:
            name, value = pair.split('=', 1)
            form[name] = txtDecode(value)
    return form

def escape(txt):
    # Stop a message being treated as HTML on the web page
    return txt.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

addr = socket.getaddrinfo('0.0.0.0', 80)[0][-1]
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(addr)
s.listen(1)
s.settimeout(10)  # Stop waiting now and then to check the WiFi

print('Connection with ', addr)

face = bytearray([0x00, 0x00, 0x0A, 0x00, 0x11, 0x0E, 0x00, 0x00])
skull = bytearray([0x00, 0x0E, 0x15, 0x1B, 0x0E, 0x0E, 0x00, 0x00])
walking = bytearray([0x1F, 0x15, 0x1F, 0x1F, 0x0E, 0x0A, 0x1B, 0x00])
lock = bytearray([0x0E, 0x11, 0x11, 0x1F, 0x1B, 0x1B, 0x1F, 0x00])
unlock = bytearray([0x0E, 0x10, 0x10, 0x1F, 0x1B, 0x1B, 0x1F, 0x00])
bell = bytearray([0x04, 0x0E, 0x0E, 0x0E, 0x1F, 0x00, 0x04, 0x00])
speaker = bytearray([0x01, 0x03, 0x07, 0x1F, 0x1F, 0x07, 0x03, 0x01])
robot = bytearray([0x04, 0x04, 0x0E, 0x1F, 0x15, 0x1F, 0x11, 0x1F])
lcd.custom_char(0, face)
lcd.custom_char(1, skull)
lcd.custom_char(2, walking)
lcd.custom_char(3, lock)
lcd.custom_char(4, unlock)
lcd.custom_char(5, bell)
lcd.custom_char(6, speaker)
lcd.custom_char(7, robot)

while True:
    if not wlan.isconnected():
        # Leave the current message on the LCD while reconnecting
        old_ip = ipserv
        ipserv = connect_wifi(False)
        if current_display_content == old_ip:
            show(ipserv)
            current_display_content = ipserv

    try:
        cl, addr = s.accept()
    except OSError:
        continue  # Nobody connected, so check the WiFi and wait again

    try:
        cl.settimeout(CLIENT_TIMEOUT)
        print('Client connected from', addr)

        request_line, body = read_request(cl)
        if not request_line:
            continue
        if request_line.startswith('POST '):
            form = read_form(body)
            if form.get("reset") == "true":
                print("Reset button clicked")
                ipserv = wlan.ifconfig()[0]
                show((ipserv + ' ' + chr(7))[:16])
                current_display_content = ipserv  # Update current display content
            # Add other conditions to update current_display_content based on actions
            elif form.get("free") == "true":
                resp = "Free"
                show(resp, chr(0) * 4 + chr(4))
                current_display_content = resp + ' &#x1F513;'
            elif form.get("away") == "true":
                resp = "Away"
                show(resp, chr(2) * 4 + chr(5))
                current_display_content = resp + ' &#128276;'
            elif form.get("brb") == "true":
                resp = "Be right back..."
                show(resp, chr(2) * 13 + chr(5))
                current_display_content = resp + ' &#128276;'
            elif form.get("call") == "true":
                resp = "ON A CALL!"
                show(resp, chr(1) * 10 + chr(3))
                current_display_content = resp + ' &#128274;'
            elif form.get("busy") == "true":
                resp = "BUSY!"
                show(resp, chr(1) * 5 + chr(3))
                current_display_content = resp + ' &#128274;'
            elif form.get("dnd") == "true":
                resp = "DO NOT DISTURB!"
                show(resp, chr(1) * 15 + chr(3))
                current_display_content = resp + ' &#128274;'
            elif "Message" in form:
                message = form["Message"][:16]
                show(message)
                current_display_content = escape(message)

        cl.sendall(b'HTTP/1.0 200 OK\r\nContent-type: text/html\r\n\r\n')
        # Include current_display_content in the HTML response
        cl.sendall(html.replace("{current_display_content}", current_display_content).encode())

    except (OSError, ValueError) as e:
        # The browser was too slow, went away, or sent something invalid
        print('Request failed:', e)
    finally:
        cl.close()
