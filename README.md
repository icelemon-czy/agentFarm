# AgentFarm

这个仓库只放我们自己的实现，原厂教学例程不直接修改。

## 顶层结构

```text
agentFarm/
  README.md
  PLAN.md
  host/    运行在电脑上的 Agent
  esp32/   运行在 ESP32 上的植物浇水设备端
```

`host/` 是大脑和调度层。`esp32/` 是硬件设备端，只读传感器、上报状态、执行受限命令。

## 配置

Host 和 ESP32 分别有自己的配置文件：

```text
host/config.example.yaml   Host 配置模板
host/config.yaml           Host 私密配置，不提交

esp32/config.example.yaml  ESP32 配置模板
esp32/config.yaml          ESP32 私密配置，不提交
```

初始化配置：

```bash
cd /Users/chansteven/LLM/agentFarm
cp host/config.example.yaml host/config.yaml
cp esp32/config.example.yaml esp32/config.yaml
```

需要注意：

- `host/config.yaml` 里配置 Claude CLI、Host 侧 MQTT、植物信息和安全阈值。
- `esp32/config.yaml` 里配置 WiFi、Host 机器的局域网 IP、ESP32 device id。
- `host/config.yaml` 的 `mqtt.device_id` 必须和 `esp32/config.yaml` 的 `device.id` 一致。

生成 ESP32 Arduino 私密头文件：

```bash
cd /Users/chansteven/LLM/agentFarm
host/bin/setup_venv.sh
host/bin/render_esp32_secrets.sh
```

这会写入：

```text
esp32/plant_watering_device/secrets.h
```

Arduino IDE 编译前必须确认：

- `esp32/plant_watering_device/secrets.h` 已存在。
- 文件名是 `secrets.h`，不是 `secrete.h`。
- 如果你想完全手动配置，也可以把同目录的 `secrets.example.h` 复制成 `secrets.h` 后修改。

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
    render_esp32_secrets.sh
    mqtt_smoke_test.sh
    agent_tick.sh
  data/
  claude/skills/
  scheduler/
  .venv/
```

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
  config.example.yaml
  config.yaml
  plant_watering_device/
    plant_watering_device.ino
    secrets.example.h
    secrets.h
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
