# gs_main.py -> Yer Istasyonu Pico uzerine main.py olarak kaydedin
import machine
import time
import sys

try:
    import select
except ImportError:
    import uselect as select


class SX1278:
    def __init__(self, spi, cs, rst, dio0, freq_hz=433000000, tx_dbm=20, sf=12, bw_code=7, cr=5):
        self.rssi = 0
        self.snr = 0.0
        self.crc_err_count = 0
        self.spi = spi
        self.cs = machine.Pin(cs, machine.Pin.OUT, value=1)
        self.rst = machine.Pin(rst, machine.Pin.OUT, value=1)
        self.dio0 = machine.Pin(dio0, machine.Pin.IN)
        self._reset()

        ver = self._r(0x42)
        if ver != 0x12:
            raise OSError("SX1278 bulunamadi! Versiyon: 0x%02X" % ver)

        self._sleep()
        self._w(0x01, 0x80)  # LoRa Mode
        self.set_freq(freq_hz)

        self._w(0x0E, 0x00)
        self._w(0x0F, 0x00)

        # Uydu sx1278.py ile birebir ayni RF kayitlari (BW=125kHz, CR=4/5 -> 0x72)
        cr_bits = max(1, min(4, cr - 4)) << 1
        self._w(0x1D, (bw_code << 4) | cr_bits)
        self._w(0x1E, (sf << 4) | 0x04)
        ldr_opt = 0x08 if sf >= 11 else 0x00
        self._w(0x26, 0x04 | ldr_opt)

        self._w(0x20, 0x00)
        self._w(0x21, 0x08)

        if tx_dbm > 17:
            self._w(0x09, 0x8F)
            self._w(0x4D, 0x87)
        else:
            self._w(0x09, 0x80 | max(0, min(15, tx_dbm - 2)))
            self._w(0x4D, 0x84)

        self._standby()
        self.listen()

    def _reset(self):
        self.rst.value(0)
        time.sleep_ms(10)
        self.rst.value(1)
        time.sleep_ms(10)

    def _xfer(self, buf):
        self.cs.value(0)
        self.spi.write_readinto(buf, buf)
        self.cs.value(1)

    def _w(self, reg, val):
        self._xfer(bytearray([reg | 0x80, val]))

    def _r(self, reg):
        b = bytearray([reg & 0x7F, 0])
        self._xfer(b)
        return b[1]

    def _burst_w(self, reg, data):
        buf = bytearray(1 + len(data))
        buf[0] = reg | 0x80
        buf[1:] = data
        self.cs.value(0)
        self.spi.write(buf)
        self.cs.value(1)

    def _burst_r(self, reg, n):
        buf = bytearray(1 + n)
        buf[0] = reg & 0x7F
        self.cs.value(0)
        self.spi.write_readinto(buf, buf)
        self.cs.value(1)
        return bytes(buf[1:])

    def _sleep(self):
        self._w(0x01, 0x80)

    def _standby(self):
        self._w(0x01, 0x81)

    def set_freq(self, hz):
        frf = int(hz / 61.03515625)
        self._w(0x06, (frf >> 16) & 0xFF)
        self._w(0x07, (frf >> 8) & 0xFF)
        self._w(0x08, frf & 0xFF)

    def listen(self):
        self._w(0x12, 0xFF)
        self._w(0x01, 0x85)  # Continuous Receive

    def send(self, data):
        self._standby()
        self._w(0x0D, 0x00)
        self._burst_w(0x00, data)
        self._w(0x22, len(data))
        self._w(0x12, 0xFF)
        self._w(0x01, 0x83)  # TX Mode
        t0 = time.ticks_ms()
        ok = False
        while time.ticks_diff(time.ticks_ms(), t0) < 5000:
            if self._r(0x12) & 0x08:  # TxDone
                ok = True
                break
            time.sleep_ms(2)
        self._w(0x12, 0xFF)
        self.listen()
        return ok

    def poll(self):
        irq = self._r(0x12)
        if irq & 0x40:  # RxDone
            self._w(0x12, 0xFF)
            self.rssi = -164 + self._r(0x1A)
            sr = self._r(0x19)
            self.snr = (sr - 256 if sr > 127 else sr) / 4.0
            if irq & 0x20:  # PayloadCrcError -> bozuk paketi ele
                self.crc_err_count += 1
                self.listen()
                return "CRCERR"
            n = self._r(0x13)
            self._w(0x0D, self._r(0x10))
            data = self._burst_r(0x00, n)
            self.listen()
            return data
        return None


led = machine.Pin("LED", machine.Pin.OUT)
spi_lora = machine.SPI(
    1,
    baudrate=1_000_000,
    polarity=0,
    phase=0,
    sck=machine.Pin(10),
    mosi=machine.Pin(11),
    miso=machine.Pin(12),
)

lora = SX1278(
    spi_lora,
    cs=13,
    rst=14,
    dio0=15,
    freq_hz=433000000,
    tx_dbm=20,
    sf=12,
    bw_code=7,
    cr=5,
)

poller = select.poll()
poller.register(sys.stdin, select.POLLIN)
rx_line = ""

print("GS READY SF12 433MHz")

while True:
    # 1. LoRa'dan gelen paketleri PC'ye aktar
    pkt = lora.poll()
    if pkt == "CRCERR":
        print("CRCERR %d %.2f" % (lora.rssi, lora.snr))
    elif pkt:
        led.value(1)
        print("RX %s %d %.2f" % (pkt.hex(), lora.rssi, lora.snr))
        led.value(0)

    # 2. PC'den gelen 'TX <hex>' komutlarini bloklamadan oku ve gonder
    while poller.poll(0):
        ch = sys.stdin.read(1)
        if not ch:
            break
        if ch in ("\n", "\r"):
            line = rx_line.strip()
            rx_line = ""
            if line.upper().startswith("TX "):
                hex_str = line[3:].strip()
                try:
                    raw = bytes.fromhex(hex_str)
                    led.value(1)
                    ok = lora.send(raw)
                    led.value(0)
                    print("TXOK %d %s" % (len(raw), hex_str) if ok else "TXERR TIMEOUT")
                except Exception as e:
                    print("TXERR %s" % e)
            elif line.upper() == "STATUS":
                print("GS OK CRCERR=%d" % lora.crc_err_count)
        else:
            rx_line += ch
            if len(rx_line) > 512:
                rx_line = ""

    time.sleep_ms(5)
