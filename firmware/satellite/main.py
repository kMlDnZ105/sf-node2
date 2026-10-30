"""Uydu uçuş döngüsü — Kat 1 Pico.

Thonny: firmware/satellite içindeki tüm .py dosyalarını Pico'ya yükle, sonra çalıştır.
"""

from machine import Pin, reset
import time
import config
import protocol
import commands
import bus
import sensors
import telemetry

led = Pin("LED", Pin.OUT)
commands.set_mode(config.START_MODE)
hw = bus.init_all()
seq = 0
rx_buf = b""
last_beacon = time.ticks_ms()
last_tlm = time.ticks_ms()
last_log = time.ticks_ms()
last_snap = None


def radio_send(frame):
    if hw["lora"]:
        try:
            hw["lora"].send(frame)
        except Exception as e:
            print("TX", e)


print("SAT ready mode=%d" % commands.mode())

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
            while True:
                frame, rx_buf = protocol.unpack_one(rx_buf)
                if frame is None:
                    break
                if frame["type"] == protocol.TYPE_CMD:
                    reply, want_tlm = commands.handle(frame["payload"])
                    radio_send(reply)
                    if want_tlm:
                        snap = sensors.collect(hw, commands.mode())
                        last_snap = snap
                        seq = (seq + 1) & 0xFF
                        radio_send(telemetry.encode_tlm(snap, seq))
                    if commands.reset_requested():
                        time.sleep_ms(50)
                        reset()

    due_beacon = time.ticks_diff(now, last_beacon) >= config.BEACON_PERIOD_MS
    due_tlm = commands.mode() == protocol.MODE_NOMINAL and time.ticks_diff(now, last_tlm) >= config.TLM_PERIOD_MS
    due_log = time.ticks_diff(now, last_log) >= config.LOG_PERIOD_MS

    if due_beacon or due_tlm or due_log:
        snap = sensors.collect(hw, commands.mode())
        last_snap = snap
        if due_log:
            last_log = now
            if hw["sd"]:
                try:
                    hw["sd"].write(snap)
                except Exception as e:
                    print("SD", e)
        if due_beacon:
            last_beacon = now
            seq = (seq + 1) & 0xFF
            radio_send(telemetry.encode_beacon(snap, seq))
            led.toggle()
            print("BEACON v=%.2fV flags=0x%02X" % (snap["vbus_mv"] / 1000, snap["flags"]))
        if due_tlm:
            last_tlm = now
            seq = (seq + 1) & 0xFF
            radio_send(telemetry.encode_tlm(snap, seq))
            print("TLM seq=%d sats=%d" % (seq, snap["sats"]))

    time.sleep_ms(5)
