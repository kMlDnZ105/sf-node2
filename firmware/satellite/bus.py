"""Tüm cihazları ayağa kaldır; biri yoksa diğerleri çalışmaya devam eder."""

from machine import Pin, I2C, SPI, UART
import time
import config
import ina219
import mpu6050
import bmp580
import ads1115
import qmc5883
import temps
import gps_nmea
import sx1278
import logger


def _try(name, fn):
    try:
        obj = fn()
        print("OK", name)
        return obj
    except Exception as e:
        print("FAIL", name, e)
        return None


def init_all():
    i2c = I2C(
        config.I2C_ID,
        sda=Pin(config.I2C_SDA),
        scl=Pin(config.I2C_SCL),
        freq=config.I2C_FREQ,
    )
    found = i2c.scan()
    print("I2C:", [hex(a) for a in found])

    uart = UART(
        config.UART_ID,
        baudrate=config.UART_BAUD,
        tx=Pin(config.UART_TX),
        rx=Pin(config.UART_RX),
        bits=8,
        parity=None,
        stop=1,
    )
    spi_lora = SPI(
        config.SPI_LORA_ID,
        baudrate=1_000_000,
        polarity=0,
        phase=0,
        sck=Pin(config.LORA_SCK),
        mosi=Pin(config.LORA_MOSI),
        miso=Pin(config.LORA_MISO),
    )

    hw = {
        "i2c": i2c,
        "ina": _try("INA219", lambda: ina219.INA219(i2c, config.ADDR_INA219, config.INA219_SHUNT_OHM, config.INA219_MAX_A)),
        "mpu": _try("MPU6050", lambda: mpu6050.MPU6050(i2c, config.ADDR_MPU6050)),
        "bmp": _try("BMP580", lambda: bmp580.BMP580(i2c, config.ADDR_BMP580)),
        "ads": _try("ADS1115", lambda: ads1115.ADS1115(i2c, config.ADDR_ADS1115)),
        "mag": _try("MAG", lambda: qmc5883.QMC5883(i2c, config.ADDR_QMC5883)),
        "ds": _try("DS18B20", lambda: temps.DualDS18B20(config.ONEWIRE_PIN)),
        "gps": _try("GPS", lambda: gps_nmea.GpsNmea(uart)),
        "lora": _try(
            "LORA",
            lambda: sx1278.SX1278(
                spi_lora,
                config.LORA_CS,
                config.LORA_RST,
                config.LORA_DIO0,
                config.LORA_FREQ_HZ,
                config.LORA_TX_DBM,
                sf=config.LORA_SF,
            ),
        ),
        "sd": _try("SD", lambda: logger.SdLogger()),
        "boot_ms": time.ticks_ms(),
    }
    if hw["lora"]:
        try:
            hw["lora"].listen()
        except Exception:
            pass
    return hw