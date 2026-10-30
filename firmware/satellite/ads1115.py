class ADS1115:
    def __init__(self, i2c, addr=0x48):
        self.i2c = i2c
        self.addr = addr

    def _read_ch(self, mux):
        import time

        # OS=1, mux, PGA=±4.096V (001), mode=single, 128SPS
        cfg = 0x8000 | (mux << 12) | (0x0001 << 9) | 0x0100 | 0x0080 | 0x0003
        self.i2c.writeto_mem(self.addr, 0x01, bytes([(cfg >> 8) & 0xFF, cfg & 0xFF]))
        time.sleep_ms(10)
        b = self.i2c.readfrom_mem(self.addr, 0x00, 2)
        raw = (b[0] << 8) | b[1]
        if raw & 0x8000:
            raw -= 0x10000
        mv = raw * 4096 / 32768
        if mv < 0:
            mv = 0
        return mv

    def read(self):
        # mux: 100 A0, 101 A1, 110 A2, 111 A3  vs GND
        return {
            "ldr0_mv": self._read_ch(0b100),  # +X
            "ldr1_mv": self._read_ch(0b101),  # -X
            "ldr2_mv": self._read_ch(0b110),  # +Y
            "ldr3_mv": self._read_ch(0b111),  # -Y
        }
