from __future__ import annotations

import asyncio
import signal
import sys


BROKER_CONFIG = {
    "listeners": {
        "default": {
            "type": "tcp",
            "bind": "0.0.0.0:1883",
        }
    },
    "sys_interval": 10,
    "auth": {"allow-anonymous": True},
    "topic-check": {"enabled": False},
}


async def _run() -> None:
    try:
        from amqtt.broker import Broker
    except ImportError as error:
        raise RuntimeError("Install dependencies with ./bin/setup_venv.sh first") from error

    broker = Broker(BROKER_CONFIG)
    stop = asyncio.Event()

    def request_stop() -> None:
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, request_stop)
        except NotImplementedError:
            pass

    await broker.start()
    print("Fallback MQTT broker listening on 0.0.0.0:1883")
    await stop.wait()
    await broker.shutdown()


def main() -> int:
    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        return 130
    except Exception as error:
        print(f"Fallback broker failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
