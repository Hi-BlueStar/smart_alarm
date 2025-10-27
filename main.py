# -*- coding: utf-8 -*-
"""
ESP32-S2 進入點。

將此檔案放置於裝置根目錄後，開機便會啟動智慧鬧鐘系統。
"""

from smart_alarm import SmartAlarmApp


def main():
    """建立並啟動智慧鬧鐘應用程式。"""
    SmartAlarmApp().run()


if __name__ == "__main__":
    main()
