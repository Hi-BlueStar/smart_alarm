# 創意智慧鬧鐘軟硬體架構說明書

> 撰寫人：李鑑軒  
> 版本：v1.0（2025-10-27）

## 1. 總覽

整個系統由「ESP32-S2-mini」控制板作為核心，結合 ADXL345 加速度計、DHT11 溫濕度感測器、SSD1306 OLED 顯示器與蜂鳴器。  
軟體採模組化設計：背景使用 `uasyncio` 管理多個協程，網頁伺服器提供 REST API 與前端介面，鬧鐘邏輯集中在 `AlarmManager`。

```
┌────────────────┐
│  Web Browser    │
│  (控制台)       │
└──────┬─────────┘
       │ HTTP (JSON / RAW)
┌──────▼─────────┐
│ ESP32-S2-mini   │
│  ├ Runtime      │
│  ├ WebServer    │
│  ├ AlarmManager │
│  ├ AudioPlayer  │
│  ├ Display      │
│  └ Sensors      │
└──────┬─────────┘
       │ I2C / GPIO / PWM
 ┌─────▼────┐  ┌─────▼─────┐  ┌─────▼─────┐
 │ SSD1306  │  │ ADXL345    │  │ DHT11     │
 │ OLED     │  │ 三軸加速度 │  │ 溫溼度感測 │
 └──────────┘  └───────────┘  └───────────┘
              │
         ┌────▼───────┐
         │ 蜂鳴器/喇叭 │ (PWM)
         └────────────┘
```

## 2. 軟體模組簡介

| 模組 | 位置 | 說明 |
|------|------|------|
| `smart_alarm/runtime.py` | 執行入口，整合 Wi-Fi、時間同步、協程、事件管理。 |
| `smart_alarm/web.py` | 基於 `uasyncio` 的輕量 HTTP 伺服器，提供 REST API 與音檔串流上傳。 |
| `smart_alarm/alarm_manager.py` | 管理鬧鐘資料、計算下一次觸發時間、處理貪睡邏輯、JSON 持久化。 |
| `smart_alarm/audio_player.py` | 控制鈴聲播放，目前使用 PWM 蜂鳴器，保留 I2S 擴充可能。 |
| `smart_alarm/display.py` | 依 LAB11-2 風格更新 OLED，顯示時間和即將響起的鬧鐘。 |
| `smart_alarm/accelerometer.py` | 讀取 ADXL345，封裝晃動判定流程。 |
| `smart_alarm/dht_sensor.py` | 背景量測 DHT11，提供最新溫溼度給 API。 |
| `smart_alarm/config.py` | 所有可調參數集中管理（腳位、門檻、Wi-Fi 等）。 |
| `smart_alarm/static/index.html` | 前端控制台，使用 Fetch API 與 ESP32 互動。 |

### 背景任務協同（uasyncio）

- **_alarm_scheduler**：每秒檢查鬧鐘是否到期，觸發後交由 `_trigger_alarm` 處理。
- **_display_loop**：每秒更新 OLED 畫面，直接讀取 `AlarmManager` 計算出的下一筆鬧鐘資訊。
- **DHT11 任務**：每 60 秒量測環境資料，供 `/api/status` 回報。
- **Audio / Shake 監控**：在鬧鐘觸發後，並行播放音檔與等待 ADXL345 條件達成。

## 3. 硬體架構與腳位

| 裝置 | 介面 | ESP32 腳位 | 說明 |
|------|------|------------|------|
| SSD1306 OLED | I2C0 | SDA=6, SCL=7, 位址 0x3C | 顯示時間與下一個鬧鐘。 |
| ADXL345 | I2C1 | SDA=8, SCL=9 | 偵測晃動停止鬧鐘。 |
| DHT11 | GPIO | 5 | 每分鐘量測溫度與濕度。 |
| 蜂鳴器/喇叭 | PWM | 17（正），18（負） | 直接由 PWM 產生蜂鳴音。 |
| Wi-Fi | 內建 | — | 採用 `aiot_tools.connect_wifi` 連線。 |

> 註：若硬體接腳不同，只需修改 `smart_alarm/config.py` 對應常數即可。

## 4. 系統啟動流程

1. `main.py` 啟動 → 建立 `SmartAlarmApp` → 呼叫 `run()`
2. `runtime`：
   - 建立 `AlarmManager`（從 JSON 讀鬧鐘）。
   - 建立 `DisplayManager`、`AudioPlayer`、感測器物件。
   - 連上 Wi-Fi、NTP 校時。
   - 啟動 WebServer 和背景任務。
3. 使用者透過瀏覽器連到 ESP32 IP，使用介面管理鬧鐘。

## 5. 資料流與檔案

- **鬧鐘資料檔**：`smart_alarm_alarms.json`，存放所有鬧鐘設定，重啟後會自動載入。
- **音檔**：`alarm_sound.raw`，透過 `/api/audio` 覆寫或追加寫入。
- **狀態查詢**：`/api/status` 回傳 JSON（時間、環境、鬧鐘列表、音檔是否存在）。

## 6. 異常情境處理

- **OLED 找不到裝置**：`DisplayManager` 會顯示警示訊息，但系統仍能運作（只是無螢幕）。
- **Wi-Fi 連線失敗**：系統會顯示「No Wi-Fi」，仍可離線執行鬧鐘功能。
- **音檔不存在**：`AudioPlayer` 退回到 PWM 蜂鳴器模式。
- **音檔過大**：WebServer 以 4096 bytes 分段寫入，避免記憶體不足。

