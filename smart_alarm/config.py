# -*- coding: utf-8 -*-
"""
專案設定檔。

若硬體接腳或系統參數需要調整，請修改此處常數即可。
"""

# Wi-Fi 基本設定 ------------------------------------------------------------
WIFI_SSID = "WIFI_SSID"
WIFI_PASSWORD = "WIFI_PASSWORD"


# 儲存路徑與檔案名稱 --------------------------------------------------------
ALARM_STORAGE_FILE = "smart_alarm_alarms.json"
AUDIO_STORAGE_FILE = "alarm_sound.raw"  # 16-bit little-endian 單聲道 PCM
SYSTEM_STATE_FILE = "smart_alarm_state.json"


# 鬧鐘與播放參數 ------------------------------------------------------------
ALARM_CHECK_INTERVAL = 1  # 秒，檢查鬧鐘排程的頻率
ALARM_AUTO_SNOOZE_MINUTES = 5  # 多組鬧鐘同時響起時延後的預設分鐘數
ALARM_TRIGGER_TOLERANCE = 20  # 秒，允許觸發時間前後的誤差

# 音訊輸出
AUDIO_PLAYBACK_BACKEND = "pwm"  # PWM 蜂鳴模式；若改用 I2S，請設為 "i2s"
AUDIO_SAMPLE_RATE = 16000  # PCM 取樣率 (Hz)
AUDIO_CHUNK_SIZE = 4096  # 讀寫音檔的區塊大小 (bytes)


# ADXL345 加速度門檻 --------------------------------------------------------
SHAKE_THRESHOLD_G = 1  # g 值門檻
SHAKE_HOLD_TIME = 2.5  # 秒，需維持晃動的時間
ACCEL_POLL_INTERVAL = 0.1  # 秒，加速度取樣頻率


# SSD1306 顯示設定 ----------------------------------------------------------
DISPLAY_REFRESH_INTERVAL = 1  # 秒，畫面更新頻率
DISPLAY_I2C_ID = 0
DISPLAY_SCL_PIN = 7
DISPLAY_SDA_PIN = 6
DISPLAY_I2C_ADDRESS = 0x3C  # 若模組為 0x3D，請改為 0x3D


# ADXL345 與 DHT11 腳位 -----------------------------------------------------
I2C_ACCEL_ID = 1
ACCEL_SCL_PIN = 3
ACCEL_SDA_PIN = 2

DHT11_PIN = 5


# 喇叭/蜂鳴器腳位 -----------------------------------------------------------
SPEAKER_PWM_PIN = 17
SPEAKER_GROUND_PIN = 18

I2S_ID = 0
I2S_SCK_PIN = 13
I2S_WS_PIN = 12
I2S_SD_PIN = 10


# Web 伺服器設定 ------------------------------------------------------------
WEB_SERVER_PORT = 80
WEB_STATIC_DIR = "smart_alarm/static"
WEB_INDEX_FILE = "index.html"


# 其他可調整選項 ------------------------------------------------------------
TIMEZONE_OFFSET = 8  # UTC+8 (Taiwan)
TEMPHUMI_REFRESH_INTERVAL = 60  # 秒，溫濕度更新頻率
