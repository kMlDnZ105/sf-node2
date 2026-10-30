class QMC5883:
    def __init__(self, i2c, addr=None):
        self.i2c = i2c
        if addr is None:
            addr = self._probe()
        self.addr = addr
        if addr in (0x0D, 0x2C):
            self.i2c.writeto_mem(addr, 0x0B, b"\x01")
            self.i2c.writeto_mem(addr, 0x09, b"\x1D")
            self.kind = "qmc"
        else:
            self.i2c.writeto_mem(addr, 0x00, b"\x70")
            self.i2c.writeto_mem(addr, 0x01, b"\xA0")
            self.i2c.writeto_mem(addr, 0x02, b"\x00")
            self.kind = "hmc"

    def _probe(self):
        for a in (0x0D, 0x2C, 0x1E):
            try:
                self.i2c.writeto(a, b"")
                return a
            except OSError:
                pass
        raise OSError("magnetometer yok")

    def _i16_le(self, lo, hi):
        v = (hi << 8) | lo
        if v & 0x8000:
            v -= 0x10000
        return v

    def _i16_be(self, hi, lo):
        v = (hi << 8) | lo
        if v & 0x8000:
            v -= 0x10000
        return v

    def read(self):
        if self.kind == "qmc":
            d = self.i2c.readfrom_mem(self.addr, 0x00, 6)
            return {
                "mx": self._i16_le(d[0], d[1]),
                "my": self._i16_le(d[2], d[3]),
                "mz": self._i16_le(d[4], d[5]),
            }
        d = self.i2c.readfrom_mem(self.addr, 0x03, 6)
        return {
            "mx": self._i16_be(d[0], d[1]),
            "mz": self._i16_be(d[2], d[3]),
            "my": self._i16_be(d[4], d[5]),
        }
