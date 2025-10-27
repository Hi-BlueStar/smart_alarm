# -*- coding: utf-8 -*-
"""
智慧鬧鐘核心流程。

SmartAlarmApp 負責整合所有模組，啟動 Wi-Fi、時間同步、
背景任務（顯示、網頁伺服器、鬧鐘排程、感測器）。
"""
import uasyncio as asyncio
import utime as time
import uos

from aiot_tools import connect_wifi, set_time, get_time
from machine import I2C, Pin

from . import config
from .alarm_manager import AlarmManager
from .audio_player import AudioPlayer
from .accelerometer import ADXL345, AccelerometerMonitor
from .display import DisplayManager
from .dht_sensor import DHT11Sensor
from .web import WebServer


class SmartAlarmApp:
    """整個專案的進入點。"""

    def __init__(self):
        self.alarm_manager = AlarmManager(
            storage_path=config.ALARM_STORAGE_FILE,
            timezone_offset=config.TIMEZONE_OFFSET,
            trigger_tolerance=config.ALARM_TRIGGER_TOLERANCE,
        )
        self.audio_player = AudioPlayer()
        self.display = DisplayManager()
        self.dht_sensor = DHT11Sensor()
        self.active_alarm = None
        self.active_alarm_event = None
        self.next_alarm_label = ""
        self.device_ip = ""
        self._wifi_ready = False
        self._stop_event = asyncio.Event()

        # 感測器初始化
        accel_i2c = I2C(
            config.I2C_ACCEL_ID,
            scl=Pin(config.ACCEL_SCL_PIN),
            sda=Pin(config.ACCEL_SDA_PIN),
        )
        self.accelerometer = ADXL345(accel_i2c)
        self.accel_monitor = AccelerometerMonitor(self.accelerometer)

        # Web 伺服器
        self.web_server = WebServer(
            alarm_manager=self.alarm_manager,
            status_provider=self._collect_status,
            stop_alarm_callback=self.stop_active_alarm,
            snooze_callback=self.snooze_active_alarm,
            audio_save_callback=self._save_audio_file,
        )

    # ------------------------------------------------------------------ #
    def run(self):
        """啟動應用程式。"""
        asyncio.run(self._main())

    async def _main(self):
        await self._initialize_network()
        self._refresh_next_alarm_label()
        await self.web_server.start()
        await self._start_background_tasks()

        # 主迴圈僅保持程式運行
        while True:
            await asyncio.sleep(60)

    async def _initialize_network(self):
        """連線 Wi-Fi 並同步時間。"""
        self._wifi_ready = connect_wifi(ssid=config.WIFI_SSID, password=config.WIFI_PASSWORD)
        if self._wifi_ready:
            set_time(timezone=config.TIMEZONE_OFFSET)
            import network

            wlan = network.WLAN(network.STA_IF)
            self.device_ip = wlan.ifconfig()[0]
        else:
            self.device_ip = "No Wi-Fi"

    async def _start_background_tasks(self):
        """啟動所有背景協程。"""
        asyncio.create_task(self._alarm_scheduler())
        asyncio.create_task(self._display_loop())
        asyncio.create_task(self.dht_sensor.measure_periodically(config.TEMPHUMI_REFRESH_INTERVAL, self._stop_event))

    # ------------------------------------------------------------------ #
    async def _alarm_scheduler(self):
        """定期檢查鬧鐘是否到期。"""
        while True:
            due = self.alarm_manager.check_due()
            if due:
                for alarm in due:
                    await self._trigger_alarm(alarm)
            await asyncio.sleep(config.ALARM_CHECK_INTERVAL)

    async def _trigger_alarm(self, alarm: dict):
        """當鬧鐘到期時啟動播放與震動監聽。"""
        if self.active_alarm:
            # 若已有鬧鐘響起，將新鬧鐘延後預設貪睡時間
            self.alarm_manager.snooze(alarm["id"], config.ALARM_AUTO_SNOOZE_MINUTES)
            return

        self.active_alarm = alarm
        self.active_alarm_event = asyncio.Event()
        label = alarm.get("label") or "{}:{:02d}".format(alarm["hour"], alarm["minute"])

        # 顯示器顯示提醒畫面
        self.display.show_alarm_active(label)

        # 播放音效
        self.audio_player.set_volume(alarm.get("volume", 1.0))
        asyncio.create_task(self.audio_player.play(config.AUDIO_STORAGE_FILE, loop=True))

        # 啟動搖晃監聽
        asyncio.create_task(self._monitor_shake_to_stop(alarm))

    async def _monitor_shake_to_stop(self, alarm: dict):
        """等待使用者持續搖晃後自動停止鬧鐘。"""
        if await self.accel_monitor.wait_for_shake(self.active_alarm_event):
            print("[SmartAlarmApp] 偵測到足夠晃動，自動停止鬧鐘。")
            await self._finalize_alarm(stop_type="shake")

    async def _finalize_alarm(self, stop_type: str = "manual"):
        """結束目前鬧鐘狀態，停止音效與更新畫面。"""
        if not self.active_alarm:
            return

        if self.active_alarm_event and not self.active_alarm_event.is_set():
            self.active_alarm_event.set()

        await self.audio_player.stop()
        alarm_id = self.active_alarm["id"]
        self.active_alarm = None
        self.active_alarm_event = None

        self._refresh_next_alarm_label()
        self.display.show_message("Alarm {}".format(stop_type))
        await asyncio.sleep(2)

        # 回到時鐘畫面
        date_str, weekday_str, time_str = get_time()
        self.display.show_clock(date_str, weekday_str, time_str, self.device_ip)

        return alarm_id

    def stop_active_alarm(self):
        """提供 Web API 呼叫，立即停止目前鬧鐘。"""
        if self.active_alarm:
            asyncio.create_task(self._finalize_alarm(stop_type="manual"))

    def snooze_active_alarm(self, minutes: int = config.ALARM_AUTO_SNOOZE_MINUTES):
        """提供 Web API 呼叫，對目前鬧鐘進行貪睡延後。"""
        if not self.active_alarm:
            return
        alarm_id = self.active_alarm["id"]
        self.alarm_manager.snooze(alarm_id, minutes)
        asyncio.create_task(self._finalize_alarm(stop_type="snooze"))

    # ------------------------------------------------------------------ #
    async def _display_loop(self):
        """定期更新 SSD1306 顯示內容。"""
        while True:
            self._refresh_next_alarm_label()
            date_str, weekday_str, time_str = get_time()
            self.display.set_next_alarm(self.next_alarm_label)
            if not self.active_alarm:
                self.display.show_clock(date_str, weekday_str, time_str, self.device_ip)
            await asyncio.sleep(config.DISPLAY_REFRESH_INTERVAL)

    def _refresh_next_alarm_label(self):
        """更新下一次鬧鐘顯示字串。"""
        alarms = self.alarm_manager.list_alarms()
        next_alarm = None
        now = time.time()
        for alarm in alarms:
            next_epoch = alarm.get("next_epoch")
            if not next_epoch:
                continue
            if next_epoch < now:
                continue
            if not next_alarm or next_epoch < next_alarm["next_epoch"]:
                next_alarm = alarm
        if next_alarm:
            hour = next_alarm["hour"]
            minute = next_alarm["minute"]
            label = next_alarm.get("label") or ""
            self.next_alarm_label = "{:02d}:{:02d} {}".format(hour, minute, label)
        else:
            self.next_alarm_label = ""

    def _collect_status(self) -> dict:
        """提供給 Web 伺服器的狀態查詢。"""
        date_str, weekday_str, time_str = get_time()
        temperature, humidity, updated = self.dht_sensor.readings()
        alarms = self.alarm_manager.list_alarms()
        active = self.active_alarm["id"] if self.active_alarm else None
        return {
            "time": {
                "date": date_str,
                "weekday": weekday_str,
                "time": time_str,
            },
            "wifi_ip": self.device_ip,
            "active_alarm": active,
            "alarms": alarms,
            "environment": {
                "temperature": temperature,
                "humidity": humidity,
                "updated": updated,
            },
            "audio_file": config.AUDIO_STORAGE_FILE,
            "audio_exists": _file_exists(config.AUDIO_STORAGE_FILE),
        }

    def _save_audio_file(self, path: str, data: bytes, append: bool = False):
        """儲存使用者上傳的音檔。"""
        if path != config.AUDIO_STORAGE_FILE:
            path = config.AUDIO_STORAGE_FILE
        mode = "ab" if append else "wb"
        with open(path, mode) as fp:
            if data:
                fp.write(data)
        if not append:
            print("[SmartAlarmApp] 音檔寫入：", path)


# ---------------------------------------------------------------------- #
def _file_exists(path: str) -> bool:
    try:
        stat = uos.stat(path)
        return (stat[0] & 0x4000) == 0
    except OSError:
        return False
