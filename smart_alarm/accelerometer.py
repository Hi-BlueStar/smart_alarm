# -*- coding: utf-8 -*-
"""
ADXL345 三軸加速度計操作封裝。

提供基本初始化、加速度讀取與震動判斷工具，供智慧鬧鐘判斷
使用者是否真的起床並拿起裝置。
"""
import ustruct as struct
import utime as time
import uasyncio as asyncio
from machine import I2C

from . import config


class ADXL345:
    """ADXL345 加速度計驅動。"""

    ADDRESS = 0x53
    SCALE = 0.0039  # g/LSB（FULL_RES 模式下約為 3.9mg）

    def __init__(self, i2c: I2C, addr: int = ADDRESS):
        self.i2c = i2c
        self.addr = addr
        self._init_device()

    def _init_device(self) -> None:
        """開啟量測模式並設定量測範圍。"""
        # 量測範圍設為 +-16g，FULL_RES 模式
        self.i2c.writeto_mem(self.addr, 0x31, b"\x0B")
        # 啟動量測
        self.i2c.writeto_mem(self.addr, 0x2D, b"\x08")
        # 設定資料速率 100 Hz
        self.i2c.writeto_mem(self.addr, 0x2C, b"\x0A")

    def raw_xyz(self):
        """讀取原始資料並轉為整數。"""
        data = self.i2c.readfrom_mem(self.addr, 0x32, 6)
        return struct.unpack("<hhh", data)

    def acceleration(self):
        """回傳各軸加速度（單位：g）。"""
        x, y, z = self.raw_xyz()
        return (
            x * self.SCALE,
            y * self.SCALE,
            z * self.SCALE,
        )

    def magnitude(self) -> float:
        """計算總合加速度大小（g）。"""
        x, y, z = self.acceleration()
        return (x * x + y * y + z * z) ** 0.5


class AccelerometerMonitor:
    """
    震動監控器。

    提供 `wait_for_shake()`，等待使用者持續晃動裝置達到門檻，
    可用於自動停止鬧鐘。
    """

    def __init__(
        self,
        sensor: ADXL345,
        threshold_g: float = config.SHAKE_THRESHOLD_G,
        hold_time: float = config.SHAKE_HOLD_TIME,
        poll_interval: float = config.ACCEL_POLL_INTERVAL,
    ):
        self.sensor = sensor
        self.threshold_g = threshold_g
        self.hold_ms = int(hold_time * 1000)
        self.poll_ms = int(poll_interval * 1000)

    async def wait_for_shake(self, stop_flag) -> bool:
        """
        監聽直到持續超過門檻或收到 stop_flag。
        stop_flag 需提供 `is_set()` 方法（如 asyncio.Event）。
        """
        start_ms = None
        while not stop_flag.is_set():
            magnitude = self.sensor.magnitude()
            if magnitude >= self.threshold_g:
                if start_ms is None:
                    start_ms = time.ticks_ms()
                else:
                    elapsed = time.ticks_diff(time.ticks_ms(), start_ms)
                    if elapsed >= self.hold_ms:
                        return True
            else:
                start_ms = None
            await asyncio.sleep_ms(self.poll_ms)
        return False
