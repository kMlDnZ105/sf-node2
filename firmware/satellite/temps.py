import time
from machine import Pin
import onewire
import ds18x20


class DualDS18B20:
    def __init__(self, pin_num):
        self.ds = ds18x20.DS18X20(onewire.OneWire(Pin(pin_num)))
        self.roms = self.ds.scan()
        if not self.roms:
            raise OSError("DS18B20 yok")
        for i, rom in enumerate(self.roms):
            print("DS18B20[%d] %s" % (i, "".join("%02X" % b for b in rom)))
        self._last = {"temp_batt_c": None, "temp_lora_c": None, "count": len(self.roms)}
        self._t0 = 0
        self._pending = False
        self.start()

    def start(self):
        self.ds.convert_temp()
        self._t0 = time.ticks_ms()
        self._pending = True

    def read(self):
        if self._pending and time.ticks_diff(time.ticks_ms(), self._t0) >= 750:
            vals = []
            for rom in self.roms:
                try:
                    vals.append(self.ds.read_temp(rom))
                except Exception:
                    vals.append(None)
            self._last = {
                "temp_batt_c": vals[0] if len(vals) > 0 else None,
                "temp_lora_c": vals[1] if len(vals) > 1 else None,
                "count": len(self.roms),
            }
            self.start()
        elif not self._pending:
            self.start()
        return self._last
