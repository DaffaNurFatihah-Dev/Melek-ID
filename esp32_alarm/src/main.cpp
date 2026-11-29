#include <Arduino.h>
#include <cstring>

namespace {
constexpr uint8_t BUZZER_PIN = 25;
constexpr uint8_t LED_PIN = 26;
constexpr unsigned long SIGNAL_TIMEOUT_MS = 2000;
constexpr unsigned long PULSE_MS = 250;
constexpr unsigned long REPEAT_MS = 900;
constexpr unsigned int BEEP_HZ = 1600;

enum class Mode { Offline, Idle, Alarm };

Mode mode = Mode::Offline;
unsigned long lastMessage = 0;
unsigned long alarmStarted = 0;
bool buzzing = false;
char command[8];
size_t commandLength = 0;
bool commandOverflow = false;

void setMode(Mode next, unsigned long now) {
  if (mode == next) return;
  mode = next;
  if (mode == Mode::Alarm) alarmStarted = now;
  Serial.println(mode == Mode::Alarm ? "ALARM" : mode == Mode::Idle ? "IDLE" : "OFFLINE");
}

void readCommands(unsigned long now) {
  while (Serial.available()) {
    const char byte = static_cast<char>(Serial.read());
    if (byte == '\r') continue;
    if (byte != '\n') {
      if (commandLength < sizeof(command) - 1) command[commandLength++] = byte;
      else commandOverflow = true;
      continue;
    }

    command[commandLength] = '\0';
    if (!commandOverflow) {
      if (strcmp(command, "ALARM") == 0) {
        lastMessage = now;
        setMode(Mode::Alarm, now);
      } else if (strcmp(command, "IDLE") == 0) {
        lastMessage = now;
        setMode(Mode::Idle, now);
      } else if (strcmp(command, "OFFLINE") == 0) {
        setMode(Mode::Offline, now);
      }
    }
    commandLength = 0;
    commandOverflow = false;
  }
}

void updateOutputs(unsigned long now) {
  if (mode != Mode::Offline && now - lastMessage >= SIGNAL_TIMEOUT_MS) {
    setMode(Mode::Offline, now);
  }
  const bool pulse = mode == Mode::Alarm && (now - alarmStarted) % REPEAT_MS < PULSE_MS;
  if (pulse != buzzing) {
    if (pulse) tone(BUZZER_PIN, BEEP_HZ);
    else noTone(BUZZER_PIN);
    buzzing = pulse;
  }
  digitalWrite(LED_PIN, pulse ? HIGH : LOW);
}
}

void setup() {
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);
  digitalWrite(LED_PIN, LOW);
  Serial.begin(115200);
  Serial.println("Melek id -- siap menerima status");
}

void loop() {
  const unsigned long now = millis();
  readCommands(now);
  updateOutputs(now);
  delay(5);
}
