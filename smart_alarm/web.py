# -*- coding: utf-8 -*-
"""
簡易非同步 HTTP 伺服器。

提供設定鬧鐘、查詢狀態、上傳音效與控制鬧鐘的 API。
"""
import uasyncio as asyncio
import ujson as json
import utime as time
import ubinascii
import uos

from . import config


class WebServer:
    """基於 uasyncio 的輕量 HTTP 伺服器。"""

    def __init__(
        self,
        alarm_manager,
        status_provider,
        stop_alarm_callback,
        snooze_callback,
        audio_save_callback,
        port: int = config.WEB_SERVER_PORT,
        static_dir: str = config.WEB_STATIC_DIR,
        index_file: str = config.WEB_INDEX_FILE,
    ):
        self.alarm_manager = alarm_manager
        self.status_provider = status_provider
        self.stop_alarm_callback = stop_alarm_callback
        self.snooze_callback = snooze_callback
        self.audio_save_callback = audio_save_callback
        self.port = port
        self.static_dir = static_dir
        self.index_file = index_file
        self.server = None
        self._index_cache = None

    async def start(self):
        """啟動 HTTP 伺服器。"""
        self.server = await asyncio.start_server(self._handle_client, "0.0.0.0", self.port)
        print("[WebServer] listening on port", self.port)

    async def _handle_client(self, reader, writer):
        """處理單一 HTTP 連線。"""
        try:
            request_line = await reader.readline()
            if not request_line:
                await self._close(writer)
                return

            try:
                method, path, _ = request_line.decode().strip().split(" ")
            except ValueError:
                await self._respond(writer, 400, {"error": "bad request"})
                return

            headers = {}
            while True:
                header_line = await reader.readline()
                if not header_line or header_line in (b"\r\n", b"\n"):
                    break
                key, value = header_line.decode().split(":", 1)
                headers[key.lower()] = value.strip()

            content_length = int(headers.get("content-length", 0) or 0)

            if method == "POST" and path == "/api/audio":
                response = await self._handle_audio_stream(headers, reader, content_length)
            else:
                body = b""
                if content_length > 0:
                    body = await reader.readexactly(content_length)
                response = await self._route(method, path, headers, body)
            await self._write_raw(writer, response)
        except Exception as exc:
            print("[WebServer] 發生例外：", exc)
        finally:
            await self._close(writer)

    async def _route(self, method: str, path: str, headers: dict, body: bytes):
        """根據路徑分派對應處理。"""
        if path == "/":
            return self._http_response(200, "text/html", self._load_index())

        if path.startswith("/api/alarms"):
            if method == "GET":
                return self._json_response(200, {"alarms": self.alarm_manager.list_alarms()})
            if method == "POST":
                return self._create_alarm(body)
            if method == "DELETE":
                return self._delete_alarm(path)

        if path == "/api/status" and method == "GET":
            status = self.status_provider()
            return self._json_response(200, status)

        if path == "/api/control/stop" and method == "POST":
            self.stop_alarm_callback()
            return self._json_response(200, {"message": "alarm stopped"})

        if path == "/api/control/snooze" and method == "POST":
            payload = self._parse_json(body)
            minutes = payload.get("minutes", config.ALARM_AUTO_SNOOZE_MINUTES)
            self.snooze_callback(minutes)
            return self._json_response(200, {"message": "alarm snoozed", "minutes": minutes})

        return self._json_response(404, {"error": "not found"})

    # ------------------------------------------------------------------ #
    def _create_alarm(self, body: bytes):
        payload = self._parse_json(body)
        time_str = payload.get("time")
        if not time_str or ":" not in time_str:
            return self._json_response(400, {"error": "invalid time format"})
        hour_str, minute_str = time_str.split(":", 1)
        try:
            hour = int(hour_str)
            minute = int(minute_str)
        except ValueError:
            return self._json_response(400, {"error": "invalid time value"})

        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            return self._json_response(400, {"error": "time out of range"})

        repeat = payload.get("repeat", "once")
        weekdays = payload.get("weekdays", [])
        label = payload.get("label", "")
        volume = payload.get("volume", 1.0)

        alarm = self.alarm_manager.add_alarm(
            hour=hour,
            minute=minute,
            label=label,
            repeat=repeat,
            weekdays=weekdays,
            volume=volume,
        )
        return self._json_response(201, {"alarm": alarm})

    def _delete_alarm(self, path: str):
        parts = path.split("/")
        if len(parts) < 4:
            return self._json_response(400, {"error": "missing alarm id"})
        alarm_id = parts[-1]
        if self.alarm_manager.delete_alarm(alarm_id):
            return self._json_response(200, {"message": "deleted", "id": alarm_id})
        return self._json_response(404, {"error": "alarm not found"})

    async def _handle_audio_stream(self, headers: dict, reader, content_length: int):
        content_type = headers.get("content-type", "")
        filename = headers.get("x-filename", "").strip() or config.AUDIO_STORAGE_FILE
        save_path = self._resolve_audio_path(filename)

        if content_type.startswith("application/json"):
            body = b""
            if content_length > 0:
                body = await reader.readexactly(content_length)
            payload = self._parse_json(body)
            filename = payload.get("filename", filename)
            save_path = self._resolve_audio_path(filename)
            data_b64 = payload.get("data")
            if not data_b64:
                return self._json_response(400, {"error": "missing audio data"})
            try:
                raw = ubinascii.a2b_base64(data_b64)
            except Exception:
                return self._json_response(400, {"error": "invalid base64"})
            self.audio_save_callback(save_path, raw, append=False)
            return self._json_response(200, {"message": "audio uploaded", "path": save_path})

        if content_length == 0:
            return self._json_response(400, {"error": "content-length required"})

        remaining = content_length
        chunk_size = 4096
        first_chunk = True
        try:
            while remaining > 0:
                to_read = chunk_size if remaining > chunk_size else remaining
                chunk = await reader.readexactly(to_read)
                if not chunk:
                    break
                self.audio_save_callback(save_path, chunk, append=not first_chunk)
                first_chunk = False
                remaining -= len(chunk)
        except Exception as exc:
            return self._json_response(500, {"error": "stream write failed", "detail": str(exc)})

        if first_chunk:
            # 未收到任何資料
            self.audio_save_callback(save_path, b"", append=False)
        return self._json_response(200, {"message": "audio uploaded", "path": save_path})

    def _resolve_audio_path(self, filename: str) -> str:
        if filename.startswith("static/"):
            return "{}/{}".format(self.static_dir, filename.split("/", 1)[-1])
        return filename

    # ------------------------------------------------------------------ #
    def _parse_json(self, body: bytes) -> dict:
        if not body:
            return {}
        try:
            return json.loads(body.decode())
        except ValueError:
            return {}

    def _json_response(self, status: int, payload: dict) -> bytes:
        data = json.dumps(payload)
        return self._http_response(status, "application/json", data)

    def _load_index(self) -> str:
        if self._index_cache is None:
            path = "{}/{}".format(self.static_dir, self.index_file)
            try:
                with open(path, "r") as fp:
                    self._index_cache = fp.read()
            except OSError:
                self._index_cache = "<h1>Smart Alarm</h1><p>index.html 不存在。</p>"
        return self._index_cache

    def _http_response(self, status: int, content_type: str, body: str | bytes) -> bytes:
        if isinstance(body, str):
            body_bytes = body.encode()
        else:
            body_bytes = body
        reason = STATUS_TEXT.get(status, "OK")
        headers = [
            "HTTP/1.1 {} {}".format(status, reason),
            "Content-Type: {}".format(content_type),
            "Content-Length: {}".format(len(body_bytes)),
            "Connection: close",
            "",
            "",
        ]
        header_bytes = "\r\n".join(headers).encode()
        return header_bytes + body_bytes

    async def _write_raw(self, writer, data: bytes):
        try:
            writer.write(data)
            await writer.drain()
        except AttributeError:
            # Micropython V1.20 以前使用 awrite
            await writer.awrite(data)

    async def _close(self, writer):
        try:
            writer.close()
            if hasattr(writer, "wait_closed"):
                await writer.wait_closed()
        except Exception:
            pass


STATUS_TEXT = {
    200: "OK",
    201: "Created",
    400: "Bad Request",
    404: "Not Found",
    500: "Server Error",
}
