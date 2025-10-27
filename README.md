# 創意智慧鬧鐘專案啟動指南

> 適用硬體：ESP32-S2-Mini、SSD1306 OLED、ADXL345、DHT11、PWM/喇叭模組  
> 韌體：MicroPython 1.20 以上版本（含 uasyncio、I2S）

---

## 1. 專案結構與檔案說明

```
smart_alarm/
├── __init__.py          # 匯出 SmartAlarmApp 類別
├── config.py            # 所有硬體腳位與系統參數設定
├── alarm_manager.py     # 鬧鐘排程與資料儲存
├── audio_player.py      # 音效播放（I2S / PWM 蜂鳴 fallback）
├── accelerometer.py     # ADXL345 取樣與震動判斷
├── display.py           # SSD1306 顯示控制
├── dht_sensor.py        # DHT11 溫溼度非同步量測
├── runtime.py           # 整合流程（SmartAlarmApp）
├── web.py               # 簡易 HTTP API 與前端服務
└── static/
    └── index.html       # 管理介面的前端頁面

SMART_ALARM_SETUP.md     # 本說明文件
```

所有新增檔案皆位於 `smart_alarm` 目錄底下。

---

## 2. 硬體接線建議

| 功能          | GPIO 腳位 (可調) | 說明                                 |
|---------------|------------------|--------------------------------------|
| ADXL345 SDA   | 2                | 使用 I2C-1，對應 `config.ACCEL_SDA_PIN` |
| ADXL345 SCL   | 3                | 使用 I2C-1，對應 `config.ACCEL_SCL_PIN` |
| DHT11 DATA    | 5                | 依 `config.DHT11_PIN`                |
| SSD1306 SDA   | 6                | 依 `config.DISPLAY_SDA_PIN`          |
| SSD1306 SCL   | 7                | 依 `config.DISPLAY_SCL_PIN`          |
| 蜂鳴器 PWM    | 11               | 退回蜂鳴提示時使用                   |

> 若實際接腳不同，修改 `smart_alarm/config.py` 中對應常數即可；所有模組都會讀取同一份設定。

---

## 3. 開發環境準備

1. **安裝或升級 MicroPython**
   - 推薦使用 v1.20 以上 ESP32-S2 韌體，確保內建 `uasyncio` 與 `machine.I2S`。
   - 透過 `esptool.py` 或 Thonny 重新燒錄。

2. **複製專案檔案**
   - 將整個 `smart_alarm` 資料夾與 `SMART_ALARM_SETUP.md` 上傳至開發板（例如使用 `mpremote` 或 Thonny）。
   - 保留原有 `LABxx.py` 等檔案不動。

3. **設定主程式 (main.py)**
   - 新增（或覆寫）一個簡短啟動檔於開發板根目錄：
     ```python
     from smart_alarm import SmartAlarmApp

     if __name__ == "__main__":
         SmartAlarmApp().run()
     ```
   - 若需要保留原本 `main.py`，可改以 `boot.py` 或手動在 REPL 中執行上述程式碼。

4. **修改 Wi-Fi 與時間**
   - 編輯 `smart_alarm/config.py`：
     ```python
     WIFI_SSID = "你的 Wi-Fi"
     WIFI_PASSWORD = "你的密碼"
     TIMEZONE_OFFSET = 8  # 依所在地調整
     ```
   - 啟動後會自動透過 NTP 校時並顯示當前 IP。

---

## 4. 首次啟動步驟

1. **通電後預期流程**
   - OLED 顯示器會顯示「Smart Alarm」字樣與實時時間。
   - 若成功連網，左上角顯示 IP 位址；連線失敗則顯示 `No Wi-Fi`。
   - DHT11 量測每 60 秒更新一次，畫面中會顯示溫度與濕度。

2. **透過瀏覽器設定**
   - 在同一個無線網路下，於瀏覽器輸入顯示器上的 IP。
   - 控制台提供：
     - `新增鬧鐘`：可設定時間、標籤、重複模式、音量。
     - `停止鬧鐘 / 貪睡 5 分鐘` 按鈕。
     - `音檔上傳` 與 `ffmpeg` 轉檔指引。
     - 已設定鬧鐘列表，可逐筆刪除。

