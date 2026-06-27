#include <WiFi.h>
#include <PubSubClient.h>
#include <LiquidCrystal_I2C.h>
#include <DHT.h>

#if defined(__has_include)
  #if __has_include("secrets.h")
    #include "secrets.h"
  #else
    #error "Missing secrets.h. Create esp32/config.yaml, then run host/bin/render_esp32_secrets.sh, or copy secrets.example.h to secrets.h and edit it."
  #endif
#else
  #include "secrets.h"
#endif

#ifndef WIFI_SSID
  #error "secrets.h must define WIFI_SSID"
#endif
#ifndef WIFI_PASSWORD
  #error "secrets.h must define WIFI_PASSWORD"
#endif
#ifndef MQTT_HOST
  #error "secrets.h must define MQTT_HOST"
#endif
#ifndef MQTT_PORT
  #error "secrets.h must define MQTT_PORT"
#endif
#ifndef DEVICE_ID
  #error "secrets.h must define DEVICE_ID"
#endif

// 业务逻辑速览：
// - Host Agent 负责“要不要浇水”的决策。
// - ESP32 只负责硬件侧：读传感器、上报状态、接收命令、执行安全动作。
// - MQTT 是 Host 和 ESP32 之间的中转站。
// - ESP32 接收的命令不是任意代码，只允许 status / led / buzzer / pump / pump_off。
// - 水泵永远有板端兜底：低水位不抽水、单次抽水不超过 MAX_PUMP_MS、断网/断 MQTT 立刻关泵。
// - 所以就算 Host Agent 或 Claude 出错，ESP32 也不能绕过这些硬件保护。

// AgentFarm ESP32 firmware.
//
// Business flow:
// 1. ESP32 connects to WiFi and the host-side MQTT broker.
// 2. ESP32 periodically reads sensors and publishes retained telemetry/status.
// 3. The Host Agent reads telemetry, asks Claude for a JSON decision, then sends
//    a small key-value command to plant/<device_id>/cmd.
// 4. ESP32 accepts only whitelisted commands and always applies local hardware
//    safety checks before moving the pump.
//
// This board does not make plant-care decisions. It is the hardware endpoint:
// read sensors, display status, execute safe commands, and fail closed.

// Pin mapping for the plant watering board.
#define dht11Pin 4
#define ledPin 12
#define buzzerPin 15
#define INAPin 18
#define INBPin 19
#define soilPin 33
#define waterPin 34
#define lightPin 35

// Runtime timing and hardware safety limits.
const unsigned long TELEMETRY_INTERVAL_MS = 2000;
const unsigned long DISPLAY_INTERVAL_MS = 1000;
const unsigned long MQTT_RETRY_INTERVAL_MS = 2000;
const unsigned long MAX_PUMP_MS = 5000;
const float MIN_WATER_LEVEL = 2.0;

// Hardware and network clients.
WiFiClient espClient;
PubSubClient client(espClient);
DHT dht(dht11Pin, DHT11);
LiquidCrystal_I2C lcd(0x27, 16, 2);

// MQTT topic contract. DEVICE_ID must match host/config.yaml.
String topicTelemetry = String("plant/") + DEVICE_ID + "/telemetry";
String topicStatus = String("plant/") + DEVICE_ID + "/status";
String topicCmd = String("plant/") + DEVICE_ID + "/cmd";
String topicAck = String("plant/") + DEVICE_ID + "/ack";

// Loop scheduling state. millis() is used so the loop stays responsive.
unsigned long lastTelemetryAt = 0;
unsigned long lastDisplayAt = 0;
unsigned long lastMqttAttemptAt = 0;
unsigned long pumpStopAt = 0;
unsigned long seq = 0;

// Last known actuator states. These are also included in telemetry.
bool pumpRunning = false;
bool ledState = false;
bool buzzerState = false;

// Last sensor readings. readSensors() refreshes these before telemetry publish.
float tempC = NAN;
float airHumidity = NAN;
float soilPercent = 0;
float waterLevel = 0;
int lightRaw = 0;

// Turn pump off. This is called during startup, disconnects, low water, timeout,
// and explicit pump_off commands. The default behavior is fail-closed.
void stopPump() {
  analogWrite(INAPin, 255);
  analogWrite(INBPin, 255);
  pumpRunning = false;
  pumpStopAt = 0;
}

// Start pump for a bounded duration. Callers must validate duration and water
// level before reaching this function.
void startPump(unsigned long durationMs) {
  analogWrite(INAPin, 0);
  analogWrite(INBPin, 255);
  pumpRunning = true;
  pumpStopAt = millis() + durationMs;
}

// Commands use simple key-value payloads instead of JSON to keep ESP32 parsing
// small and predictable:
//   id=water-123;action=pump;duration_ms=1000
String valueFor(String payload, String key) {
  String prefix = key + "=";
  int start = payload.indexOf(prefix);
  if (start < 0) {
    return "";
  }
  start += prefix.length();
  int end = payload.indexOf(";", start);
  if (end < 0) {
    end = payload.length();
  }
  return payload.substring(start, end);
}

