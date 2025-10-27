# -*- coding: utf-8 -*-
"""
SSD1306 顯示模組封裝。

顯示面板以 LAB11-2 的寫法為參考，透過 bitmap_font_tool 的 draw_text
渲染當前時間與下一次鬧鐘資訊。
"""
from machine import I2C, Pin
try:
    from machine import SoftI2C
except ImportError:
    SoftI2C = None  # type: ignore

from ssd1306 import SSD1306_I2C
from bitmap_font_tool import set_font_path, draw_text

from . import config


# 嘗試載入點陣字型（若檔案不存在則忽略）
try:
    set_font_path("lib/fonts/fusion_bdf.12")
except OSError:
    pass


class DisplayManager:
    """SSD1306 顯示控制器。"""

    def __init__(
        self,
        i2c_id: int = config.DISPLAY_I2C_ID,
        scl_pin: int = config.DISPLAY_SCL_PIN,
        sda_pin: int = config.DISPLAY_SDA_PIN,
        width: int = 128,
        height: int = 64,
    ):
        self.oled = None
        self.address = getattr(config, "DISPLAY_I2C_ADDRESS", 0x3C)
        try:
            self.i2c = self._create_i2c(i2c_id, scl_pin, sda_pin)
            self._verify_device()
            self.oled = SSD1306_I2C(width, height, self.i2c, addr=self.address)
        except OSError as exc:
            self.i2c = None
            print("[DisplayManager] SSD1306 初始化失敗，顯示功能停用：", exc)
        self.next_alarm_str = ""

    def set_next_alarm(self, label: str) -> None:
        """更新下一次鬧鐘資訊字串。"""
        self.next_alarm_str = label

    def show_clock(self, date_str: str, weekday_str: str, time_str: str, wifi_ip: str = "") -> None:
        """渲染當前日期時間與下一次鬧鐘。"""
        if not self.oled:
            return
        self.oled.fill(0)
        draw_text(self.oled, "{} ({})".format(date_str, weekday_str), 0, 0)
        draw_text(self.oled, "時間：{}".format(time_str[:5]), 0, 16)
        if self.next_alarm_str:
            draw_text(self.oled, "下次鬧鐘：{}".format(self.next_alarm_str[:12]), 0, 32)
        else:
            draw_text(self.oled, "下次鬧鐘：未設定", 0, 32)
        if wifi_ip:
            draw_text(self.oled, "IP：{}".format(wifi_ip), 0, 48)
        self.oled.show()

    def show_alarm_active(self, label: str) -> None:
        """鬧鐘響起時顯示提醒畫面。"""
        if not self.oled:
            return
        self.oled.fill(0)
        draw_text(self.oled, "鬧鐘響起！", 0, 0)
        draw_text(self.oled, label[:12], 0, 20)
        draw_text(self.oled, "請搖晃停止", 0, 40)
        self.oled.show()

    def show_message(self, message: str) -> None:
        """顯示簡短訊息。"""
        if not self.oled:
            return
        self.oled.fill(0)
        draw_text(self.oled, message[:12], 0, 20)
        self.oled.show()

    # ------------------------------------------------------------------ #
    def _create_i2c(self, i2c_id: int, scl_pin: int, sda_pin: int):
        """建立 I2C 物件，必要時退回 SoftI2C。"""
        try:
            return I2C(i2c_id, scl=Pin(scl_pin), sda=Pin(sda_pin))
        except (ValueError, OSError):
            if SoftI2C is None:
                raise
            return SoftI2C(scl=Pin(scl_pin), sda=Pin(sda_pin), freq=400_000)

    def _verify_device(self):
        """確認 SSD1306 是否存在於匯流排上。"""
        if self.i2c is None:
            raise OSError("I2C 尚未初始化")
        devices = self.i2c.scan()
        if self.address not in devices:
            raise OSError("未偵測到 SSD1306，請檢查接線或 DISPLAY_I2C_ADDRESS 設定。掃描結果：{}".format(devices))
