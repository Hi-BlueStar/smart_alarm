# -*- coding: utf-8 -*-
"""
音效播放模組。

預設使用 ESP32-S2 的 I2S 介面輸出 16-bit PCM 音訊。
若裝置或接線僅支援 PWM/buzzer，則會退回簡單方波提示音。
"""
import uasyncio as asyncio
import uos
from array import array

from . import config

try:
    from machine import I2S, Pin
except (ImportError, AttributeError):
    I2S = None  # type: ignore

try:
    from machine import PWM
except (ImportError, AttributeError):
    PWM = None  # type: ignore


class AudioPlayer:
    """負責播放鬧鐘音效。"""

    def __init__(
        self,
        sample_rate: int = config.AUDIO_SAMPLE_RATE,
        chunk_size: int = config.AUDIO_CHUNK_SIZE,
        backend: str = config.AUDIO_PLAYBACK_BACKEND,
        i2s_id: int = config.I2S_ID,
        sck_pin: int = config.I2S_SCK_PIN,
        ws_pin: int = config.I2S_WS_PIN,
        sd_pin: int = config.I2S_SD_PIN,
        pwm_pin: int = config.SPEAKER_PWM_PIN,
    ):
        self.sample_rate = sample_rate
        self.chunk_size = chunk_size
        self.backend = backend
        self.i2s = None
        self._playing_task = None
        self._stop_event = asyncio.Event()
        self.volume = 1.0
        self.pwm_pin = pwm_pin
        self.pwm_ground_pin = config.SPEAKER_GROUND_PIN if hasattr(config, "SPEAKER_GROUND_PIN") else None
        self.pwm_ground = None

        if backend == "i2s" and I2S is not None:
            self.i2s = I2S(
                i2s_id,
                sck=Pin(sck_pin),
                ws=Pin(ws_pin),
                sd=Pin(sd_pin),
                mode=I2S.TX,
                bits=16,
                format=I2S.MONO,
                rate=self.sample_rate,
                ibuf=self.chunk_size * 2,
            )
        elif backend == "pwm":
            if PWM is None:
                self.backend = "beep"
        else:
            self.backend = "beep"
        if self.pwm_ground_pin is not None:
            try:
                self.pwm_ground = Pin(self.pwm_ground_pin, Pin.OUT)
                self.pwm_ground.value(0)
            except Exception as exc:
                print("[AudioPlayer] Ground pin init failed:", exc)
                self.pwm_ground = None

    # ------------------------------------------------------------------ #
    async def play(self, file_path: str, loop: bool = True) -> None:
        """
        開始播放 PCM 音檔。
        :param file_path: PCM 檔案路徑
        :param loop: 是否循環播放
        """
        await self.stop()
        self._stop_event.clear()
        self._playing_task = asyncio.create_task(
            self._play_loop(file_path=file_path, loop=loop)
        )

    async def stop(self) -> None:
        """停止播放並釋放資源。"""
        if self._playing_task:
            self._stop_event.set()
            await self._playing_task
            self._playing_task = None
        if self.backend == "pwm":
            # 透過 fallback 蜂鳴停止時會自動 deinit
            pass

    def set_volume(self, volume: float) -> None:
        """設定音量 (0.0~1.0)。"""
        self.volume = max(0.0, min(1.0, volume))

    def is_playing(self) -> bool:
        """回傳目前是否正在播放。"""
        return self._playing_task is not None

    # ------------------------------------------------------------------ #
    async def _play_loop(self, file_path: str, loop: bool) -> None:
        """實際播放音檔的迴圈。"""
        if not _file_exists(file_path):
            print("[AudioPlayer] 找不到音檔，改以蜂鳴器提醒。")
            await self._fallback_beep()
            return

        try:
            with open(file_path, "rb") as fp:
                while not self._stop_event.is_set():
                    chunk = fp.read(self.chunk_size)
                    if not chunk:
                        if loop:
                            fp.seek(0)
                            continue
                        break

                    if self.backend == "i2s" and self.i2s:
                        await self._write_i2s(chunk)
                    elif self.backend == "pwm":
                        await self._fallback_beep()
                        break
                    else:
                        await self._fallback_beep()
                        break

                    await asyncio.sleep_ms(0)  # 讓出控制權
        except OSError as exc:
            print("[AudioPlayer] 開啟音檔失敗：", exc)
            await self._fallback_beep()

    async def _write_i2s(self, chunk: bytes) -> None:
        """以 I2S 寫入音訊資料。"""
        if self.volume < 0.99:
            buffer = array("h", chunk)
            scale = self.volume
            for idx, sample in enumerate(buffer):
                buffer[idx] = int(sample * scale)
            data = buffer.tobytes()
        else:
            data = chunk

        mv = memoryview(data)
        total = len(mv)
        while total > 0 and not self._stop_event.is_set():
            written = self.i2s.write(mv)
            if written is None:
                await asyncio.sleep_ms(1)
                continue
            mv = mv[written:]
            total -= written

    async def _fallback_beep(self) -> None:
        """若無音檔或硬體支援時，使用蜂鳴器提示。"""
        if PWM is None:
            print("[AudioPlayer] 無法播放音效，請確認硬體配置。")
            return

        buzzer = PWM(Pin(self.pwm_pin))
        buzzer.freq(880)
        buzzer.duty(int(512 * self.volume) or 1)
        if self.pwm_ground:
            self.pwm_ground.value(0)
        while not self._stop_event.is_set():
            buzzer.freq(880)
            buzzer.duty(int(512 * self.volume) or 1)
            await asyncio.sleep_ms(350)
            buzzer.freq(660)
            buzzer.duty(int(512 * self.volume) or 1)
            await asyncio.sleep_ms(350)
        buzzer.deinit()


def _file_exists(path: str) -> bool:
    """檢查檔案是否存在。"""
    try:
        stat = uos.stat(path)
        return (stat[0] & 0x4000) == 0  # 非目錄即為檔案
    except OSError:
        return False
