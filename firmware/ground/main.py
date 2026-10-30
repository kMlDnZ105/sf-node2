# Yer İstasyonu Tam Alıcı Kodu (Hatasız Düzeltilmiş Sürüm)
import machine
import time

# --- SX1278 Alıcı Sürücüsü ---
class SX1278:
    def __init__(self, spi, cs, rst, dio0, freq_hz=433000000, tx_dbm=20, sf=12, bw_code=7, cr=8):
        self.rssi = 0
        self.snr = 0.0
        self.spi = spi
        self.cs = machine.Pin(cs, machine.Pin.OUT, value=1)
        self.rst = machine.Pin(rst, machine.Pin.OUT, value=1)
        self.dio0 = machine.Pin(dio0, machine.Pin.IN)
        self._reset()
        
        ver = self._r(0x42)
        if ver != 0x12:
            raise OSError("SX1278 bulunamadı! Versiyon: 0x%02X" % ver)
            
        self._sleep()
        self._w(0x01, 0x80)  # LoRa Mode
        self.set_freq(freq_hz)
        
        self._w(0x0E, 0x00)
        self._w(0x0F, 0x00)
        
        cr_bits = max(1, min(4, cr - 4)) << 1
        self._w(0x1D, (bw_code << 4) | cr_bits | 0x02)  # BW, CR ve CRC Açık
        self._w(0x1E, (sf << 4) | 0x04)  # Explicit Header
        
        ldr_opt = 0x08 if sf >= 11 else 0x00
        self._w(0x26, 0x04 | ldr_opt)  # SF11/SF12 için LowDataRateOptimize
        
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
        b = bytearray([reg | 0x80, val])
        self._xfer(b)

    def _r(self, reg):
        b = bytearray([reg & 0x7F, 0])
        self._xfer(b)
        return b[1]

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

    def poll(self):
        if self._r(0x12) & 0x40:  # Paket geldi mi?
            self._w(0x12, 0xFF)
            n = self._r(0x13)
            self.rssi = -164 + self._r(0x1A)
            sr = self._r(0x19)
            self.snr = (sr - 256 if sr > 127 else sr) / 4
            self._w(0x0D, self._r(0x10))
            data = self._burst_r(0x00, n)
            self.listen()
            return data
        return None

# --- YER İSTASYONU BAŞLATMA ---
print("================================================================")
print("  YER İSTASYONU ALICI (SF12 - 433 MHz) BAŞLATILIYOR...")
print("================================================================")

spi_lora = machine.SPI(
    1,
    baudrate=10000000,
    polarity=0,
    phase=0,
    sck=machine.Pin(10),
    mosi=machine.Pin(11),
    miso=machine.Pin(12)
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
    cr=8
)

print("[+] Yer istasyonu dinlemede. Uydudan paket bekleniyor...")

while True:
    pkt = lora.poll()
    if pkt:
        try:
            # MicroPython decode argüman almaz, doğrudan utf-8 dönüştürüyoruz
            msg = pkt.decode('utf-8')
            print(f"[GELEN PAKET] RSSI: {lora.rssi} dBm | SNR: {lora.snr} dB | İçerik: {msg}")
        except Exception:
            # Eğer decode edilemeyen baytlar varsa ham bayt olarak yazdır
            print(f"[GELEN PAKET (HAM)] RSSI: {lora.rssi} dBm | SNR: {lora.snr} dB | İçerik: {pkt}")
    time.sleep(0.01)