// Minimal JSON helpers for telemetry and ACK payloads.
String jsonString(String value) {
  value.replace("\\", "\\\\");
  value.replace("\"", "\\\"");
  return "\"" + value + "\"";
}

String jsonFloat(float value, int digits) {
  if (isnan(value)) {
    return "null";
  }
  return String(value, digits);
}

// Every command gets an ACK so the Host Agent can record whether the board
// accepted and executed it.
void publishAck(String commandId, bool accepted, bool executed, String reason) {
  String payload = "{";
  payload += "\"command_id\":" + jsonString(commandId) + ",";
  payload += "\"accepted\":" + String(accepted ? "true" : "false") + ",";
  payload += "\"executed\":" + String(executed ? "true" : "false") + ",";
  payload += "\"reason\":" + jsonString(reason);
  payload += "}";
  client.publish(topicAck.c_str(), payload.c_str(), false);
}

// Status is retained so the Host Agent can read the last known online/offline
// state even if it starts after the ESP32.
void publishStatus(const char* status) {
  client.publish(topicStatus.c_str(), status, true);
}

// Refresh all sensor values. Soil and water are converted from raw ADC values
// into simple business units used by the Host Agent.
void readSensors() {
  tempC = dht.readTemperature();
  airHumidity = dht.readHumidity();
  lightRaw = analogRead(lightPin);

  float soilRaw = analogRead(soilPin);
  float soilRatio = soilRaw / 4095.0;
  soilPercent = (1.0 - soilRatio) * 100.0;

  float waterRaw = analogRead(waterPin);
  waterLevel = waterRaw / 2000.0 * 4.0;
}

// Publish retained telemetry so a one-shot Host Agent tick can read the latest
// plant state without waiting for a fresh ESP32 message.
void publishTelemetry() {
  seq += 1;
  String payload = "{";
  payload += "\"device_id\":" + jsonString(DEVICE_ID) + ",";
  payload += "\"seq\":" + String(seq) + ",";
  payload += "\"uptime_ms\":" + String(millis()) + ",";
  payload += "\"temp_c\":" + jsonFloat(tempC, 1) + ",";
  payload += "\"air_humidity\":" + jsonFloat(airHumidity, 1) + ",";
  payload += "\"soil_percent\":" + jsonFloat(soilPercent, 1) + ",";
  payload += "\"light_raw\":" + String(lightRaw) + ",";
  payload += "\"water_level\":" + jsonFloat(waterLevel, 2) + ",";
  payload += "\"pump_state\":" + jsonString(pumpRunning ? "on" : "off") + ",";
  payload += "\"led_state\":" + jsonString(ledState ? "on" : "off");
  payload += "}";
  client.publish(topicTelemetry.c_str(), payload.c_str(), true);
}

// Local LCD display is only for humans near the board. It does not affect the
// Agent decision path.
void updateDisplay() {
  lcd.setCursor(0, 0);
  lcd.print("T:");
  if (isnan(tempC)) {
    lcd.print("--.-");
  } else {
    lcd.print(tempC, 1);
  }
  lcd.print(" H:");
  if (isnan(airHumidity)) {
    lcd.print("-- ");
  } else {
    lcd.print(airHumidity, 0);
    lcd.print(" ");
  }

  lcd.setCursor(0, 1);
  lcd.print("L:");
  lcd.print(lightRaw);
  lcd.print("   ");
  lcd.setCursor(8, 1);
  lcd.print("S:");
  lcd.print(soilPercent, 1);
  lcd.print("% ");
}

// LED is a manual actuator command. It has no plant-care decision logic.
void handleLed(String commandId, String value) {
  if (value == "on") {
    digitalWrite(ledPin, HIGH);
    ledState = true;
    publishAck(commandId, true, true, "ok");
  } else if (value == "off") {
    digitalWrite(ledPin, LOW);
    ledState = false;
    publishAck(commandId, true, true, "ok");
  } else {
    publishAck(commandId, false, false, "invalid_led_value");
  }
}

// Buzzer is used for manual testing and local alerts, for example low water.
void handleBuzzer(String commandId, String value) {
  if (value == "on") {
    digitalWrite(buzzerPin, HIGH);
    buzzerState = true;
    publishAck(commandId, true, true, "ok");
  } else if (value == "off") {
    digitalWrite(buzzerPin, LOW);
    buzzerState = false;
    publishAck(commandId, true, true, "ok");
  } else {
    publishAck(commandId, false, false, "invalid_buzzer_value");
  }
}

