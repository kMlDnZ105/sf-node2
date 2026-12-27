"""Uydu uçuş döngüsü — Kat 1 Pico (Senkron Uplink RX + Otomatik SD Toparlanma)."""

from machine import Pin, reset
import time
import config
import protocol
import commands
import bus
import sensors
import telemetry
import logger

RX_WINDOW_MS = 2100   # Her yayin sonrasi kesin dinleme penceresi
SD_RETRY_MS = 30000   # Kart yoksa/hata verdiyse 30 sn'de bir yeniden dene

led = Pin("LED", Pin.OUT)
commands.set_mode(config.START_MODE)
hw = bus.init_all()
seq = 0
rx_buf = b""
now0 = time.ticks_ms()
last_beacon = now0
last_tlm = now0
last_log = now0
last_tx = time.ticks_add(now0, -RX_WINDOW_MS)
last_sd_retry = time.ticks_add(now0, -SD_RETRY_MS)
last_snap = None


def radio_send(frame):
    global last_tx
    if hw["lora"]:
        try:
            hw["lora"].send(frame)
        except Exception as e:
            print("TX", e)
        last_tx = time.ticks_ms()


print("SAT ready mode=%d rx_win=%dms" % (commands.mode(), RX_WINDOW_MS))

while True:
    now = time.ticks_ms()

    if hw["gps"]:
        try:
            hw["gps"].poll()
        except Exception:
            pass

    if hw["lora"]:
        try:
            pkt = hw["lora"].poll()
        except Exception:
            pkt = None
        if pkt:
            rx_buf += pkt
            if len(rx_buf) > 128:
                rx_buf = rx_buf[-64:]
            while True:
                frame, rx_buf = protocol.unpack_one(rx_buf)
                if frame is None:
                    break
                if frame["type"] == protocol.TYPE_CMD:
                    print("CMD rx:", frame["payload"].hex())
                    reply, want_tlm = commands.handle(frame["payload"])
                    radio_send(reply)
                    if want_tlm:
                        snap = sensors.collect(hw, commands.mode())
                        last_snap = snap
                        seq = (seq + 1) & 0xFF
                        radio_send(telemetry.encode_tlm(snap, seq))
                    if commands.reset_requested():
                        time.sleep_ms(200)
                        reset()

    can_tx = time.ticks_diff(now, last_tx) >= RX_WINDOW_MS
    due_beacon = can_tx and time.ticks_diff(now, last_beacon) >= config.BEACON_PERIOD_MS
    due_tlm = (
        can_tx
        and commands.mode() == protocol.MODE_NOMINAL
        and time.ticks_diff(now, last_tlm) >= config.TLM_PERIOD_MS
    )
    due_log = time.ticks_diff(now, last_log) >= config.LOG_PERIOD_MS

    if due_beacon or due_tlm or due_log:
        snap = sensors.collect(hw, commands.mode())
        last_snap = snap
        if due_log:
            last_log = time.ticks_ms()
            if hw["sd"] and hw["sd"].ok:
                try:
                    hw["sd"].write(snap)
                except Exception as e:
                    print("SD", e)
                    hw["sd"].ok = False
                    hw["sd"] = None
                    last_sd_retry = time.ticks_ms()
            elif time.ticks_diff(now, last_sd_retry) >= SD_RETRY_MS:
                last_sd_retry = time.ticks_ms()
                try:
                    hw["sd"] = logger.SdLogger()
                    hw["sd"].write(snap)
                    print("OK SD recovered")
                except Exception as e:
                    print("SD retry", e)
                    hw["sd"] = None
        if due_beacon:
            seq = (seq + 1) & 0xFF
            radio_send(telemetry.encode_beacon(snap, seq))
            last_beacon = time.ticks_ms()
            led.toggle()
            print("BEACON v=%.2fV flags=0x%02X" % (snap["vbus_mv"] / 1000, snap["flags"]))
        elif due_tlm:
            seq = (seq + 1) & 0xFF
            radio_send(telemetry.encode_tlm(snap, seq))
            last_tlm = time.ticks_ms()
            print("TLM seq=%d sats=%d" % (seq, snap["sats"]))

    time.sleep_ms(5)
