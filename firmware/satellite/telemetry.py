import protocol


def _i(v, default=0):
    if v is None:
        return default
    return v


def encode_tlm(s, seq):
    flags = s.get("flags", 0)
    p = (
        protocol.u32(s["uptime_s"])
        + protocol.u8(s["mode"])
        + protocol.u8(flags)
        + protocol.u16(protocol.clamp_u16(_i(s["vbus_mv"])))
        + protocol.i16(protocol.clamp_i16(_i(s["current_ma"])))
        + protocol.i16(protocol.clamp_i16(_i(s["temp_batt_c"], 0) * 10))
        + protocol.i16(protocol.clamp_i16(_i(s["temp_lora_c"], 0) * 10))
        + protocol.i16(protocol.clamp_i16(_i(s["temp_imu_c"], 0) * 10))
        + protocol.u32(int(_i(s["press_pa"])))
        + protocol.i16(protocol.clamp_i16(_i(s["ax_mg"])))
        + protocol.i16(protocol.clamp_i16(_i(s["ay_mg"])))
        + protocol.i16(protocol.clamp_i16(_i(s["az_mg"])))
        + protocol.u16(protocol.clamp_u16(_i(s["ldr0_mv"])))
        + protocol.u16(protocol.clamp_u16(_i(s["ldr1_mv"])))
        + protocol.u16(protocol.clamp_u16(_i(s["ldr2_mv"])))
        + protocol.u16(protocol.clamp_u16(_i(s["ldr3_mv"])))
        + protocol.i32(_i(s["lat_e7"]))
        + protocol.i32(_i(s["lon_e7"]))
        + protocol.u8(_i(s["sats"]) & 0xFF)
        + protocol.u8(seq & 0xFF)
    )
    return protocol.pack(protocol.TYPE_TLM, p)


def encode_beacon(s, seq):
    p = (
        protocol.u8(s["mode"])
        + protocol.u8(s.get("flags", 0))
        + protocol.u16(protocol.clamp_u16(_i(s["vbus_mv"])))
        + protocol.i16(protocol.clamp_i16(_i(s["temp_batt_c"], 0) * 10))
        + protocol.u8(seq & 0xFF)
    )
    return protocol.pack(protocol.TYPE_BEACON, p)


def decode_tlm(p):
    if len(p) < 44:
        return None
    return {
        "uptime_s": protocol.read_u32(p, 0),
        "mode": p[4],
        "flags": p[5],
        "vbus_mv": protocol.read_u16(p, 6),
        "current_ma": protocol.read_i16(p, 8),
        "temp_batt_c": protocol.read_i16(p, 10) / 10,
        "temp_lora_c": protocol.read_i16(p, 12) / 10,
        "temp_imu_c": protocol.read_i16(p, 14) / 10,
        "press_pa": protocol.read_u32(p, 16),
        "ax_mg": protocol.read_i16(p, 20),
        "ay_mg": protocol.read_i16(p, 22),
        "az_mg": protocol.read_i16(p, 24),
        "ldr0_mv": protocol.read_u16(p, 26),
        "ldr1_mv": protocol.read_u16(p, 28),
        "ldr2_mv": protocol.read_u16(p, 30),
        "ldr3_mv": protocol.read_u16(p, 32),
        "lat": protocol.read_i32(p, 34) / 1e7,
        "lon": protocol.read_i32(p, 38) / 1e7,
        "sats": p[42],
        "seq": p[43],
    }
