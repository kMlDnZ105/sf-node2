"""Thonny'de bir kez çalıştır: I2C0 taraması."""

from machine import Pin, I2C
import config

i2c = I2C(config.I2C_ID, sda=Pin(config.I2C_SDA), scl=Pin(config.I2C_SCL), freq=config.I2C_FREQ)
found = i2c.scan()
print("bulunan:", [hex(a) for a in found])
expect = {
    config.ADDR_INA219: "INA219",
    config.ADDR_QMC5883: "GY-271",
    config.ADDR_BMP580: "BMP580",
    config.ADDR_ADS1115: "ADS1115",
    config.ADDR_MPU6050: "MPU6050",
}
ok = True
for a, name in expect.items():
    hit = a in found
    print(("OK  " if hit else "YOK "), hex(a), name)
    if not hit:
        ok = False
print("SONUC:", "tum I2C cihazlari var" if ok else "eksik cihaz var")
