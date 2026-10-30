import os
from machine import Pin, SPI
import config
import sdcard


class SdLogger:
    def __init__(self):
        self.ok = False
        spi = SPI(
            config.SPI_SD_ID,
            baudrate=1_000_000,
            polarity=0,
            phase=0,
            sck=Pin(config.SD_SCK),
            mosi=Pin(config.SD_MOSI),
            miso=Pin(config.SD_MISO),
        )
        cs = Pin(config.SD_CS, Pin.OUT)
        self.sd = sdcard.SDCard(spi, cs)
        os.mount(self.sd, config.SD_MOUNT)
        self.path = config.SD_MOUNT + "/tlm.csv"
        try:
            os.stat(self.path)
        except OSError:
            with open(self.path, "w") as f:
                f.write(
                    "uptime,mode,vbus_mv,current_ma,tbatt,tlora,timu,press_pa,ax,ay,az,ldr0,ldr1,ldr2,ldr3,lat,lon,sats\n"
                )
        self.ok = True

    def write(self, s):
        if not self.ok:
            return
        with open(self.path, "a") as f:
            f.write(
                "%d,%d,%d,%.1f,%.2f,%.2f,%.2f,%.1f,%.0f,%.0f,%.0f,%.0f,%.0f,%.0f,%.0f,%.7f,%.7f,%d\n"
                % (
                    s["uptime_s"],
                    s["mode"],
                    s["vbus_mv"],
                    s["current_ma"],
                    _n(s["temp_batt_c"]),
                    _n(s["temp_lora_c"]),
                    _n(s["temp_imu_c"]),
                    _n(s["press_pa"]),
                    _n(s["ax_mg"]),
                    _n(s["ay_mg"]),
                    _n(s["az_mg"]),
                    _n(s["ldr0_mv"]),
                    _n(s["ldr1_mv"]),
                    _n(s["ldr2_mv"]),
                    _n(s["ldr3_mv"]),
                    _n(s["lat_e7"]) / 1e7,
                    _n(s["lon_e7"]) / 1e7,
                    s["sats"],
                )
            )


def _n(v):
    return 0 if v is None else v
