# EngineGuard

EngineGuard is an Arduino UNO prototype that monitors temperature with a DS18B20 sensor. It estimates the temperature rate of rise, displays readings and status on an I2C LCD, signals conditions with LEDs and a buzzer, and can send serial readings to a Python dashboard.

> **Prototype notice:** This is a student/demo prototype, not a certified engine diagnostic or safety device. Thresholds and driver advice are demonstrations only; validate them with a qualified adult/mentor and reliable technical guidance before any real-world use. Do not rely on this project to protect people, engines, or equipment.

## Features

- Arduino samples the DS18B20 every 2 seconds and estimates rate of rise over a 10-second window.
- LCD shows temperature, rate, and status.
- LEDs and buzzer signal normal, watch, warning, or sensor fault states.
- Serial output uses `seconds,temp,rate,status`.
- Python dashboard can use demo data, a text file, or live serial data. It plots readings, writes a CSV log, and saves a trip summary when closed.

## Hardware

- Arduino UNO
- DS18B20 temperature sensor
- 16×2 LCD with I2C backpack
- Green LED and current-limiting resistor
- Red LED and current-limiting resistor
- Buzzer (connected to D10)
- Breadboard and jumper wires

## Wiring

| Part | Arduino connection |
| --- | --- |
| DS18B20 data | D2 |
| DS18B20 power and ground | 5V and GND; verify the sensor pinout |
| Green LED | D8 through a current-limiting resistor |
| Red LED | D9 through a current-limiting resistor |
| Buzzer | D10 |
| I2C LCD SDA | A4 |
| I2C LCD SCL | A5 |
| LCD power and ground | 5V and GND |

The sketch expects LCD address `0x27`. If the display does not respond, verify its backpack address; some use `0x3F`. A typical three-wire DS18B20 circuit uses a 4.7 kΩ pull-up between data and 5V. Verify your exact sensor/module wiring before powering it.

## Arduino setup

Install these libraries in Arduino IDE Library Manager:

- OneWire
- DallasTemperature
- LiquidCrystal_I2C

`Wire` is included with Arduino IDE. Open `EngineGuard.ino`, select Arduino UNO and the correct port, then upload. The Serial Monitor uses **9600 baud**.

## Python dashboard setup

Python 3.10 or newer is recommended.

1. Open a terminal in this repository folder.
2. Install dependencies:

   ```powershell
   py -m pip install -r requirements.txt
   ```
3. Try the dashboard without hardware:

   ```powershell
   py engineguard_dashboard.py --demo
   ```
4. For live Arduino readings, close Arduino Serial Monitor, find the board's COM port, then run (replace `COM3` as needed):

   ```powershell
   py engineguard_dashboard.py --port COM3
   ```
5. To replay saved serial readings, put one CSV reading per line in a text file and run:

   ```powershell
   py engineguard_dashboard.py --file readings.txt
   ```

The dashboard creates `engineguard_log.csv` and `engineguard_summary.txt` in the current folder. These generated files are ignored by Git. Close the dashboard window to print and save the trip summary.

## Status and threshold settings

The Arduino sketch currently uses `WARN_TEMP = 60 °C`, `WATCH_RATE = 3 °C/min`, and `WARN_RATE = 6 °C/min`. The Python dashboard has separate display/advice thresholds (`HIGH_TEMP = 45 °C`, `WARN_TEMP = 70 °C`, `RAPID_RATE = 6 °C/min`). These are currently not aligned. The sample graph also shows its own demonstration limits. Update and validate all three consistently before interpreting the statuses as real engine guidance.

- **NORMAL:** normal state per the Arduino's configured checks.
- **WATCH:** Arduino rate has reached its watch threshold.
- **WARNING:** Arduino temperature or rate has reached a warning threshold.
- **FAULT:** the Arduino cannot read the sensor.

The dashboard's advice text is example output, not professional vehicle guidance. Follow your vehicle manual and get help from a qualified adult or mechanic if an actual vehicle overheats. Never open a hot radiator cap.

## Project media

### Working prototype

![EngineGuard Arduino prototype](images/working-prototype.jpeg)

### Demonstration graph

![Temperature and rate-of-rise demonstration graph](images/temperature-rate-graph.png)

### Demo video

[Open the demo video](demo/engineguard-demo.mp4)

## Repository files

- `EngineGuard.ino` — Arduino firmware
- `engineguard_dashboard.py` — Python plotting dashboard
- `requirements.txt` — Python packages
- `images/` — prototype photo and sample graph
- `demo/engineguard-demo.mp4` — demo video
- `README.md` — setup, wiring, and project notes

## Known limitations

- The displayed thresholds and time-to-limit projection are demo logic, not validated vehicle limits.
- The rate estimate can be noisy and the dashboard thresholds currently differ from the Arduino thresholds.
- The Arduino detects a sensor fault but does not control or shut down an engine.
- Ask a qualified mentor/adult to review electrical connections and testing, especially before connecting anything to a real vehicle.
