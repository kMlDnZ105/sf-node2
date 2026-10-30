class INA219:
    REG_CFG = 0x00
    REG_SHUNT = 0x01
    REG_BUS = 0x02
    REG_CAL = 0x05

    def __init__(self, i2c, addr=0x40, shunt_ohm=0.1, max_a=2.0):
        self.i2c = i2c
        self.addr = addr
        self.current_lsb = max_a / 32768
        cal = int(0.04096 / (self.current_lsb * shunt_ohm))
        self._w16(self.REG_CFG, 0x399F)
        self._w16(self.REG_CAL, cal)

    def _w16(self, reg, val):
        self.i2c.writeto_mem(self.addr, reg, bytes([(val >> 8) & 0xFF, val & 0xFF]))

    def _r16(self, reg):
        b = self.i2c.readfrom_mem(self.addr, reg, 2)
        return (b[0] << 8) | b[1]

    def read(self):
        bus_raw = self._r16(self.REG_BUS)
        shunt_raw = self._r16(self.REG_SHUNT)
        if shunt_raw & 0x8000:
            shunt_raw -= 0x10000
        vbus_mv = ((bus_raw >> 3) * 4)
        vshunt_uv = shunt_raw * 10
        current_ma = (vshunt_uv / 1000000) / 0.1 * 1000
        return {"vbus_mv": vbus_mv, "current_ma": current_ma}
