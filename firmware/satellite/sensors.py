import time


def collect(hw, mode):
    flags = 0
    s = {
        "uptime_s": time.ticks_diff(time.ticks_ms(), hw["boot_ms"]) // 1000,
        "mode": mode,
        "vbus_mv": 0,
        "current_ma": 0,
        "temp_batt_c": None,
        "temp_lora_c": None,
        "temp_imu_c": None,
        "press_pa": None,
        "ax_mg": 0,
        "ay_mg": 0,
        "az_mg": 0,
        "ldr0_mv": 0,
        "ldr1_mv": 0,
        "ldr2_mv": 0,
        "ldr3_mv": 0,
        "lat_e7": 0,
        "lon_e7": 0,
        "sats": 0,
    }

    if hw["ina"]:
        try:
            d = hw["ina"].read()
            s["vbus_mv"] = d["vbus_mv"]
            s["current_ma"] = d["current_ma"]
            flags |= 1 << 0
        except Exception as e:
            print("INA", e)

    if hw["mpu"]:
        try:
            d = hw["mpu"].read()
            s["ax_mg"] = d["ax_mg"]
            s["ay_mg"] = d["ay_mg"]
            s["az_mg"] = d["az_mg"]
            s["temp_imu_c"] = d["temp_c"]
            flags |= 1 << 1
        except Exception as e:
            print("MPU", e)

    if hw["bmp"]:
        try:
            d = hw["bmp"].read()
            s["press_pa"] = d["press_pa"]
            flags |= 1 << 2
        except Exception as e:
            print("BMP", e)

    if hw["ads"]:
        try:
            d = hw["ads"].read()
            s.update(d)
            flags |= 1 << 3
        except Exception as e:
            print("ADS", e)

    if hw["mag"]:
        try:
            hw["mag"].read()
            flags |= 1 << 4
        except Exception as e:
            print("MAG", e)

    if hw["ds"]:
        try:
            d = hw["ds"].read()
            s["temp_batt_c"] = d["temp_batt_c"]
            s["temp_lora_c"] = d["temp_lora_c"]
            flags |= 1 << 5
        except Exception as e:
            print("DS", e)

    if hw["gps"]:
        try:
            hw["gps"].poll()
            d = hw["gps"].read()
            s["lat_e7"] = d["lat_e7"]
            s["lon_e7"] = d["lon_e7"]
            s["sats"] = d["sats"]
            if d["fix"]:
                flags |= 1 << 6
        except Exception as e:
            print("GPS", e)

    if hw["sd"] and hw["sd"].ok:
        flags |= 1 << 7

    s["flags"] = flags
    return s
