class MPU6050:
    def __init__(self, i2c, addr=0x69, ax_off_mg=-13.0, ay_off_mg=93.0, az_off_mg=149.0):
        self.i2c = i2c
        self.addr = addr
        self.ax_off_mg = ax_off_mg
        self.ay_off_mg = ay_off_mg
        self.az_off_mg = az_off_mg
        self.i2c.writeto_mem(addr, 0x6B, b"\x00")
        self.i2c.writeto_mem(addr, 0x1C, b"\x00")  # ±2g
        self.i2c.writeto_mem(addr, 0x1B, b"\x00")  # ±250 dps

    def _i16(self, hi, lo):
        v = (hi << 8) | lo
        if v & 0x8000:
            v -= 0x10000
        return v

    def read(self):
        d = self.i2c.readfrom_mem(self.addr, 0x3B, 14)
        ax = self._i16(d[0], d[1]) / 16384 * 1000 - self.ax_off_mg
        ay = self._i16(d[2], d[3]) / 16384 * 1000 - self.ay_off_mg
        az = self._i16(d[4], d[5]) / 16384 * 1000 - self.az_off_mg
        temp = self._i16(d[6], d[7]) / 340 + 36.53
        gx = self._i16(d[8], d[9]) / 131
        gy = self._i16(d[10], d[11]) / 131
        gz = self._i16(d[12], d[13]) / 131
        return {
            "ax_mg": ax,
            "ay_mg": ay,
            "az_mg": az,
            "gx_dps": gx,
            "gy_dps": gy,
            "gz_dps": gz,
            "temp_c": temp,
        }