3. **鬧鐘觸發規則**
   - 每秒檢查一次鬧鐘排程。
   - 音效預設循環播放，直到：
     1. 在網頁介面按下「停止鬧鐘」，或
     2. 使用者持續晃動 ADXL345 超過 `config.SHAKE_THRESHOLD_G` (預設 1.6g) 並維持 `config.SHAKE_HOLD_TIME` 秒（預設 2.5s）。
   - 若鬧鐘響起時同時有另一組時程到達，後者會自動延後 `config.ALARM_AUTO_SNOOZE_MINUTES` 分鐘再提醒。

---

## 5. 參數調校建議

| 參數                          | 位置                | 用途說明                                              |
|-------------------------------|---------------------|-------------------------------------------------------|
| `SHAKE_THRESHOLD_G`           | `config.py`         | 判斷「晃動」的加速度門檻，數值愈大容忍度愈高        |
| `SHAKE_HOLD_TIME`             | `config.py`         | 持續超過門檻的時間（秒），避免誤觸                   |
| `ALARM_AUTO_SNOOZE_MINUTES`   | `config.py`         | 多組鬧鐘同時觸發時，自動延後的時間                   |
| `AUDIO_SAMPLE_RATE`           | `config.py`         | 播放的 PCM 取樣率，需與轉檔結果一致                  |
| `TEMPHUMI_REFRESH_INTERVAL`   | `config.py`         | DHT11 量測頻率（秒）                                  |
| `ALARM_CHECK_INTERVAL`        | `config.py`         | 檢查鬧鐘排程的頻率                                    |
| `DISPLAY_REFRESH_INTERVAL`    | `config.py`         | OLED 更新間隔（秒）                                   |

---

## 6. 常見疑難排解

### 6.1 無法連線到網站
- 確認 ESP32-S2 已取得 IP（顯示在 OLED 左上角）。
- 檢查 Wi-Fi SSID/密碼是否填寫正確，路由器是否允許 2.4GHz 連線。
- 若需固定 IP，可自行修改 `aiot_tools.connect_wifi` 或額外設定。

### 6.2 音效無聲或播放異常
- 若使用 I2S 喇叭，確認 SCK/WS/SD 腳位是否正確對應。
- 若僅有蜂鳴器，預期會聽到交錯高低音，屬正常行為。

### 6.3 晃動後仍無法停止鬧鐘
- 依需求降低 `SHAKE_THRESHOLD_G` 或縮短 `SHAKE_HOLD_TIME`。
- 確認 ADXL345 接線正確且 I2C 位址為 0x53。
- 可在 REPL 測試：
  ```python
  from smart_alarm.accelerometer import ADXL345
  from machine import I2C, Pin
  i2c = I2C(1, scl=Pin(9), sda=Pin(8))
  sensor = ADXL345(i2c)
  sensor.acceleration()  # 觀察輸出
  ```

### 6.4 OLED 顯示亂碼或不顯示
- 確認 [SSD1306] 接腳、電源與 I2C 位址 0x3C。
- 如需顯示中文字，可參考 `LAB10-2.py` 使用 `bitmap_font_tool` 自定字型。

---

## 7. 二次開發建議

- **資料備份**：鬧鐘設定儲存在 `smart_alarm_alarms.json`，可自行下載備份。
- **REST API 擴充**：`smart_alarm/web.py` 為純 Python，容易新增自訂路由（如批次匯入鬧鐘）。
- **自訂感測模式**：可在 `runtime.py` 中增加更多背景任務，例如上傳環境數據到雲端。
- **UI 客製化**：`smart_alarm/static/index.html` 可替換為自行設計的前端，或導入前端框架。

---

## 8. 常用指令速查

| 功能                 | 指令/操作                                                   |
|----------------------|-------------------------------------------------------------|
| MPRemote 上傳資料夾  | `mpremote cp -r smart_alarm :`                              |
| 查看裝置檔案         | `mpremote ls`                                               |
| 進入 REPL            | `mpremote repl`                                             |
| 停止目前正在響的鬧鐘 | 在網頁控制台點擊「停止鬧鐘」或透過 REPL 呼叫 `stop_active_alarm()` |

