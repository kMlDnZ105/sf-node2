import os
import time
from machine import Pin, SPI
import config
import sdcard


class SdLogger:
    def __init__(self):
        self.ok = False
        try:
            os.umount(config.SD_MOUNT)
        except OSError:
            pass

        cs = Pin(config.SD_CS, Pin.OUT, value=1)
        spi = SPI(
            config.SPI_SD_ID,
            baudrate=100_000,
            polarity=0,
            phase=0,
            sck=Pin(config.SD_SCK),
            mosi=Pin(config.SD_MOSI),
            miso=Pin(config.SD_MISO),
        )

        # Guc oturma ve soft-reboot sonrasi SD toparlanma suresi
        time.sleep_ms(250)

        last_err = None
        for _ in range(5):
            try:
                cs.value(1)
                spi.init(baudrate=100_000)
                spi.write(b"\xff" * 16)  # 128 bos saat darbesi (SD SPI uyandirma)
                self.sd = sdcard.SDCard(spi, cs)
                spi.init(baudrate=1_000_000)
                os.mount(self.sd, config.SD_MOUNT)
                last_err = None
                break
            except Exception as e:
                last_err = e
                cs.value(1)
                time.sleep_ms(200)

        if last_err is not None:
            raise last_err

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
