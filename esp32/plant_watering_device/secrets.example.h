#pragma once

// Copy this file to secrets.h only if you want to edit Arduino config by hand.
// Preferred path:
//   1. Copy esp32/config.example.yaml to esp32/config.yaml.
//   2. Edit WiFi, MQTT host, and device id in esp32/config.yaml.
//   3. Run host/bin/render_esp32_secrets.sh from the project root.
//
// secrets.h is private and is ignored by git.

#define WIFI_SSID "your-2.4g-wifi"
#define WIFI_PASSWORD "your-wifi-password"

// Use the host machine LAN IP address here, not localhost.
#define MQTT_HOST "192.168.1.23"
#define MQTT_PORT 1883

// Must match host/config.yaml mqtt.device_id.
#define DEVICE_ID "esp32-01"
