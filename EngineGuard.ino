// EngineGuard - Arduino UNO sketch
// DS18B20 on D2, green LED D8, red LED D9, buzzer D10, I2C LCD on A4/A5

#include <OneWire.h>
#include <DallasTemperature.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

// ---------- Pins ----------
const uint8_t ONE_WIRE_PIN = 2;
const uint8_t BUZZER_PIN   = 10;
const uint8_t GREEN_LED    = 8;
const uint8_t RED_LED      = 9;

// ---------- Demo thresholds (tune after testing with real water) ----------
const float WARN_TEMP  = 60.0;  // deg C: Warning at or above this
const float WATCH_RATE = 3.0;   // deg C/min: Watch at or above this
const float WARN_RATE  = 6.0;   // deg C/min: Warning at or above this

// ---------- Timing ----------
const unsigned long SAMPLE_MS = 2000;  // read every 2 seconds
const int WINDOW = 5;                  // rate measured over 5 sample intervals (10 s)

OneWire oneWire(ONE_WIRE_PIN);
DallasTemperature sensors(&oneWire);
LiquidCrystal_I2C lcd(0x27, 16, 2);    // change to 0x3F if screen stays blank

enum Status { NORMAL, WATCH, WARNING, FAULT };
Status status = NORMAL;

float hist[WINDOW + 1];
int histCount = 0;
float temp = 0, rate = 0;
unsigned long lastSample = 0;

void pushReading(float t) {
  if (histCount < WINDOW + 1) {
    hist[histCount++] = t;
  } else {
    for (int i = 0; i < WINDOW; i++) hist[i] = hist[i + 1];
    hist[WINDOW] = t;
  }
}

const char* statusText(Status s) {
  switch (s) {
    case NORMAL:  return "NORMAL";
    case WATCH:   return "WATCH";
    case WARNING: return "WARNING";
    default:      return "FAULT";
  }
}

void updateOutputs() {
  bool blinkFast = (millis() / 250) % 2 == 0;
  bool beepSlow  = (millis() / 500) % 2 == 0;

  switch (status) {
    case NORMAL:
      digitalWrite(GREEN_LED, HIGH);
      digitalWrite(RED_LED, LOW);
      noTone(BUZZER_PIN);
      break;
    case WATCH:
      digitalWrite(GREEN_LED, blinkFast);
      digitalWrite(RED_LED, LOW);
      noTone(BUZZER_PIN);
      break;
    case WARNING:
      digitalWrite(GREEN_LED, LOW);
      digitalWrite(RED_LED, HIGH);
      if (beepSlow) tone(BUZZER_PIN, 2000);
      else noTone(BUZZER_PIN);
      break;
    case FAULT:
      digitalWrite(GREEN_LED, LOW);
      digitalWrite(RED_LED, blinkFast);
      noTone(BUZZER_PIN);
      break;
  }
}

void showLCD() {
  char line[17];
  char tb[8], rb[8];

  lcd.setCursor(0, 0);
  if (status == FAULT) {
    lcd.print("SENSOR ERROR    ");
    lcd.setCursor(0, 1);
    lcd.print("Check wiring    ");
    return;
  }
  dtostrf(temp, 5, 1, tb);
  dtostrf(rate, 5, 1, rb);
  snprintf(line, sizeof(line), "T%sC R%s/m", tb, rb);
  lcd.print(line);

  lcd.setCursor(0, 1);
  snprintf(line, sizeof(line), "Status:%-9s", statusText(status));
  lcd.print(line);
}

void setup() {
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(GREEN_LED, OUTPUT);
  pinMode(RED_LED, OUTPUT);

  Serial.begin(9600);
  sensors.begin();
  lcd.init();
  lcd.backlight();
  lcd.print("EngineGuard");
  lcd.setCursor(0, 1);
  lcd.print("Starting...");
  delay(1500);
  lcd.clear();
}

void loop() {
  unsigned long now = millis();

  if (now - lastSample >= SAMPLE_MS) {
    lastSample = now;

    sensors.requestTemperatures();
    float t = sensors.getTempCByIndex(0);

    if (t == DEVICE_DISCONNECTED_C) {
      status = FAULT;
      histCount = 0;
      rate = 0;
      Serial.print(now / 1000);
      Serial.println(",0,0,FAULT");
    } else {
      temp = t;
      pushReading(t);

      if (histCount > WINDOW) {
        float minutes = (WINDOW * SAMPLE_MS) / 60000.0;
        rate = (hist[WINDOW] - hist[0]) / minutes;
      } else {
        rate = 0;  // still collecting first readings
      }

      if (temp >= WARN_TEMP || rate >= WARN_RATE) status = WARNING;
      else if (rate >= WATCH_RATE)                status = WATCH;
      else                                        status = NORMAL;

      // CSV line for a future dashboard: seconds,temp,rate,status
      Serial.print(now / 1000);
      Serial.print(",");
      Serial.print(temp, 2);
      Serial.print(",");
      Serial.print(rate, 2);
      Serial.print(",");
      Serial.println(statusText(status));
    }
    showLCD();
  }

  updateOutputs();
}
