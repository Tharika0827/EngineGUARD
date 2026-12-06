"""
EngineGuard dashboard (prevention version)

Reads lines of the form  seconds,temp,rate,status  from the Arduino and shows:
  - live temperature graph with a projection toward the danger limit
  - live rate-of-rise graph
  - driver advice and estimated time until the danger limit
  - a trip summary when the window is closed (printed and saved to a text file)

Usage:
    py engineguard_dashboard.py --demo                 (fake data, no hardware)
    py engineguard_dashboard.py --file readings.txt    (readings saved from Wokwi)
    py engineguard_dashboard.py --port COM3            (real Arduino over USB)
"""

import argparse
import csv
import math
import time

import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation

# Keep these the same as in the Arduino code
HIGH_TEMP = 45.0    # red LED from here
WARN_TEMP = 70.0    # danger limit
RAPID_RATE = 6.0    # deg C per minute counts as a rapid rise
MIN_RATE_FOR_PREDICTION = 0.5  # ignore tiny rises when predicting

COLORS = {"NORMAL": "green", "WATCH": "orange", "WARNING": "red", "FAULT": "gray"}
LABELS = {"NORMAL": "NORMAL", "WATCH": "HIGH TEMP", "WARNING": "WARNING", "FAULT": "SENSOR FAULT"}


def parse_line(line):
    """Turn 'sec,temp,rate,status' into a tuple, or None if the line is bad."""
    parts = line.strip().split(",")
    if len(parts) != 4:
        return None
    try:
        sec = float(parts[0])
        temp = float(parts[1])
        rate = float(parts[2])
    except ValueError:
        return None
    status = parts[3].strip()
    if status not in COLORS:
        return None
    return sec, temp, rate, status


def time_to_limit(temp, rate):
    """Minutes until WARN_TEMP at the current rate of rise, or None."""
    if temp >= WARN_TEMP or rate < MIN_RATE_FOR_PREDICTION:
        return None
    return (WARN_TEMP - temp) / rate


def fmt_minutes(m):
    total = int(round(m * 60))
    if total >= 3600:
        return "more than 1 hour"
    return f"{total // 60} min {total % 60:02d} s"


def advice_for(temp, rate, status):
    """Return (advice text, colour)."""
    if status == "FAULT":
        return "Sensor problem - check the sensor wiring.", "gray"
    left = time_to_limit(temp, rate)
    if status == "WARNING":
        if temp <= WARN_TEMP and rate >= RAPID_RATE:
            return ("RAPID HEATING - pull over safely now. Likely cooling problem "
                    "(coolant, fan or blockage). Idle, then switch off."), "red"
        return ("OVERHEATING - pull over safely. Idle the engine briefly, then switch "
                "off. Do not open the radiator cap while hot."), "red"
    if status == "WATCH":
        msg = "Engine is hot - ease off speed and load, switch off the AC."
        if left is not None:
            msg += f" About {fmt_minutes(left)} to the danger limit."
        return msg, "darkorange"
    if left is not None and rate >= 2.0:
        return (f"Temperature rising - about {fmt_minutes(left)} to the danger "
                "limit if this continues. Watch the gauge."), "goldenrod"
    return "All good - continue driving.", "green"


class SerialReader:
    def __init__(self, port, baud=9600):
        import serial  # pip install pyserial
        self.ser = serial.Serial(port, baud, timeout=0.1)
        time.sleep(2)  # the Arduino resets when the port opens

    def poll(self):
        rows = []
        while self.ser.in_waiting:
            line = self.ser.readline().decode(errors="ignore")
            row = parse_line(line)
            if row:
                rows.append(row)
        return rows


class FileReader:
    """Replays Arduino readings saved in a text file (for example copied from
    the Wokwi serial monitor). One line = seconds,temp,rate,status"""

    def __init__(self, path):
        self.rows = []
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                row = parse_line(line)
                if row:
                    self.rows.append(row)
        if not self.rows:
            raise SystemExit(
                "No valid readings found in the file. Each line must look like: "
                "22,25.00,0.00,NORMAL"
            )
        print(f"Loaded {len(self.rows)} readings from {path}")
        self.i = 0

    def poll(self):
        if self.i >= len(self.rows):
            return []
        row = self.rows[self.i]
        self.i += 1
        return [row]


class DemoReader:
    """Generates fake readings so the dashboard can be tested without hardware."""

    # (number of samples, temperature change per sample in deg C)
    PHASES = [(15, 0.0), (20, 0.15), (20, 0.35), (20, 0.6), (5, None), (10, -0.8)]

    def __init__(self):
        self.i = 0
        self.temp = 25.0
        self.hist = []
        self.plan = []
        for count, delta in self.PHASES:
            self.plan += [delta] * count

    def poll(self):
        delta = self.plan[self.i % len(self.plan)]
        sec = self.i * 2
        if self.i % len(self.plan) == 0:
            self.temp = 25.0
            self.hist = []
        self.i += 1

        if delta is None:  # simulate a disconnected sensor
            self.hist = []
            return [(sec, 0.0, 0.0, "FAULT")]

        self.temp += delta
        self.hist.append(self.temp)
        self.hist = self.hist[-6:]
        rate = 0.0
        if len(self.hist) == 6:
            rate = (self.hist[-1] - self.hist[0]) / (5 * 2 / 60.0)

        if self.temp > WARN_TEMP or rate >= RAPID_RATE:
            status = "WARNING"
        elif self.temp >= HIGH_TEMP:
            status = "WATCH"
        else:
            status = "NORMAL"
        return [(sec, round(self.temp, 2), round(rate, 2), status)]


