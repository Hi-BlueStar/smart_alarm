# -*- coding: utf-8 -*-
"""
智慧鬧鐘模組封裝。

此模組整合網站設定、鬧鐘排程、音效播放、感測器監控與顯示功能。
僅需在主程式中匯入 `SmartAlarmApp` 後執行 `run()` 即可啟動系統。
"""

from .runtime import SmartAlarmApp

__all__ = ["SmartAlarmApp"]
