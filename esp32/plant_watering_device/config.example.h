#pragma once

// Copy this file to config.h in the same Arduino sketch folder and edit it
// before uploading plant_watering_device.ino.
//
// config.h is private and is ignored by git.

#define WIFI_SSID "your-2.4g-wifi"
#define WIFI_PASSWORD "your-wifi-password"

// Use the host machine LAN IP address here, not localhost.
#define MQTT_HOST "192.168.1.23"
#define MQTT_PORT 1883

// Must match host/config.yaml mqtt.device_id.
#define DEVICE_ID "esp32-01"