def write_summary(secs, temps, rates, stats, path="engineguard_summary.txt"):
    if not secs:
        return
    good = [(s, t, r, st) for s, t, r, st in zip(secs, temps, rates, stats) if st != "FAULT"]
    lines = ["ENGINEGUARD TRIP SUMMARY", "-" * 28]
    duration = secs[-1] - secs[0]
    lines.append(f"Duration            : {int(duration // 60)} min {int(duration % 60)} s")
    lines.append(f"Readings            : {len(secs)}")
    if good:
        lines.append(f"Highest temperature : {max(t for _, t, _, _ in good):.1f} C")
        lines.append(f"Fastest rise        : {max(r for _, _, r, _ in good):.1f} C/min")
    step = (secs[1] - secs[0]) if len(secs) > 1 else 2
    for st in ("NORMAL", "WATCH", "WARNING", "FAULT"):
        n = stats.count(st)
        lines.append(f"Time in {LABELS[st]:<12}: {n * step / 60:.1f} min")
    events = sum(1 for i, st in enumerate(stats) if st == "WARNING" and (i == 0 or stats[i - 1] != "WARNING"))
    lines.append(f"Warning events      : {events}")
    if events:
        lines.append("Note: repeated warnings point to a cooling-system problem. "
                     "Get the engine checked at the next service.")
    text = "\n".join(lines)
    print("\n" + text)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(f"\nSummary saved to {path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", help="serial port, e.g. COM3")
    ap.add_argument("--baud", type=int, default=9600)
    ap.add_argument("--demo", action="store_true", help="use fake data")
    ap.add_argument("--file", help="replay Arduino readings saved in a text file")
    ap.add_argument("--log", default="engineguard_log.csv")
    args = ap.parse_args()

    if args.demo:
        reader = DemoReader()
        interval_ms = 500
    elif args.file:
        reader = FileReader(args.file)
        interval_ms = 500
    elif args.port:
        reader = SerialReader(args.port, args.baud)
        interval_ms = 300
    else:
        ap.error("give --port COMx, --file readings.txt, or use --demo")

    secs, temps, rates, stats = [], [], [], []

    logfile = open(args.log, "w", newline="")
    writer = csv.writer(logfile)
    writer.writerow(["seconds", "temp_c", "rate_c_per_min", "status"])

    fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(10, 7))
    fig.subplots_adjust(top=0.90, bottom=0.17, hspace=0.15)
    advice_txt = fig.text(0.5, 0.05, "", ha="center", va="center", fontsize=12,
                          fontweight="bold", wrap=True,
                          bbox=dict(boxstyle="round,pad=0.5", fc="white", ec="gray"))

    def update(_):
        for row in reader.poll():
            secs.append(row[0])
            temps.append(row[1] if row[3] != "FAULT" else math.nan)
            rates.append(row[2] if row[3] != "FAULT" else math.nan)
            stats.append(row[3])
            writer.writerow(row)
        logfile.flush()
        if not secs:
            return

        current = stats[-1]
        cur_temp = temps[-1]
        cur_rate = rates[-1]

        ax1.clear()
        ax2.clear()

        ax1.plot(secs, temps, color="steelblue")
        ax1.scatter(secs, temps, c=[COLORS[s] for s in stats], s=18, zorder=3)
        ax1.axhline(HIGH_TEMP, ls=":", color="orange", lw=1, label=f"High temp ({HIGH_TEMP:.0f} C)")
        ax1.axhline(WARN_TEMP, ls="--", color="red", lw=1, label=f"Danger limit ({WARN_TEMP:.0f} C)")

        if current != "FAULT":
            left = time_to_limit(cur_temp, cur_rate)
            if left is not None and left <= 10:
                ax1.plot([secs[-1], secs[-1] + left * 60], [cur_temp, WARN_TEMP],
                         ls=":", color="red", lw=2, label="Projected rise")
        ax1.set_ylabel("Temperature (C)")
        ax1.legend(loc="upper left", fontsize=8)
        ax1.grid(True, alpha=0.3)

        ax2.plot(secs, rates, color="purple")
        ax2.axhline(RAPID_RATE, ls="--", color="red", lw=1, label="Rapid-rise limit")
        ax2.set_ylabel("Rate of rise (C/min)")
        ax2.set_xlabel("Time (s)")
        ax2.legend(loc="upper left", fontsize=8)
        ax2.grid(True, alpha=0.3)

        shown_temp = "--" if math.isnan(cur_temp) else f"{cur_temp:.1f} C"
        left_text = ""
        if current != "FAULT":
            left = time_to_limit(cur_temp, cur_rate)
            if left is not None:
                left_text = f"   |   Time to {WARN_TEMP:.0f} C: {fmt_minutes(left)}"
        fig.suptitle(f"EngineGuard   {shown_temp}   {LABELS[current]}{left_text}",
                     color=COLORS[current], fontsize=14, fontweight="bold")

        msg, colour = advice_for(cur_temp if not math.isnan(cur_temp) else 0.0,
                                 cur_rate if not math.isnan(cur_rate) else 0.0, current)
        advice_txt.set_text(msg)
        advice_txt.set_color(colour)

    anim = FuncAnimation(fig, update, interval=interval_ms, cache_frame_data=False)
    try:
        plt.show()
    finally:
        logfile.close()
        write_summary(secs, temps, rates, stats)


if __name__ == "__main__":
    main()
