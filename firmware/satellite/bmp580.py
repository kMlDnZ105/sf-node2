class BMP580:
    def __init__(self, i2c, addr=0x47):
        self.i2c = i2c
        self.addr = addr
        self.i2c.writeto_mem(addr, 0x7E, b"\xB6")
        import time

        time.sleep_ms(5)
        chip = self.i2c.readfrom_mem(addr, 0x01, 1)[0]
        if chip not in (0x50, 0x51):
            raise OSError("BMP580 chip_id=0x%02X" % chip)
        # press_en + osr_p=1x + osr_t=1x
        self.i2c.writeto_mem(addr, 0x36, b"\x41")
        # forced mode sonraki okumada

    def read(self):
        import time

        odr = self.i2c.readfrom_mem(self.addr, 0x37, 1)[0]
        self.i2c.writeto_mem(self.addr, 0x37, bytes([(odr & 0xFC) | 0x02]))
        time.sleep_ms(20)
        d = self.i2c.readfrom_mem(self.addr, 0x1D, 6)
        t_raw = d[0] | (d[1] << 8) | (d[2] << 16)
        if t_raw & 0x800000:
            t_raw -= 0x1000000
        p_raw = d[3] | (d[4] << 8) | (d[5] << 16)
        temp_c = t_raw / 65536
        press_pa = p_raw / 64
        return {"temp_c": temp_c, "press_pa": press_pa}
