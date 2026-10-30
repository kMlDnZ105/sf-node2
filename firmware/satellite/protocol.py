"""LoRa / log çerçeve formatı.

Çerçeve: AA 55 | TYPE | LEN | PAYLOAD | CSUM
CSUM = TYPE xor LEN xor payload
"""

SYNC = b"\xAA\x55"

TYPE_BEACON = 0x01
TYPE_TLM = 0x02
TYPE_CMD = 0x10
TYPE_ACK = 0x11
TYPE_NACK = 0x12

CMD_PING = 0x01
CMD_GET_TLM = 0x02
CMD_SET_MODE = 0x03
CMD_RESET = 0x04

MODE_SAFE = 0
MODE_NOMINAL = 1

# TLM payload bayt düzeni (44 bayt)
#  0-3  uptime_s u32
#  4    mode u8
#  5    flags u8   bit0 INA,1 IMU,2 BMP,3 ADS,4 MAG,5 DS,6 GPS,7 SD
#  6-7  vbus_mv u16
#  8-9  current_ma i16
# 10-11 temp_batt_x10 i16
# 12-13 temp_lora_x10 i16
# 14-15 temp_imu_x10 i16
# 16-19 press_pa u32
# 20-21 ax_mg i16
# 22-23 ay_mg i16
# 24-25 az_mg i16
# 26-27 ldr0_mv u16  +X
# 28-29 ldr1_mv u16  -X
# 30-31 ldr2_mv u16  +Y
# 32-33 ldr3_mv u16  -Y
# 34-37 lat_e7 i32   derece * 1e7
# 38-41 lon_e7 i32
# 42    sats u8
# 43    seq u8


def checksum(type_id, payload):
    csum = type_id ^ len(payload)
    for b in payload:
        csum ^= b
    return csum & 0xFF


def pack(type_id, payload=b""):
    if len(payload) > 255:
        raise ValueError("payload too long")
    return SYNC + bytes([type_id, len(payload)]) + payload + bytes([checksum(type_id, payload)])


def unpack_one(buf):
    while True:
        idx = buf.find(SYNC)
        if idx < 0:
            return None, b""
        buf = buf[idx:]
        if len(buf) < 5:
            return None, buf
        type_id = buf[2]
        length = buf[3]
        need = 5 + length
        if len(buf) < need:
            return None, buf
        payload = buf[4 : 4 + length]
        csum = buf[4 + length]
        if csum == checksum(type_id, payload):
            return {"type": type_id, "payload": payload}, buf[need:]
        buf = buf[2:]


def u8(n):
    return bytes([n & 0xFF])


def i16(n):
    n = int(n) & 0xFFFF
    return bytes([(n >> 8) & 0xFF, n & 0xFF])


def u16(n):
    return i16(n)


def i32(n):
    n = int(n) & 0xFFFFFFFF
    return bytes([(n >> 24) & 0xFF, (n >> 16) & 0xFF, (n >> 8) & 0xFF, n & 0xFF])


def u32(n):
    return i32(n)


def read_i16(b, i):
    v = (b[i] << 8) | b[i + 1]
    if v & 0x8000:
        v -= 0x10000
    return v


def read_u16(b, i):
    return (b[i] << 8) | b[i + 1]


def read_i32(b, i):
    v = (b[i] << 24) | (b[i + 1] << 16) | (b[i + 2] << 8) | b[i + 3]
    if v & 0x80000000:
        v -= 0x100000000
    return v


def read_u32(b, i):
    return (b[i] << 24) | (b[i + 1] << 16) | (b[i + 2] << 8) | b[i + 3]


def clamp_i16(n):
    n = int(n)
    if n > 32767:
        return 32767
    if n < -32768:
        return -32768
    return n


def clamp_u16(n):
    n = int(n)
    if n < 0:
        return 0
    if n > 65535:
        return 65535
    return n
