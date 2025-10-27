# -*- coding: utf-8 -*-
"""
DHT11 溫溼度模組封裝。

提供非同步更新介面，避免在主迴圈中阻塞太久。
"""
import utime as time
import uasyncio as asyncio
from machine import Pin
import dht

from . import config


class DHT11Sensor:
    """簡易封裝，負責定期更新溫濕度。"""

    def __init__(self, pin: int = config.DHT11_PIN):
        self.sensor = dht.DHT11(Pin(pin))
        self.last_measure_ts = 0
        self.temperature = None
        self.humidity = None

    async def measure_periodically(self, interval: int, stop_event) -> None:
        """非同步背景任務，每隔 interval 秒量測一次。"""
        while not stop_event.is_set():
            self.measure()
            await asyncio.sleep(interval)

    def measure(self) -> None:
        """立即量測一次。"""
        try:
            self.sensor.measure()
            self.temperature = self.sensor.temperature()
            self.humidity = self.sensor.humidity()
            self.last_measure_ts = time.time()
        except OSError as exc:
            print("[DHT11Sensor] 量測失敗：", exc)

    def readings(self):
        """回傳目前資料與更新時間。"""
        return self.temperature, self.humidity, self.last_measure_ts
