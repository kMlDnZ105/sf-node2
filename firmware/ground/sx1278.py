from machine import Pin
import time

class SX1278:
    def __init__(self, spi, cs, rst, dio0, freq_hz=433000000, tx_dbm=20, sf=12, bw_code=7, cr=8):
        self.rssi = 0
        self.snr = 0.0
        self.spi = spi
        self.cs = Pin(cs, Pin.OUT, value=1)
        self.rst = Pin(rst, Pin.OUT, value=1)
        self.dio0 = Pin(dio0, Pin.IN)
        self._reset()
        
        ver = self._r(0x42)
        if ver != 0x12:
            raise OSError("SX1278 version=0x%02X" % ver)
            
        self._sleep()
        self._w(0x01, 0x80)  # LoRa Mode
        self.set_freq(freq_hz)
        
        # Reg 0x0E / 0x0F (FIFO pointers)
        self._w(0x0E, 0x00)
        self._w(0x0F, 0x00)
        
        # --- MODULATION & CR / BW / SF AYARLARI ---
        # bw_code (7 = 125 kHz), cr (4/5 için 1, 4/8 için 4 -> cr kodlaması: (cr-4)<<1)
        cr_bits = max(1, min(4, cr - 4)) << 1
        self._w(0x1D, (bw_code << 4) | cr_bits | 0x02)  # BW, CR ve CRC Açık (0x02)
        
        # Spreading Factor ve Low Data Rate Optimization (SF >= 11 için otomatik açılır)
        self._w(0x1E, (sf << 4) | 0x04)  # Explicit Header Mode (0x04)
        
        # Reg 0x26: LowDataRateOptimize (SF 11 ve 12 için zorunludur, aksi takdirde paket alamaz!)
        ldr_opt = 0x08 if sf >= 11 else 0x00
        self._w(0x26, 0x04 | ldr_opt) 
        
        self._w(0x20, 0x00)
        self._w(0x21, 0x08)
        
        # --- GÜÇ AYARI (PA_BOOST +20 dBm) ---
        if tx_dbm > 17:
            self._w(0x09, 0x8F)  # PA_BOOST açık, max güç
            self._w(0x4D, 0x87)  # +20 dBm yüksek güç regülatörü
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

    def send(self, data):
        self._standby()
        self._w(0x0D, 0x00)
        self._burst_w(0x00, data)
        self._w(0x22, len(data))
        self._w(0x12, 0xFF)
        self._w(0x01, 0x83)  # TX Mode
        t0 = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), t0) < 4000:
            if self._r(0x12) & 0x08:
                break
            time.sleep_ms(2)
        self._w(0x12, 0xFF)
        self.listen()

    def listen(self):
        self._w(0x12, 0xFF)
        self._w(0x01, 0x85)  # Continuous Receive Mode

    def poll(self):
        if self._r(0x12) & 0x40:  # PayloadReceived interrupt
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

    def recv(self, timeout_ms=0):
        self.listen()
        t0 = time.ticks_ms()
        while True:
            pkt = self.poll()
            if pkt:
                return pkt
            if timeout_ms and time.ticks_diff(time.ticks_ms(), t0) > timeout_ms:
                return None
            time.sleep_ms(2)