// Pump command business rule:
// - duration must be present and non-zero
// - duration must not exceed MAX_PUMP_MS
// - water level must be above MIN_WATER_LEVEL
// If any rule fails, the pump stays off and the command is rejected by ACK.
void handlePump(String commandId, String durationText) {
  unsigned long durationMs = durationText.toInt();
  if (durationMs == 0) {
    publishAck(commandId, false, false, "invalid_duration");
    return;
  }
  if (durationMs > MAX_PUMP_MS) {
    publishAck(commandId, false, false, "duration_too_long");
    return;
  }
  if (waterLevel <= MIN_WATER_LEVEL) {
    stopPump();
    digitalWrite(buzzerPin, HIGH);
    buzzerState = true;
    publishAck(commandId, false, false, "low_water_level");
    return;
  }
  startPump(durationMs);
  publishAck(commandId, true, true, "ok");
}

// MQTT command dispatcher. Only messages on topicCmd are processed, and only
// known actions are allowed. Unknown actions are rejected rather than ignored
// silently, so the Host Agent can log the reason.
void callback(char* rawTopic, byte* payload, unsigned int length) {
  String topic = String(rawTopic);
  String message = "";
  for (unsigned int i = 0; i < length; i++) {
    message += (char)payload[i];
  }

  if (topic != topicCmd) {
    return;
  }

  String commandId = valueFor(message, "id");
  String action = valueFor(message, "action");
  if (commandId.length() == 0) {
    commandId = "missing-id";
  }

  if (action == "status") {
    publishStatus("online");
    publishTelemetry();
    publishAck(commandId, true, true, "ok");
  } else if (action == "led") {
    handleLed(commandId, valueFor(message, "value"));
  } else if (action == "buzzer") {
    handleBuzzer(commandId, valueFor(message, "value"));
  } else if (action == "pump") {
    handlePump(commandId, valueFor(message, "duration_ms"));
  } else if (action == "pump_off") {
    stopPump();
    publishAck(commandId, true, true, "ok");
  } else {
    publishAck(commandId, false, false, "unknown_action");
  }
}

// WiFi connection loop. The pump is forced off while the board is disconnected
// because remote control and ACK reporting are unavailable.
void setupWifi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    stopPump();
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("WiFi connected: ");
  Serial.println(WiFi.localIP());
}

// Connect to MQTT with a last-will status of "offline". If the broker loses
// this ESP32 unexpectedly, subscribers can see the retained offline status.
bool connectMqtt() {
  if (client.connected()) {
    return true;
  }

  unsigned long now = millis();
  if (now - lastMqttAttemptAt < MQTT_RETRY_INTERVAL_MS) {
    return false;
  }
  lastMqttAttemptAt = now;

  stopPump();
  Serial.print("Connecting MQTT...");
  bool ok = client.connect(DEVICE_ID, topicStatus.c_str(), 1, true, "offline");
  if (!ok) {
    Serial.print("failed rc=");
    Serial.println(client.state());
    return false;
  }

  Serial.println("connected");
  client.subscribe(topicCmd.c_str(), 1);
  publishStatus("online");
  publishTelemetry();
  return true;
}

// Configure all board pins and start from a safe actuator state.
void initIo() {
  pinMode(lightPin, INPUT);
  pinMode(waterPin, INPUT);
  pinMode(soilPin, INPUT);
  pinMode(ledPin, OUTPUT);
  pinMode(buzzerPin, OUTPUT);
  pinMode(INAPin, OUTPUT);
  pinMode(INBPin, OUTPUT);
  digitalWrite(ledPin, LOW);
  digitalWrite(buzzerPin, LOW);
  stopPump();
}

// Initialize the local LCD splash screen.
void initLcd() {
  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("AgentFarm ready");
  lcd.setCursor(0, 1);
  lcd.print(DEVICE_ID);
  delay(1000);
  lcd.clear();
}

// Independent board-side pump safety. This runs even after a pump command was
// accepted, so the pump still stops if WiFi/MQTT drops, water becomes too low,
// or the requested duration has elapsed.
void enforcePumpSafety() {
  if (!pumpRunning) {
    return;
  }
  if (WiFi.status() != WL_CONNECTED || !client.connected()) {
    stopPump();
    return;
  }
  if (waterLevel <= MIN_WATER_LEVEL) {
    stopPump();
    digitalWrite(buzzerPin, HIGH);
    buzzerState = true;
    return;
  }
  if ((long)(millis() - pumpStopAt) >= 0) {
    stopPump();
  }
}

// One-time hardware and network setup.
void setup() {
  Serial.begin(9600);
  initIo();
  initLcd();
  dht.begin();
  setupWifi();
  client.setServer(MQTT_HOST, MQTT_PORT);
  client.setCallback(callback);
  client.setBufferSize(512);
}

// Main control loop:
// - keep WiFi/MQTT connected
// - handle inbound MQTT commands
// - publish telemetry on a timer
// - update LCD on a timer
// - enforce pump safety every pass
void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    stopPump();
    setupWifi();
  }

  if (connectMqtt()) {
    client.loop();
  }

  unsigned long now = millis();
  if (now - lastTelemetryAt >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryAt = now;
    readSensors();
    publishTelemetry();
  }

  if (now - lastDisplayAt >= DISPLAY_INTERVAL_MS) {
    lastDisplayAt = now;
    updateDisplay();
  }

  enforcePumpSafety();
}
