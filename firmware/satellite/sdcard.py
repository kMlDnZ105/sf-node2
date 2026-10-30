"""MicroPython SD kart surucusu (SPI) - flatsat'ta calisan ReliableSD tabanli."""

import time


class ReliableSD:
    def __init__(self, spi, cs, baudrate=None):
        self.spi = spi
        self.cs = cs
        self.cs.value(1)
        self.sectors = 31116288
        self.cdv = 1
        self.init_card()
        self._read_csd()

    def _cmd(self, cmd, arg, crc):
        self.cs.value(0)
        self.spi.write(b"\xFF")
        pkt = bytearray([
            0x40 | cmd,
            (arg >> 24) & 0xFF,
            (arg >> 16) & 0xFF,
            (arg >> 8) & 0xFF,
            arg & 0xFF,
            crc,
        ])
        self.spi.write(pkt)
        for _ in range(100):
            res = self.spi.read(1, 0xFF)[0]
            if not (res & 0x80):
                return res
        return 0xFF

    def _release(self):
        self.cs.value(1)
        self.spi.write(b"\xFF")

    def init_card(self):
        self.cs.value(1)
        self.spi.write(b"\xFF" * 16)
        time.sleep_ms(50)
        if self._cmd(0, 0, 0x95) != 0x01:
            raise OSError("SD Reset Hatasi")
        self._release()
        self._cmd(8, 0x1AA, 0x87)
        self.spi.read(4, 0xFF)
        self._release()

        ready = False
        for _ in range(250):
            self._cmd(55, 0, 0xFF)
            self._release()
            if self._cmd(41, 0x40000000, 0xFF) == 0x00:
                ready = True
                self._release()
                break
            self._release()
            time.sleep_ms(10)
        if not ready:
            raise OSError("Uyanma zaman asimi")

        self._cmd(58, 0, 0xFF)
        ocr = self.spi.read(4, 0xFF)
        self._release()
        self.cdv = 1 if (ocr[0] & 0x40) else 512

    def _read_csd(self):
        # Kart boyutunu CSD'den oku; olmazsa 16 GB varsayilanda kal.
        try:
            if self._cmd(9, 0, 0xFF) != 0x00:
                self._release()
                return
            token = 0xFF
            for _ in range(4000):
                x = self.spi.read(1, 0xFF)[0]
                if x != 0xFF:
                    token = x
                    break
            if token != 0xFE:
                self._release()
                return
            csd = self.spi.read(16, 0xFF)
            self.spi.read(2, 0xFF)
            self._release()
            if csd[0] & 0xC0 == 0x40:
                self.sectors = ((csd[8] << 8 | csd[9]) + 1) * 1024
            else:
                c_size = (csd[6] & 3) << 10 | csd[7] << 2 | csd[8] >> 6
                cmult = (csd[9] & 3) << 1 | csd[10] >> 7
                self.sectors = (c_size + 1) * (1 << (cmult + 2)) * (1 << (csd[5] & 15)) // 512
        except Exception:
            self._release()

    def readblocks(self, b, buf):
        for i in range(len(buf) // 512):
            addr = (b + i) * self.cdv
            if self._cmd(17, addr, 0xFF) != 0x00:
                self._release()
                raise OSError("CMD17 Hatasi")
            token = 0xFF
            for _ in range(4000):
                x = self.spi.read(1, 0xFF)[0]
                if x != 0xFF:
                    token = x
                    break
            if token != 0xFE:
                self._release()
                raise OSError("Okuma Token Hatasi")
            off = i * 512
            self.spi.readinto(memoryview(buf)[off:off + 512], 0xFF)
            self.spi.read(2, 0xFF)
            self._release()

    def writeblocks(self, b, buf):
        for i in range(len(buf) // 512):
            addr = (b + i) * self.cdv
            if self._cmd(24, addr, 0xFF) != 0x00:
                self._release()
                raise OSError("CMD24 Hatasi")
            self.spi.write(b"\xFF\xFE")
            off = i * 512
            self.spi.write(memoryview(buf)[off:off + 512])
            self.spi.write(b"\xFF\xFF")
            resp = 0xFF
            for _ in range(100):
                r = self.spi.read(1, 0xFF)[0]
                if r != 0xFF:
                    resp = r
                    break
            if (resp & 0x1F) != 0x05 and resp not in (0xCA, 0xE5, 0x00):
                self._release()
                raise OSError("Yazma Reddedildi: " + hex(resp))
            t0 = time.ticks_ms()
            while self.spi.read(1, 0xFF)[0] == 0x00:
                if time.ticks_diff(time.ticks_ms(), t0) > 1000:
                    self._release()
                    raise OSError("Yazma Zaman Asimi")
            self._release()

    def ioctl(self, op, arg):
        if op == 4:
            return self.sectors
        if op == 5:
            return 512
        return 0


# logger.py sdcard.SDCard(spi, cs) cagiriyor
SDCard = ReliableSD