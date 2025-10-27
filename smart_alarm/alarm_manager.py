# -*- coding: utf-8 -*-
"""
鬧鐘排程管理模組。

提供鬧鐘新增、刪除、查詢、延後（貪睡）與狀態儲存等功能，
並能夠計算下一次觸發時間。所有設定都會儲存至 JSON 檔案，
讓重新啟動後仍可維持使用者的鬧鐘列表。
"""
import ujson as json
import utime as time
import os
import ubinascii


class AlarmManager:
    """鬧鐘排程管理器。"""

    def __init__(self, storage_path: str, timezone_offset: int = 8, trigger_tolerance: int = 0):
        self.storage_path = storage_path
        self.timezone_offset = timezone_offset
        self.trigger_tolerance = max(0, int(trigger_tolerance))
        self._alarms = []
        self._load()

    # ------------------------------------------------------------------ #
    # 資料存取
    # ------------------------------------------------------------------ #
    def _load(self) -> None:
        """從檔案讀取鬧鐘資料。"""
        try:
            with open(self.storage_path, "r") as fp:
                self._alarms = json.loads(fp.read())
                for alarm in self._alarms:
                    alarm.setdefault("enabled", True)
                    alarm.setdefault("repeat", "once")
                    alarm.setdefault("weekdays", [])
                    alarm.setdefault("label", "")
                    alarm.setdefault("volume", 1.0)
                    alarm.setdefault("next_epoch", self._next_epoch_for_alarm(alarm))
                    alarm.setdefault("last_triggered", None)
        except OSError:
            self._alarms = []
            self._persist()

    def _persist(self) -> None:
        """將鬧鐘資料寫回檔案。"""
        tmp_path = self.storage_path + ".tmp"
        with open(tmp_path, "w") as fp:
            fp.write(json.dumps(self._alarms))
        os.rename(tmp_path, self.storage_path)

    # ------------------------------------------------------------------ #
    # 公用介面
    # ------------------------------------------------------------------ #
    def list_alarms(self):
        """回傳目前所有鬧鐘（深拷貝避免外部修改）。"""
        return [dict(alarm) for alarm in self._alarms]

    def get_alarm(self, alarm_id: str):
        """取得特定鬧鐘。"""
        for alarm in self._alarms:
            if alarm["id"] == alarm_id:
                return dict(alarm)
        return None

    def add_alarm(
        self,
        hour: int,
        minute: int,
        label: str = "",
        repeat: str = "once",
        weekdays: list | None = None,
        volume: float = 1.0,
    ) -> dict:
        """新增鬧鐘。"""
        weekdays = weekdays or []
        alarm = {
            "id": self._generate_id(),
            "hour": hour,
            "minute": minute,
            "label": label,
            "repeat": repeat,
            "weekdays": weekdays,
            "volume": max(0.0, min(1.0, volume)),
            "enabled": True,
            "next_epoch": None,
            "last_triggered": None,
        }
        alarm["next_epoch"] = self._next_epoch_for_alarm(alarm)
        self._alarms.append(alarm)
        self._persist()
        return dict(alarm)

    def update_alarm(self, alarm_id: str, **fields) -> dict | None:
        """修改既有鬧鐘。"""
        for alarm in self._alarms:
            if alarm["id"] == alarm_id:
                for key, value in fields.items():
                    if key in ("hour", "minute", "label", "repeat", "weekdays", "volume", "enabled"):
                        alarm[key] = value
                alarm["next_epoch"] = self._next_epoch_for_alarm(alarm)
                self._persist()
                return dict(alarm)
        return None

    def delete_alarm(self, alarm_id: str) -> bool:
        """刪除特定鬧鐘。"""
        for idx, alarm in enumerate(self._alarms):
            if alarm["id"] == alarm_id:
                self._alarms.pop(idx)
                self._persist()
                return True
        return False

    def clear_all(self) -> None:
        """刪除所有鬧鐘。"""
        self._alarms = []
        self._persist()

    # ------------------------------------------------------------------ #
    # 排程判斷
    # ------------------------------------------------------------------ #
    def check_due(self, now_epoch: int | None = None) -> list:
        """檢查是否有鬧鐘到期，需要觸發。"""
        due = []
        now_epoch = now_epoch or time.time()
        for alarm in self._alarms:
            if not alarm.get("enabled", True):
                continue

            next_epoch = alarm.get("next_epoch")
            if next_epoch is None:
                alarm["next_epoch"] = self._next_epoch_for_alarm(alarm, now_epoch)
                self._persist()
                continue

            tolerance = self.trigger_tolerance

            if now_epoch + tolerance < next_epoch:
                # 未達觸發時間
                continue

            if next_epoch <= now_epoch + tolerance:
                alarm["last_triggered"] = now_epoch
                due.append(dict(alarm))
                self._update_after_trigger(alarm, now_epoch)
        if due:
            self._persist()
        return due

    def snooze(self, alarm_id: str, minutes: int = 5) -> dict | None:
        """將指定鬧鐘延後數分鐘。"""
        now_epoch = time.time()
        for alarm in self._alarms:
            if alarm["id"] == alarm_id:
                alarm["next_epoch"] = now_epoch + minutes * 60
                alarm["enabled"] = True
                self._persist()
                return dict(alarm)
        return None

    # ------------------------------------------------------------------ #
    # 內部工具
    # ------------------------------------------------------------------ #
    def _generate_id(self) -> str:
        raw = os.urandom(4)
        return ubinascii.hexlify(raw).decode("utf-8")

    def _next_epoch_for_alarm(self, alarm: dict, now_epoch: int | None = None):
        """計算下一次觸發時間（Unix epoch）。"""
        now_epoch = now_epoch or time.time()
        tm = list(time.localtime())
        tm[3] = int(alarm["hour"])
        tm[4] = int(alarm["minute"])
        tm[5] = 0
        target_epoch = self._mktime(tm)

        tolerance = self.trigger_tolerance
        repeat_mode = alarm.get("repeat", "once")

        if target_epoch < now_epoch - tolerance:
            if repeat_mode == "once":
                target_epoch += 24 * 3600
            else:
                target_epoch = self._advance_epoch(alarm, target_epoch)

        if target_epoch is None:
            alarm["enabled"] = False
            return None
        return target_epoch

    def _advance_epoch(self, alarm: dict, epoch: int) -> int | None:
        repeat_mode = alarm.get("repeat", "once")
        weekdays = alarm.get("weekdays", [])

        if repeat_mode == "once":
            alarm["enabled"] = False
            return None

        if repeat_mode == "daily":
            return epoch + 24 * 3600

        if repeat_mode == "weekday":
            return self._advance_to_weekdays(epoch, [0, 1, 2, 3, 4])

        if repeat_mode == "weekend":
            return self._advance_to_weekdays(epoch, [5, 6])

        if repeat_mode == "custom" and weekdays:
            return self._advance_to_weekdays(epoch, weekdays)

        return epoch + 24 * 3600

    def _advance_to_weekdays(self, epoch: int, weekdays: list) -> int:
        weekdays = sorted(set(int(x) % 7 for x in weekdays))
        while True:
            epoch += 24 * 3600
            tm = time.localtime(epoch)
            if tm[6] in weekdays:
                return epoch

    def _update_after_trigger(self, alarm: dict, now_epoch: int) -> None:
        next_epoch = self._advance_epoch(alarm, now_epoch)
        alarm["next_epoch"] = next_epoch
        if next_epoch is None:
            alarm["enabled"] = False

    @staticmethod
    def _mktime(tm_tuple):
        return time.mktime(
            (
                tm_tuple[0],
                tm_tuple[1],
                tm_tuple[2],
                tm_tuple[3],
                tm_tuple[4],
                tm_tuple[5],
                tm_tuple[6],
                tm_tuple[7],
            )
        )
