# AgentFarm

这个仓库只放我们自己的实现，原厂教学例程不直接修改。

## 顶层结构

```text
agentFarm/
  README.md
  PLAN.md
  .claude/skills/  Claude CLI 项目级 skills
  host/    运行在电脑上的 Agent
  esp32/   运行在 ESP32 上的植物浇水设备端
```

`.claude/` 是你在主项目里打开 Claude CLI 时使用的交互层。`host/` 是大脑和调度层。`esp32/` 是硬件设备端，只读传感器、上报状态、执行受限命令。

## 配置

Host 使用 YAML，ESP32 使用 Arduino 原生头文件：

```text
host/config.example.yaml   Host 配置模板
host/config.yaml           Host 私密配置，不提交

esp32/plant_watering_device/config.example.h  ESP32 配置模板
esp32/plant_watering_device/config.h          ESP32 私密配置，不提交
```

初始化配置：

```bash
cd /Users/chansteven/LLM/agentFarm
cp host/config.example.yaml host/config.yaml
cp esp32/plant_watering_device/config.example.h esp32/plant_watering_device/config.h
```

需要注意：

- `host/config.yaml` 里配置 Claude CLI、Host 侧 MQTT、植物信息和安全阈值。
- `esp32/plant_watering_device/config.h` 里配置 WiFi、Host 机器的局域网 IP、ESP32 device id。
- `host/config.yaml` 的 `mqtt.device_id` 必须和 `config.h` 的 `DEVICE_ID` 一致。

Arduino IDE 编译前必须确认：

- `esp32/plant_watering_device/config.h` 已存在。
- 文件名是 `config.h`，和 `plant_watering_device.ino` 在同一个目录。

## Host

```text
host/
  config.example.yaml
  config.yaml
  agent/
    src/           agent_farm Python package
    tests/         单元测试
    requirements.txt
  bin/
    setup_venv.sh
    mqtt_smoke_test.sh
    agent_tick.sh
  data/
  scheduler/
  .venv/
```

Claude 项目级 skills 位于项目根目录：

```text
.claude/skills/plant-watering/SKILL.md
.claude/skills/plant-status/SKILL.md
.claude/skills/plant-config-check/SKILL.md
.claude/skills/plant-log-review/SKILL.md
```

Host Agent 调用 Claude CLI 时会从项目根目录运行，让 Claude 能发现这些项目级 skills。

`plant-status`、`plant-config-check`、`plant-log-review` 是只读诊断 skills：它们可以读取日志、配置和 telemetry/status，但不发布 MQTT 命令、不改配置、不触发硬件动作。硬件动作仍然只走 Host/MQTT/ESP32 安全链路。

启动本机 MQTT broker：

```bash
cd /Users/chansteven/LLM/agentFarm
PYTHONPATH=host/agent/src host/.venv/bin/python -m agent_farm.local_broker
```

另开一个终端测试 MQTT：

```bash
cd /Users/chansteven/LLM/agentFarm
host/bin/mqtt_smoke_test.sh
```

跑一次 Agent dry-run：

```bash
host/bin/agent_tick.sh
```

默认 `host/config.yaml` 里 `safety.dry_run: true`，所以 Agent 只记录决策，不会真的给水泵发硬件命令。

## ESP32

```text
esp32/
  plant_watering_device/
    plant_watering_device.ino
    config.example.h
    config.h
```

用 Arduino IDE 烧录：

```text
esp32/plant_watering_device/plant_watering_device.ino
```

ESP32 不运行 Python，也不调用 Claude。它只负责：

- 读取 DHT11、土壤湿度、水位、光照
- 发布 telemetry/status 到 MQTT
- 执行 `status`、`led`、`buzzer`、`pump`、`pump_off`
- 做板端硬保护：低水位不抽水、单次抽水限时、断网关泵

## 数据流

```text
ESP32 传感器
  -> plant_watering_device 发布 telemetry/status 到 MQTT
  -> Host Agent 从 MQTT 读取状态
  -> Claude skill 只返回 JSON 决策
  -> Python safety_gate 二次校验
  -> 通过后发布 cmd 到 MQTT
  -> ESP32 执行白名单命令并返回 ack
```
