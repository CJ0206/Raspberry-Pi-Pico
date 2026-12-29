# Smart Notice Board <a href='https://ko-fi.com/christianjameswatkins' target='_blank'><img height='35' align='right' style='border:0px;height:46px;' src='https://storage.ko-fi.com/cdn/kofi1.png?v1' border='0' alt='Buy Me a Coffee at ko-fi.com' /></a>

This project uses a 16x2 I2C LCD display connected to a Pico W to show a predefined or custom message, along with the notice boards IP address.

![image](https://github.com/CJ0206/Raspberry-Pi-Pico/assets/8594588/50fedc23-fe46-4256-81b4-a546205384f6)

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

## MicroPython Code – Web Controlled Notice Board Using Pico W

The code is divided into four parts. Namely, the parts are i2c_lcd.py, lcd_api.py, secrets.py & the fourth part is main.py. The LCD doesn’t run directly as it requires some libraries.

`secrets.py` is used to set up the Wi-Fi network by providing the SSID and password. You will need to update the Wi-Fi SSID and password in the code with your network.

`LCD_SDA` and `LCD_SCL` in `main.py` set the pins for the LCD. Its I2C address is found automatically.

`WIFI_COUNTRY` in `main.py` is set to `GB`. Change it to your own two letter country code if you are outside the UK.

The LCD shows the notice board's IP address once it is connected. If the Wi-Fi drops, the board reconnects by itself and leaves your message on the screen.

Rather than type a new message each time I set up a few buttons which automatically post a message. To change one, or add your own:
 - In the `html` section, copy or edit a button such as `<input type="hidden" name="free" value="true"><input type="submit" value="Free &#x1F513;">`. The `name` of the hidden input is the button name, and the `value` of the submit input is what is shown on the web page.
 - Near the end of the file, copy or edit the matching `elif form.get("free") == "true":` section. Change `free` to your button name and `resp` to your status, up to 16 characters.
 - The second part of `show(resp, chr(0) * 4 + chr(4))` is what goes on the second row. `chr(0)` to `chr(7)` are the custom characters: face, skull, walking, lock, unlock, bell, speaker and robot.

Any custom messages submitted through the webform will be limited to 16 characters, and anything longer is cut short.

## Send a POST request to the microcontroller that updates the LCD

There is no password, so anyone on your network can change the message. Don't make the board available from the internet.

The system can also accept post requests to update the LCD, for example you can set the status to `Hello world!` using CURL:
```
curl -X POST http://192.168.1.XXX -d "Message=Hello world!"
```

Or you can select one of the custom statuses, such as `BUSY!`, using CURL:
```
curl -X POST http://192.168.1.XXX -d "busy=true"
```
