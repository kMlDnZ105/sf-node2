class GpsNmea:
    def __init__(self, uart):
        self.uart = uart
        self.buf = b""
        self.lat_e7 = 0
        self.lon_e7 = 0
        self.sats = 0
        self.fix = False
        self.alt_m = 0

    def _coord(self, raw, hemi):
        if not raw:
            return 0
        v = float(raw)
        deg = int(v // 100)
        minutes = v - deg * 100
        dec = deg + minutes / 60
        if hemi in ("S", "W"):
            dec = -dec
        return int(dec * 1e7)

    def _parse(self, line):
        if not (line.startswith("$GNGGA") or line.startswith("$GPGGA") or line.startswith("$GNRMC") or line.startswith("$GPRMC")):
            return
        parts = line.split(",")
        try:
            if "GGA" in parts[0] and len(parts) > 7:
                self.lat_e7 = self._coord(parts[2], parts[3])
                self.lon_e7 = self._coord(parts[4], parts[5])
                self.sats = int(parts[7] or 0)
                self.fix = parts[6] not in ("", "0")
                if parts[9]:
                    self.alt_m = float(parts[9])
            elif "RMC" in parts[0] and len(parts) > 6 and parts[2] == "A":
                self.lat_e7 = self._coord(parts[3], parts[4])
                self.lon_e7 = self._coord(parts[5], parts[6])
                self.fix = True
        except ValueError:
            pass

    def poll(self):
        n = self.uart.any()
        if not n:
            return
        self.buf += self.uart.read(n) or b""
        if len(self.buf) > 2048:
            self.buf = self.buf[-512:]
        while True:
            i = self.buf.find(b"\n")
            if i < 0:
                break
            line = self.buf[:i].decode("ascii", "ignore").strip()
            self.buf = self.buf[i + 1 :]
            if line:
                self._parse(line)

    def read(self):
        return {
            "lat_e7": self.lat_e7,
            "lon_e7": self.lon_e7,
            "sats": self.sats,
            "fix": self.fix,
            "alt_m": self.alt_m,
        }
