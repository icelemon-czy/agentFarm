# AgentFarm 本地养花 Agent 实施计划

## Summary

`agentFarm/` 按运行端分成两块：

- `host/`: 控制主机上的 Agent、Python 环境、配置、日志、Claude skill、调度脚本。
- `esp32/`: ESP32 植物浇水设备端固件和设备配置。

配置贴近所属运行端：Host 只读 `host/config.yaml`，ESP32 只读 Arduino 原生的 `esp32/plant_watering_device/config.h`。ESP32 固件目录使用业务名 `plant_watering_device`，避免把硬件设备端误叫成 Agent。

## Directory Boundaries

```text
Host Agent:
  host/config.example.yaml        Host 配置模板
  host/config.yaml                Host 私密配置，不提交
  host/agent/                     Python Agent 源码和测试
  host/bin/                       本机运行脚本
  host/data/                      Agent 运行日志和 jsonl 状态
  host/scheduler/                 launchd/cron 定时运行配置
  host/.venv/                     Python 虚拟环境，运行时生成

Claude CLI 项目交互层:
  .claude/skills/plant-watering/       Claude CLI 决策 skill
  .claude/skills/plant-status/         只读状态诊断 skill
  .claude/skills/plant-config-check/   只读配置检查 skill
  .claude/skills/plant-log-review/     只读日志分析 skill

ESP32 植物浇水设备端:
  esp32/plant_watering_device/
    plant_watering_device.ino
    config.example.h              ESP32 配置模板
    config.h                      ESP32 私密配置，不提交

本地 MQTT 服务:
  host/agent/src/agent_farm/local_broker.py
```

## Architecture

```mermaid
flowchart TB
  User["你 / Claude CLI<br/>项目根目录"] --> Skill[".claude/skills/plant-watering"]

  subgraph Host["控制主机"]
    HostConfig["host/config.yaml"]
    Venv["host/.venv Python 3.10"]
    Agent["host/agent/src/agent_farm"]
    Data["host/data/*.jsonl"]
    Scheduler["host/scheduler launchd/cron"]
    Broker["amqtt MQTT broker"]
  end

  subgraph ESP32["ESP32 植物浇水设备端"]
    Firmware["esp32/plant_watering_device"]
    FirmwareRuntime["Firmware Runtime"]
    DeviceConfig["config.h"]
    Sensors["DHT11 / 土壤湿度 / 水位 / 光照"]
    Actuators["水泵 / LED / 蜂鸣器 / LCD"]
    Guard["限时 / 水位 / 断线关泵"]
    Sensors --> FirmwareRuntime
    FirmwareRuntime --> Guard
    Guard --> Actuators
  end

  Skill --> Agent
  Agent --> Skill
  Venv --> Agent
  HostConfig --> Agent
  Agent <--> Data
  Scheduler --> Agent
  Agent <--> Broker
  Firmware --> FirmwareRuntime
  DeviceConfig --> FirmwareRuntime
  Broker <--> FirmwareRuntime
```

## Local Technical Path

- 用户编辑 `host/config.yaml` 配置 Claude、MQTT、植物和安全阈值。
- 用户复制 `config.example.h` 为 `config.h`，配置 WiFi、Host 局域网 IP、ESP32 device id。
- `host/config.yaml` 的 `mqtt.device_id` 必须等于 `config.h` 的 `DEVICE_ID`。
- Arduino IDE 编译 `plant_watering_device.ino` 前，同目录必须存在 `config.h`。
- MQTT broker 由 `host/.venv` 里的 `amqtt` 提供，不全局安装系统服务。
- Claude CLI 不自建替代 CLI；Python 直接从 `host/config.yaml` 读取 Claude CLI 命令和参数，并从项目根目录调用 Claude。
- Claude 项目级 skills 放在项目根 `.claude/skills/`，不放在 `host/` 下。
- `plant-status`、`plant-config-check`、`plant-log-review` 是只读诊断 skills；它们不发布 MQTT 命令、不修改配置、不触发硬件。
- 调度优先用用户级 `launchd`，cron 仅作为 fallback。

## MQTT Interface

固定 topic，`device_id` 默认 `esp32-01`：

```text
plant/esp32-01/telemetry
plant/esp32-01/status
plant/esp32-01/cmd
plant/esp32-01/ack
```

ESP32 telemetry：

```json
{
  "device_id": "esp32-01",
  "seq": 123,
  "uptime_ms": 456789,
  "temp_c": 26.4,
  "air_humidity": 61.0,
  "soil_percent": 43.2,
  "light_raw": 812,
  "water_level": 3.1,
  "pump_state": "off",
  "led_state": "off"
}
```

命令 payload v1 使用简单键值串，避免 ESP32 额外 JSON 解析库：

```text
id=water-20260625T153000;action=pump;duration_ms=3000
id=manual-led-on;action=led;value=on
id=status-check;action=status
```

ACK：

```json
{
  "command_id": "water-20260625T153000",
  "accepted": true,
  "executed": true,
  "reason": "ok"
}
```

## Implementation Changes

- ESP32 firmware 从综合物联网 `wifi.ino` 派生，不改原文件。
- ESP32 移除原 `auto_on/auto_off` 自动判断，改为只执行白名单命令。
- ESP32 保留硬保护：水位 `<= 2.0` 禁止开泵，单次开泵最多 `5000ms`，MQTT 断线立即关泵，未知命令拒绝。
- Python Agent 每次 tick 读取最新 telemetry，调用 Claude Skill 生成 `no_action`、`water` 或 `alert`。
- `safety_gate.py` 二次校验 Claude 决策：冷却时间、每日次数、最大泵时长、最低水位、设备在线状态。
- 所有状态、决策、命令和 ack 写入 `host/data/*.jsonl`。

## Test Plan

- Host 能从 `host/config.yaml` 或 `host/config.example.yaml` 加载配置。
- ESP32 固件在缺少 `config.h` 时给出明确编译错误。
- 复制 `config.example.h` 为 `config.h` 后，ESP32 固件不再因为配置头文件缺失报错。
- Python MQTT broker 能在 venv 中启动。
- Python smoke test 能 publish/subscribe MQTT。
- ESP32 能连接 Host broker，并持续发布 telemetry。
- 只读诊断 skills 能说明状态、配置和日志，不指导直接发布 `cmd` 或执行硬件命令。
- 手动发送 `led on/off`、`status`、`pump 1000ms`，ESP32 正确执行并返回 ack。
- 水位低、超长 `duration_ms`、MQTT 断线、未知命令时，ESP32 拒绝或关泵。
- Claude 输出非法 JSON、设备 offline、telemetry 过旧时，Python 不发布硬件命令。
- launchd/cron 在非交互环境下能找到 `.venv`、项目路径和 Claude CLI。

## Assumptions

- 原厂教学目录不修改，只复制/派生需要的 ESP32 逻辑。
- v1 不使用巴法云，不暴露 MQTT 到公网。
- v1 不全局安装 Python 包或系统服务。
- v1 只完成浇水 Agent；补光、日报、病虫害识别后续再扩展。
