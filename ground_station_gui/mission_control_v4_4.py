
# mission_control_v4_4.py - SF NODE 2 Gorev Kontrol (v4.4 - Birebir Protokol & Cift Yonlu Uplink)
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import serial
import serial.tools.list_ports
import threading
import queue
import struct
import math
import time
import csv
import os
import re
from datetime import datetime

try:
    import tkintermapview
    HARITA_MODULU_VAR = True
except ImportError:
    HARITA_MODULU_VAR = False

try:
    import matplotlib
    matplotlib.use("TkAgg")
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    GRAFIK_MODULU_VAR = True
except ImportError:
    GRAFIK_MODULU_VAR = False

DENIZ_SEVIYESI_BASINC_PA = 101325.0

# Uydu protocol.py ile birebir sabitler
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

CMD_ADLARI = {
    CMD_PING: "PING",
    CMD_GET_TLM: "GET_TLM",
    CMD_SET_MODE: "SET_MODE",
    CMD_RESET: "RESET",
}

FLAG_BITLERI = [
    (0, "INA"), (1, "IMU"), (2, "BMP"), (3, "ADS"),
    (4, "MAG"), (5, "DS"), (6, "GPS"), (7, "SD"),
]


def xor_checksum(type_id, payload):
    csum = type_id ^ len(payload)
    for b in payload:
        csum ^= b
    return csum & 0xFF


def paket_olustur(type_id, payload=b""):
    return SYNC + bytes([type_id, len(payload)]) + payload + bytes([xor_checksum(type_id, payload)])


def bayrak_metni(flags):
    aktif = [ad for bit, ad in FLAG_BITLERI if flags & (1 << bit)]
    eksik = [ad for bit, ad in FLAG_BITLERI if not (flags & (1 << bit))]
    if not eksik:
        return f"0x{flags:02X} (8/8 TAMAM)"
    return f"0x{flags:02X} (EKSİK: {','.join(eksik)})"


def haversine_mesafe_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def irtifa_hesapla_m(p_pa, referans_pa=DENIZ_SEVIYESI_BASINC_PA):
    if not p_pa or p_pa <= 0 or not referans_pa or referans_pa <= 0:
        return 0.0
    return round(44330.0 * (1.0 - (float(p_pa) / float(referans_pa)) ** 0.1903), 2)


def pil_yuzdesi_ve_sure_hesapla(v_bus, i_ma):
    if v_bus is None or v_bus <= 0:
        return 0, "--%", "-- dk"
    if v_bus > 4.35:
        return 100, f"USB GÜCÜ (%100) ({v_bus:.2f}V)", "Sınırsız (USB)"
    yuzde = int(max(0, min(100, (v_bus - 3.30) / (4.20 - 3.30) * 100)))
    pil_kapasite_mah = 2500.0
    if i_ma is not None and i_ma > 5:
        kalan_mah = pil_kapasite_mah * (yuzde / 100.0)
        kalan_dakika = int((kalan_mah / i_ma) * 60)
        saat, dk = divmod(kalan_dakika, 60)
        sure_str = f"~{saat} sa {dk} dk" if saat > 0 else f"~{dk} dk"
    else:
        sure_str = "Hesaplanıyor..."
    return yuzde, f"%{yuzde} ({v_bus:.2f}V)", sure_str


def gunes_yonu_ve_parlaklik_hesapla(ldr0, ldr1, ldr2, ldr3):
    # ldr0=+X, ldr1=-X, ldr2=+Y, ldr3=-Y (mV, 0-3300 mV)
    maks_deger = max(0, ldr0, ldr1, ldr2, ldr3)
    parlaklik_yuzde = int(min(100, max(0, (maks_deger / 3300.0) * 100)))
    dx = float(ldr0 - ldr1)
    dy = float(ldr2 - ldr3)
    if abs(dx) < 25 and abs(dy) < 25:
        return 0, "EŞİT / LOŞ", parlaklik_yuzde
    aci_deg = int((math.degrees(math.atan2(dx, dy)) + 360) % 360)
    yonler = ["+Y (0°)", "+X/+Y (45°)", "+X (90°)", "+X/-Y (135°)",
              "-Y (180°)", "-X/-Y (225°)", "-X (270°)", "-X/+Y (315°)"]
    yon_idx = int(((aci_deg + 22.5) % 360) // 45)
    return aci_deg, yonler[yon_idx], parlaklik_yuzde


def guvenli_float(deger, varsayilan=None):
    try:
        if deger is None or str(deger).strip() == "":
            return varsayilan
        return float(str(deger).strip())
    except ValueError:
        return varsayilan


class GpsFiltresi:
    """Tek paketlik sicramalari eler, sinyal kesintisi sonrasi 2. tutarli pakette rotayi surdurur."""

    def __init__(self, maks_anlik_sicrama_m=500.0, maks_hiz_ms=100.0):
        self.maks_anlik_sicrama_m = maks_anlik_sicrama_m
        self.maks_hiz_ms = maks_hiz_ms
        self.son_gecerli = None  # (lat, lon, t)
        self.aday = None         # (lat, lon, t)
        self.elenen_sayisi = 0

    def sifirla(self):
        self.son_gecerli = None
        self.aday = None
        self.elenen_sayisi = 0

    def dogrula(self, lat, lon, sats, gps_ok, t_sn):
        if not gps_ok or sats < 4:
            return False, "Kilit yok"
        if lat is None or lon is None:
            return False, "Boş koordinat"
        if abs(lat) < 0.1 and abs(lon) < 0.1:
            return False, "Sıfır koordinat"
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            self.elenen_sayisi += 1
            return False, "Sınır dışı"

        if self.son_gecerli is None:
            self.son_gecerli = (lat, lon, t_sn)
            self.aday = None
            return True, "İlk kilit"

        prev_lat, prev_lon, prev_t = self.son_gecerli
        mesafe = haversine_mesafe_m(prev_lat, prev_lon, lat, lon)
        dt = max(1.0, abs(t_sn - prev_t))
        izinli_mesafe = max(self.maks_anlik_sicrama_m, dt * self.maks_hiz_ms)

        if mesafe <= izinli_mesafe:
            self.son_gecerli = (lat, lon, t_sn)
            self.aday = None
            return True, "OK"

        # Buyuk sicrama: once aday olarak sakla; sonraki paket bu adaya yakinsa gercek konumdur
        if self.aday is not None:
            aday_mesafe = haversine_mesafe_m(self.aday[0], self.aday[1], lat, lon)
            if aday_mesafe <= self.maks_anlik_sicrama_m:
                self.son_gecerli = (lat, lon, t_sn)
                self.aday = None
                return True, "Kesinti sonrası yeni kilit"

        self.aday = (lat, lon, t_sn)
        self.elenen_sayisi += 1
        return False, f"Sıçrama elendi ({mesafe:.0f} m)"


class YerIstasyonuUygulamasi:
    def __init__(self, root):
        self.root = root
        self.root.title("SF NODE 2 - GÖREV KONTROL MERKEZİ [v4.4 - ÇİFT YÖNLÜ PROTOKOL & GPS FİLTRESİ]")
        self.root.geometry("1540x940")
        self.root.configure(bg="#0d1117")
        self.root.protocol("WM_DELETE_WINDOW", self._kapat)

        self._ttk_stil_ayarla()

        self.ser = None
        self.bagli = False
        self.veri_kuyrugu = queue.Queue()
        self.bekleyen_komut = None  # (etiket, payload_bytes)
        self.son_komut_zamani = 0.0
        self.son_komut_adi = None
        self.son_rx_zamani = 0.0
        self.csum_hata_sayisi = 0
        self.crc_hata_sayisi = 0
        self.gps_filtresi = GpsFiltresi()

        self.son_durum = {
            "pkt": 0, "seq": 0, "pkt_tip": "--", "up_s": 0, "mode": 1, "bayrak": 0,
            "v_bat": 0.0, "i_yuk": 0.0, "guc_w": 0.0,
            "pil_yuzde_int": 0, "pil_durum_str": "--", "kalan_sure_str": "--",
            "t_bat": 0.0, "t_lora": 0.0, "t_imu": 0.0,
            "p_pa": 0, "baro_alt": 0.0, "deniz_alt_asl": 0.0, "ilk_basinc": None,
            "ax": 0.0, "ay": 0.0, "az": 0.0, "toplam_g": 0.0, "egim_deg": 0,
            "ldr0": 0, "ldr1": 0, "ldr2": 0, "ldr3": 0,
            "gunes_aci": 0, "gunes_yon": "--", "gunes_parlaklik": 0,
            "g_fix": 0, "g_sat": 0, "g_lat": None, "g_lon": None,
            "yatay_menzil_m": 0.0,
            "son_ack": "HAZIR", "rssi": 0, "snr": 0.0,
        }

        self.ev_lat = 39.9805
        self.ev_lon = 32.7175
        self.son_lat = None
        self.son_lon = None
        self.rota_noktalari = []
        self.uydu_marker = None
        self.ev_marker = None
        self.rota_cizgisi = None
        self.analiz_rota_cizgisi = None
        self.analiz_markerlar = []

        self.max_canli_nokta = 200
        self.canli_veri = {
            "zaman": [], "baro_alt": [], "deniz_alt_asl": [], "p_pa": [],
            "v_bat": [], "i_yuk": [], "t_bat": [], "t_lora": [], "t_imu": [],
            "ax": [], "ay": [], "az": [],
        }

        self.analiz_verileri = []
        self.analiz_sutunlari = []

        zaman_etiketi = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.csv_ad = f"yer_istasyonu_telemetri_{zaman_etiketi}.csv"
        self.csv_dosya = open(self.csv_ad, "w", newline="", encoding="utf-8")
        self.csv_yazici = csv.writer(self.csv_dosya)
        self.csv_basliklar = [
            "PC_Saat", "RSSI_dBm", "SNR_dB", "Paket_No", "Seq", "Paket_Tipi", "Uptime_s",
            "Mod", "Durum_Bayrak", "V_Bat_V", "I_Yuk_mA", "Guc_W", "Pil_Yuzde",
            "T_Batarya_C", "T_LoRa_C", "T_IMU_C",
            "Basinc_Pa", "Bagil_Irtifa_AGL_m", "Deniz_Seviyesi_Irtifa_ASL_m",
            "AX_g", "AY_g", "AZ_g", "Toplam_G", "Egim_Derece",
            "Gunes_Aci_Derece", "Gunes_Yon", "Parlaklik_Yuzde",
            "LDR0_pX_mV", "LDR1_nX_mV", "LDR2_pY_mV", "LDR3_nY_mV",
            "GPS_Fix", "GPS_Uydu", "GPS_Lat", "GPS_Lon",
            "Yatay_Menzil_m", "Son_ACK", "Ham_Hex",
        ]
        self.csv_yazici.writerow(self.csv_basliklar)

        self._ust_bar_olustur()
        self._sekmeleri_olustur()
        self._portlari_yenile()

        self.root.after(30, self._kuyrugu_isle)

    def _kapat(self):
        self.bagli = False
        if self.ser:
            try:
                self.ser.close()
            except Exception:
                pass
        try:
            self.csv_dosya.flush()
            self.csv_dosya.close()
        except Exception:
            pass
        self.root.destroy()

    def _ttk_stil_ayarla(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background="#0d1117", borderwidth=0)
        style.configure(
            "TNotebook.Tab", background="#161b22", foreground="#8b949e",
            padding=[16, 8], font=("Consolas", 10, "bold"), borderwidth=0,
        )
        style.map("TNotebook.Tab", background=[("selected", "#1f6feb")], foreground=[("selected", "#ffffff")])
        style.configure("Treeview", background="#0d1117", foreground="#c9d1d9", fieldbackground="#0d1117", font=("Consolas", 9), rowheight=24)
        style.configure("Treeview.Heading", background="#161b22", foreground="#58a6ff", font=("Consolas", 9, "bold"))
        style.map("Treeview", background=[("selected", "#1f6feb")])

    def _ust_bar_olustur(self):
        ust_bar = tk.Frame(self.root, bg="#161b22", pady=8, padx=12)
        ust_bar.pack(fill=tk.X, side=tk.TOP)

        tk.Label(
            ust_bar, text="SF NODE 2 GÖREV KONTROL [v4.4]",
            font=("Consolas", 14, "bold"), fg="#58a6ff", bg="#161b22",
        ).pack(side=tk.LEFT, padx=(0, 18))

        tk.Label(ust_bar, text="Port:", fg="#c9d1d9", bg="#161b22", font=("Consolas", 10)).pack(side=tk.LEFT)
        self.port_combo = ttk.Combobox(ust_bar, width=12, state="readonly")
        self.port_combo.pack(side=tk.LEFT, padx=5)

        tk.Button(ust_bar, text="Yenile", command=self._portlari_yenile, bg="#21262d", fg="white", relief=tk.FLAT, padx=8).pack(side=tk.LEFT, padx=2)
        self.baglan_btn = tk.Button(ust_bar, text="BAĞLAN", command=self._baglanti_degistir, bg="#238636", fg="white", font=("Consolas", 10, "bold"), relief=tk.FLAT, padx=12)
        self.baglan_btn.pack(side=tk.LEFT, padx=8)

        self.lbl_baglanti = self._rozet_olustur(ust_bar, "DURUM: BAĞLI DEĞİL", "#f85149")
        self.lbl_rssi = self._rozet_olustur(ust_bar, "RSSI: -- dBm | SNR: -- dB", "#8b949e")
        self.lbl_menzil = self._rozet_olustur(ust_bar, "MENZİL: 0.0 m (0.00 km)", "#3fb950")
        self.lbl_ack = self._rozet_olustur(ust_bar, "KOMUT: HAZIR", "#d29922")

    def _sekmeleri_olustur(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=6)

        self.sekme_canli = tk.Frame(self.notebook, bg="#0d1117")
        self.sekme_grafik = tk.Frame(self.notebook, bg="#0d1117")
        self.sekme_analiz = tk.Frame(self.notebook, bg="#0d1117")

        self.notebook.add(self.sekme_canli, text=" CANLI OPERASYON & HARİTA ")
        self.notebook.add(self.sekme_grafik, text=" CANLI TELEMETRİ GRAFİKLERİ ")
        self.notebook.add(self.sekme_analiz, text=" SD KART & LOG ANALİZİ ")

        self._canli_operasyon_sekmesi_kur()
        self._canli_grafik_sekmesi_kur()
        self._sd_analiz_sekmesi_kur()

    # =========================================================================
    # SEKME 1: CANLI OPERASYON & HARİTA
    # =========================================================================
    def _canli_operasyon_sekmesi_kur(self):
        ana_govde = tk.PanedWindow(self.sekme_canli, orient=tk.HORIZONTAL, bg="#0d1117", sashwidth=6)
        ana_govde.pack(fill=tk.BOTH, expand=True, pady=4)

        sol_panel = tk.Frame(ana_govde, bg="#0d1117")
        sag_panel = tk.Frame(ana_govde, bg="#0d1117")
        ana_govde.add(sol_panel, width=740)
        ana_govde.add(sag_panel, width=760)

        harita_cerceve = tk.LabelFrame(
            sol_panel, text=" CANLI UYDU KONUMU VE FİLTRELİ UÇUŞ ROTASI ",
            font=("Consolas", 10, "bold"), fg="#58a6ff", bg="#161b22", bd=1,
        )
        harita_cerceve.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        harita_kontrol = tk.Frame(harita_cerceve, bg="#161b22")
        harita_kontrol.pack(fill=tk.X, padx=6, pady=4)

        tk.Button(harita_kontrol, text="Uyduya Odakla", command=self._uyduya_odakla, bg="#1f6feb", fg="white", font=("Consolas", 9, "bold"), relief=tk.FLAT, padx=8).pack(side=tk.LEFT, padx=3)
        tk.Button(harita_kontrol, text="Ev (0m) Yap", command=self._ev_konumu_ayarla, bg="#21262d", fg="#c9d1d9", font=("Consolas", 9), relief=tk.FLAT, padx=8).pack(side=tk.LEFT, padx=3)
        tk.Button(harita_kontrol, text="Rotayı Temizle", command=self._canli_rotayi_temizle, bg="#21262d", fg="#f85149", font=("Consolas", 9), relief=tk.FLAT, padx=8).pack(side=tk.LEFT, padx=3)

        if HARITA_MODULU_VAR:
            tk.Button(harita_kontrol, text="Sokak", command=lambda: self.map_widget.set_tile_server("https://a.tile.openstreetmap.org/{z}/{x}/{y}.png"), bg="#21262d", fg="#c9d1d9", font=("Consolas", 9), relief=tk.FLAT, padx=6).pack(side=tk.RIGHT, padx=2)
            tk.Button(harita_kontrol, text="Uydu", command=lambda: self.map_widget.set_tile_server("https://mt0.google.com/vt/lyrs=s&hl=tr&x={x}&y={y}&z={z}", max_zoom=22), bg="#21262d", fg="#c9d1d9", font=("Consolas", 9), relief=tk.FLAT, padx=6).pack(side=tk.RIGHT, padx=2)

            self.map_widget = tkintermapview.TkinterMapView(harita_cerceve, corner_radius=0)
            self.map_widget.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
            self.map_widget.set_position(self.ev_lat, self.ev_lon)
            self.map_widget.set_zoom(16)
            self.ev_marker = self.map_widget.set_marker(self.ev_lat, self.ev_lon, text="YER İSTASYONU")
        else:
            self.radar_canvas = tk.Canvas(harita_cerceve, bg="#090d16", highlightthickness=0)
            self.radar_canvas.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
            self.radar_canvas.create_text(
                350, 200,
                text="Harita modülü yok.\nTerminalde: pip install tkintermapview",
                fill="#8b949e", font=("Consolas", 11), justify=tk.CENTER,
            )

        # Uplink Komut Merkezi (commands.py ile birebir)
        komut_cerceve = tk.LabelFrame(
            sol_panel, text=" UYDU KOMUT MERKEZİ (TYPE_CMD 0x10 - SENKRON RX PENCERESİ) ",
            font=("Consolas", 10, "bold"), fg="#d29922", bg="#161b22", bd=1,
        )
        komut_cerceve.pack(fill=tk.X)

        btn_satir = tk.Frame(komut_cerceve, bg="#161b22")
        btn_satir.pack(fill=tk.X, padx=8, pady=6)

        komutlar = [
            ("PING (0x01)", lambda: self._uydu_komut_planla("PING", bytes([CMD_PING])), "#1f6feb"),
            ("TLM İSTE (0x02)", lambda: self._uydu_komut_planla("GET_TLM", bytes([CMD_GET_TLM])), "#238636"),
            ("MOD: NOMINAL", lambda: self._uydu_komut_planla("SET_MODE NOMINAL", bytes([CMD_SET_MODE, MODE_NOMINAL])), "#8957e5"),
            ("MOD: SAFE", lambda: self._uydu_komut_planla("SET_MODE SAFE", bytes([CMD_SET_MODE, MODE_SAFE])), "#d29922"),
            ("BARO 0m (PC)", self._baro_sifirla, "#21262d"),
            ("RESET (0x04)", self._reset_komut_onayli, "#da3633"),
        ]
        for etiket, fn, renk in komutlar:
            tk.Button(
                btn_satir, text=etiket, command=fn,
                bg=renk, fg="white", font=("Consolas", 9, "bold"), relief=tk.FLAT, padx=6, pady=5, cursor="hand2",
            ).pack(side=tk.LEFT, padx=3, expand=True, fill=tk.X)

        # Sağ Panel: 16 Telemetri Kartı
        tele_cerceve = tk.LabelFrame(
            sag_panel, text=" CANLI TELEMETRİ (GERÇEK PROTOKOL VERİLERİ) ",
            font=("Consolas", 10, "bold"), fg="#3fb950", bg="#161b22", bd=1,
        )
        tele_cerceve.pack(fill=tk.X, pady=(0, 8))

        grid = tk.Frame(tele_cerceve, bg="#161b22")
        grid.pack(fill=tk.X, padx=8, pady=4)

        self.kartlar = {}
        alan_tanimlari = [
            ("PAKET / SEQ / UPTIME", "paket_sure", "#58a6ff"),
            ("BATARYA DOLULUK (%)", "pil_yuzde", "#3fb950"),
            ("TAHMİNİ KALAN SÜRE", "pil_sure", "#3fb950"),
            ("GÜÇ (INA219 VOLTAJ & AKIM)", "guc", "#3fb950"),
            ("BATARYA & LORA SICAKLIĞI (DS18B20)", "t_ds", "#f0883e"),
            ("IMU ÇİP SICAKLIĞI (MPU6050)", "t_imu", "#f0883e"),
            ("BASINÇ / BAĞIL İRTİFA (AGL)", "baro", "#a371f7"),
            ("DENİZ SEVİYESİ İRTİFA (ASL / RAKIM)", "deniz_irtifa", "#d2a8ff"),
            ("GPS KİLİT / UYDU / FİLTRE", "gps_durum", "#a371f7"),
            ("GPS ENLEM / BOYLAM", "gps_konum", "#58a6ff"),
            ("GÜNEŞ YÖNÜ & PARLAKLIK (ADS1115)", "gunes", "#d29922"),
            ("HAM LDR (+X, -X, +Y, -Y mV)", "ldr_ham", "#d29922"),
            ("İVMEÖLÇER (AX, AY, AZ)", "imu_a", "#58a6ff"),
            ("TOPLAM G & EĞİM AÇISI", "imu_g", "#d29922"),
            ("UÇUŞ MODU & ALT SİSTEM BAYRAKLARI", "flags_kart", "#3fb950"),
            ("SON UPLINK ACK & HATA SAYACI", "ack_kart", "#d29922"),
        ]

        for idx, (baslik, anahtar, renk) in enumerate(alan_tanimlari):
            r, col = divmod(idx, 2)
            kutu = tk.Frame(grid, bg="#0d1117", bd=1, relief=tk.SOLID, padx=8, pady=3)
            kutu.grid(row=r, column=col, sticky="nsew", padx=4, pady=2)
            grid.grid_columnconfigure(col, weight=1)
            tk.Label(kutu, text=baslik, font=("Consolas", 8), fg="#8b949e", bg="#0d1117", anchor="w").pack(fill=tk.X)
            deger_lbl = tk.Label(kutu, text="---", font=("Consolas", 10, "bold"), fg=renk, bg="#0d1117", anchor="w")
            deger_lbl.pack(fill=tk.X)
            self.kartlar[anahtar] = deger_lbl

        log_cerceve = tk.LabelFrame(
            sag_panel, text=f" CANLI LOG ({self.csv_ad}) ",
            font=("Consolas", 10, "bold"), fg="#c9d1d9", bg="#161b22", bd=1,
        )
        log_cerceve.pack(fill=tk.BOTH, expand=True)

        self.txt_log = tk.Text(log_cerceve, bg="#090d16", fg="#c9d1d9", font=("Consolas", 9), relief=tk.FLAT, wrap=tk.NONE)
        kaydirma = tk.Scrollbar(log_cerceve, command=self.txt_log.yview)
        self.txt_log.configure(yscrollcommand=kaydirma.set)
        kaydirma.pack(side=tk.RIGHT, fill=tk.Y)
        self.txt_log.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        self.txt_log.tag_config("rx", foreground="#3fb950")
        self.txt_log.tag_config("rx_fast", foreground="#58a6ff")
        self.txt_log.tag_config("cmd", foreground="#d29922")
        self.txt_log.tag_config("ack", foreground="#a371f7")
        self.txt_log.tag_config("err", foreground="#f85149")
        self.txt_log.tag_config("sys", foreground="#8b949e")

    # =========================================================================
    # SEKME 2: CANLI GRAFİKLER
    # =========================================================================
    def _canli_grafik_sekmesi_kur(self):
        ust = tk.Frame(self.sekme_grafik, bg="#161b22", pady=6, padx=10)
        ust.pack(fill=tk.X)
        tk.Label(ust, text="ANLIK SENSÖR GRAFİKLERİ (Son 200 TLM Paketi)", font=("Consolas", 11, "bold"), fg="#58a6ff", bg="#161b22").pack(side=tk.LEFT)
        tk.Button(ust, text="Grafikleri Sıfırla", command=self._canli_grafikleri_sifirla, bg="#da3633", fg="white", font=("Consolas", 9, "bold"), relief=tk.FLAT, padx=10).pack(side=tk.RIGHT)

        if not GRAFIK_MODULU_VAR:
            tk.Label(self.sekme_grafik, text="matplotlib yüklü değil (pip install matplotlib)", fg="#f85149", bg="#0d1117", font=("Consolas", 12)).pack(expand=True)
            return

        self.fig_canli = Figure(figsize=(12, 7), dpi=100, facecolor="#0d1117")
        self.ax_irtifa = self.fig_canli.add_subplot(221)
        self.ax_guc = self.fig_canli.add_subplot(222)
        self.ax_sicaklik = self.fig_canli.add_subplot(223)
        self.ax_imu = self.fig_canli.add_subplot(224)
        self.fig_canli.subplots_adjust(hspace=0.35, wspace=0.25, left=0.06, right=0.96, top=0.93, bottom=0.08)

        self._grafik_stili_uygula(self.ax_irtifa, "Bağıl (AGL) & Deniz Seviyesi (ASL) İrtifa", "Uptime (s)", "m")
        self._grafik_stili_uygula(self.ax_guc, "Batarya Voltajı (V) & Akım (mA)", "Uptime (s)", "V")
        self._grafik_stili_uygula(self.ax_sicaklik, "Sıcaklıklar (Pil, LoRa, IMU)", "Uptime (s)", "°C")
        self._grafik_stili_uygula(self.ax_imu, "MPU6050 İvmeölçer (AX, AY, AZ)", "Uptime (s)", "g")

        self.canvas_canli = FigureCanvasTkAgg(self.fig_canli, master=self.sekme_grafik)
        self.canvas_canli.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

    def _grafik_stili_uygula(self, ax, baslik, x_etiket, y_etiket):
        ax.set_facecolor("#161b22")
        ax.set_title(baslik, color="#58a6ff", fontsize=10, fontweight="bold", fontname="Consolas")
        ax.set_xlabel(x_etiket, color="#8b949e", fontsize=8)
        ax.set_ylabel(y_etiket, color="#8b949e", fontsize=8)
        ax.tick_params(colors="#c9d1d9", labelsize=8)
        ax.grid(True, color="#21262d", linestyle="--", linewidth=0.6)
        for spine in ax.spines.values():
            spine.set_color("#30363d")

    def _canli_grafikleri_guncelle(self):
        if not GRAFIK_MODULU_VAR or not self.canli_veri["zaman"]:
            return
        t = self.canli_veri["zaman"]

        self.ax_irtifa.cla()
        self._grafik_stili_uygula(self.ax_irtifa, "Bağıl (AGL) & Deniz Seviyesi (ASL)", "Uptime (s)", "m")
        self.ax_irtifa.plot(t, self.canli_veri["baro_alt"], color="#a371f7", label="AGL (m)", linewidth=1.8)
        self.ax_irtifa.plot(t, self.canli_veri["deniz_alt_asl"], color="#58a6ff", label="ASL (m)", linestyle="--", linewidth=1.4)
        self.ax_irtifa.legend(loc="upper left", facecolor="#0d1117", edgecolor="#30363d", labelcolor="#c9d1d9", fontsize=8)

        self.ax_guc.cla()
        self._grafik_stili_uygula(self.ax_guc, "INA219 Voltaj (V) & Akım (mA)", "Uptime (s)", "V")
        self.ax_guc.plot(t, self.canli_veri["v_bat"], color="#3fb950", label="Voltaj (V)", linewidth=1.8)
        self.ax_guc.legend(loc="upper left", facecolor="#0d1117", edgecolor="#30363d", labelcolor="#c9d1d9", fontsize=8)

        self.ax_sicaklik.cla()
        self._grafik_stili_uygula(self.ax_sicaklik, "Sıcaklıklar (°C)", "Uptime (s)", "°C")
        self.ax_sicaklik.plot(t, self.canli_veri["t_bat"], color="#3fb950", label="Batarya", linewidth=1.5)
        self.ax_sicaklik.plot(t, self.canli_veri["t_lora"], color="#f85149", label="LoRa", linewidth=1.5)
        self.ax_sicaklik.plot(t, self.canli_veri["t_imu"], color="#f0883e", label="IMU", linewidth=1.5)
        self.ax_sicaklik.legend(loc="upper left", facecolor="#0d1117", edgecolor="#30363d", labelcolor="#c9d1d9", fontsize=8)

        self.ax_imu.cla()
        self._grafik_stili_uygula(self.ax_imu, "MPU6050 İvmeölçer (g)", "Uptime (s)", "g")
        self.ax_imu.plot(t, self.canli_veri["ax"], color="#f85149", label="AX", linewidth=1.2)
        self.ax_imu.plot(t, self.canli_veri["ay"], color="#3fb950", label="AY", linewidth=1.2)
        self.ax_imu.plot(t, self.canli_veri["az"], color="#58a6ff", label="AZ", linewidth=1.2)
        self.ax_imu.legend(loc="upper left", facecolor="#0d1117", edgecolor="#30363d", labelcolor="#c9d1d9", fontsize=8)

        self.canvas_canli.draw_idle()

    def _canli_grafikleri_sifirla(self):
        for k in self.canli_veri:
            self.canli_veri[k].clear()
        if GRAFIK_MODULU_VAR:
            self.canvas_canli.draw_idle()

    # =========================================================================
    # SEKME 3: SD KART (tlm.csv) & LOG ANALİZİ + HARİTA OYNATMA
    # =========================================================================
    def _sd_analiz_sekmesi_kur(self):
        ust = tk.Frame(self.sekme_analiz, bg="#161b22", pady=8, padx=12)
        ust.pack(fill=tk.X)

        tk.Button(ust, text="SD Kart / Log Aç (tlm.csv / PC CSV)", command=self._analiz_dosyasi_ac, bg="#1f6feb", fg="white", font=("Consolas", 10, "bold"), relief=tk.FLAT, padx=12, pady=4).pack(side=tk.LEFT, padx=(0, 8))
        tk.Button(ust, text="Canlı Kaydı Yükle", command=lambda: self._dosyayi_ayristir_ve_yukle(self.csv_ad), bg="#8957e5", fg="white", font=("Consolas", 9, "bold"), relief=tk.FLAT, padx=10, pady=4).pack(side=tk.LEFT, padx=4)
        tk.Button(ust, text="Temiz CSV Dışa Aktar", command=self._analiz_csv_disa_aktar, bg="#238636", fg="white", font=("Consolas", 9, "bold"), relief=tk.FLAT, padx=10, pady=4).pack(side=tk.LEFT, padx=4)

        self.lbl_analiz_dosya = tk.Label(ust, text="Henüz dosya yüklenmedi.", font=("Consolas", 10), fg="#8b949e", bg="#161b22")
        self.lbl_analiz_dosya.pack(side=tk.LEFT, padx=14)

        ist_cerceve = tk.LabelFrame(self.sekme_analiz, text=" UÇUŞ & TEST İSTATİSTİKLERİ ", font=("Consolas", 9, "bold"), fg="#d29922", bg="#161b22", bd=1)
        ist_cerceve.pack(fill=tk.X, padx=6, pady=6)
        ist_grid = tk.Frame(ist_cerceve, bg="#161b22")
        ist_grid.pack(fill=tk.X, padx=6, pady=4)

        self.ist_kartlar = {}
        for idx, (baslik, anahtar, renk) in enumerate([
            ("TOPLAM KAYIT & SÜRE", "ist_paket", "#58a6ff"),
            ("MAKS AGL / ASL İRTİFA", "ist_irtifa", "#a371f7"),
            ("MAKS TOPLAM G", "ist_ivme", "#f85149"),
            ("PİL VOLTAJI (MİN/MAKS)", "ist_pil", "#3fb950"),
            ("MAKS LORA / PİL SICAKLIK", "ist_sicaklik", "#f0883e"),
            ("GPS GEÇERLİ / ELENEN", "ist_gps", "#3fb950"),
        ]):
            kutu = tk.Frame(ist_grid, bg="#0d1117", bd=1, relief=tk.SOLID, padx=8, pady=4)
            kutu.grid(row=0, column=idx, sticky="nsew", padx=4, pady=2)
            ist_grid.grid_columnconfigure(idx, weight=1)
            tk.Label(kutu, text=baslik, font=("Consolas", 8), fg="#8b949e", bg="#0d1117", anchor="w").pack(fill=tk.X)
            lbl = tk.Label(kutu, text="---", font=("Consolas", 10, "bold"), fg=renk, bg="#0d1117", anchor="w")
            lbl.pack(fill=tk.X)
            self.ist_kartlar[anahtar] = lbl

        self.analiz_alt_notebook = ttk.Notebook(self.sekme_analiz)
        self.analiz_alt_notebook.pack(fill=tk.BOTH, expand=True, padx=6, pady=4)

        self.alt_sekme_grafik = tk.Frame(self.analiz_alt_notebook, bg="#0d1117")
        self.alt_sekme_harita = tk.Frame(self.analiz_alt_notebook, bg="#0d1117")
        self.alt_sekme_tablo = tk.Frame(self.analiz_alt_notebook, bg="#0d1117")

        self.analiz_alt_notebook.add(self.alt_sekme_grafik, text=" ÖZEL GRAFİK ANALİZİ ")
        self.analiz_alt_notebook.add(self.alt_sekme_harita, text=" FİLTRELİ UÇUŞ ROTASI (HARİTA) ")
        self.analiz_alt_notebook.add(self.alt_sekme_tablo, text=" HAM VERİ TABLOSU ")

        bar = tk.Frame(self.alt_sekme_grafik, bg="#161b22", pady=6, padx=10)
        bar.pack(fill=tk.X)
        tk.Label(bar, text="X:", fg="#c9d1d9", bg="#161b22", font=("Consolas", 9)).pack(side=tk.LEFT)
        self.cmb_x = ttk.Combobox(bar, width=18, state="readonly")
        self.cmb_x.pack(side=tk.LEFT, padx=6)
        tk.Label(bar, text="Y1:", fg="#58a6ff", bg="#161b22", font=("Consolas", 9, "bold")).pack(side=tk.LEFT, padx=(8, 0))
        self.cmb_y1 = ttk.Combobox(bar, width=22, state="readonly")
        self.cmb_y1.pack(side=tk.LEFT, padx=6)
        tk.Label(bar, text="Y2:", fg="#f0883e", bg="#161b22", font=("Consolas", 9, "bold")).pack(side=tk.LEFT, padx=(8, 0))
        self.cmb_y2 = ttk.Combobox(bar, width=22, state="readonly")
        self.cmb_y2.pack(side=tk.LEFT, padx=6)
        tk.Button(bar, text="GRAFİĞİ ÇİZ", command=self._ozel_analiz_grafigi_ciz, bg="#8957e5", fg="white", font=("Consolas", 9, "bold"), relief=tk.FLAT, padx=12).pack(side=tk.LEFT, padx=10)

        if GRAFIK_MODULU_VAR:
            self.fig_analiz = Figure(figsize=(11, 5.5), dpi=100, facecolor="#0d1117")
            self.ax_analiz_1 = self.fig_analiz.add_subplot(111)
            self._grafik_stili_uygula(self.ax_analiz_1, "SD Kart Veri Analizi", "X", "Y")
            self.canvas_analiz = FigureCanvasTkAgg(self.fig_analiz, master=self.alt_sekme_grafik)
            tb_frame = tk.Frame(self.alt_sekme_grafik, bg="#161b22")
            tb_frame.pack(fill=tk.X)
            NavigationToolbar2Tk(self.canvas_analiz, tb_frame).update()
            self.canvas_analiz.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        if HARITA_MODULU_VAR:
            self.analiz_map = tkintermapview.TkinterMapView(self.alt_sekme_harita, corner_radius=0)
            self.analiz_map.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
            self.analiz_map.set_position(self.ev_lat, self.ev_lon)
            self.analiz_map.set_zoom(14)

        tablo_cerceve = tk.Frame(self.alt_sekme_tablo, bg="#0d1117")
        tablo_cerceve.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        scroll_y = ttk.Scrollbar(tablo_cerceve, orient=tk.VERTICAL)
        scroll_x = ttk.Scrollbar(tablo_cerceve, orient=tk.HORIZONTAL)
        self.tree_analiz = ttk.Treeview(tablo_cerceve, yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set, show="headings")
        scroll_y.config(command=self.tree_analiz.yview)
        scroll_x.config(command=self.tree_analiz.xview)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.tree_analiz.pack(fill=tk.BOTH, expand=True)

    # =========================================================================
    # GERÇEK PROTOKOL ÇÖZÜCÜ (protocol.py + telemetry.py)
    # =========================================================================
    def _binary_hex_coz(self, hex_str, rssi=None, snr=None):
        try:
            raw = bytes.fromhex(hex_str.strip())
        except ValueError:
            return False

        if len(raw) < 5 or raw[0:2] != SYNC:
            return False

        pkt_type = raw[2]
        payload_len = raw[3]
        if len(raw) < 5 + payload_len:
            return False

        payload = raw[4:4 + payload_len]
        csum = raw[4 + payload_len]
        if csum != xor_checksum(pkt_type, payload):
            self.csum_hata_sayisi += 1
            self._log_yaz(f"[CSUM HATA #{self.csum_hata_sayisi}] Bozuk paket elendi: {hex_str[:32]}...", "err")
            return False

        if rssi is not None:
            self.son_durum["rssi"] = rssi
        if snr is not None:
            self.son_durum["snr"] = snr
        self.son_rx_zamani = time.time()

        # 1. ACK / NACK (0x11 / 0x12)
        if pkt_type in (TYPE_ACK, TYPE_NACK):
            cmd_id = payload[0] if len(payload) >= 1 else 0
            cmd_ad = CMD_ADLARI.get(cmd_id, f"0x{cmd_id:02X}")
            ek = ""
            if cmd_id == CMD_SET_MODE and len(payload) >= 2:
                self.son_durum["mode"] = payload[1]
                ek = f" -> {'NOMINAL' if payload[1] == MODE_NOMINAL else 'SAFE'}"
            durum_str = "ACK" if pkt_type == TYPE_ACK else "NACK"
            self.son_durum["pkt_tip"] = durum_str
            gecikme = int((time.time() - self.son_komut_zamani) * 1000) if self.son_komut_zamani else 0
            mesaj = f"{durum_str}: {cmd_ad}{ek} ({gecikme} ms)"
            self.son_durum["son_ack"] = mesaj
            self.lbl_ack.configure(text=mesaj, fg="#3fb950" if pkt_type == TYPE_ACK else "#f85149")
            self._log_yaz(f"[UYDU {mesaj}] RSSI:{self.son_durum['rssi']} dBm SNR:{self.son_durum['snr']:.1f} dB", "ack")
            return True

        # 2. BEACON (0x01, 7 bayt: >BBHhB)
        if pkt_type == TYPE_BEACON and len(payload) == 7:
            mode, flags, vbus_mv, tbatt_x10, seq = struct.unpack(">BBHhB", payload)
            self.son_durum["pkt"] += 1
            self.son_durum["seq"] = seq
            self.son_durum["pkt_tip"] = "BEACON"
            self.son_durum["mode"] = mode
            self.son_durum["bayrak"] = flags
            self.son_durum["v_bat"] = round(vbus_mv / 1000.0, 3)
            self.son_durum["t_bat"] = round(tbatt_x10 / 10.0, 1)
            return True

        # 3. TAM TELEMETRİ (0x02, 44 bayt: >IBBHhhhhIhhhHHHHiiBB)
        if pkt_type == TYPE_TLM and len(payload) == 44:
            (
                uptime_s, mode, flags, vbus_mv, current_ma,
                tbatt_x10, tlora_x10, timu_x10, press_pa,
                ax_mg, ay_mg, az_mg,
                ldr0, ldr1, ldr2, ldr3,
                lat_e7, lon_e7, sats, seq,
            ) = struct.unpack(">IBBHhhhhIhhhHHHHiiBB", payload)

            d = self.son_durum
            d["pkt"] += 1
            d["seq"] = seq
            d["pkt_tip"] = "TLM"
            d["up_s"] = uptime_s
            d["mode"] = mode
            d["bayrak"] = flags

            d["v_bat"] = round(vbus_mv / 1000.0, 3)
            d["i_yuk"] = float(current_ma)
            d["guc_w"] = round(d["v_bat"] * max(0.0, d["i_yuk"]) / 1000.0, 3)

            d["t_bat"] = round(tbatt_x10 / 10.0, 1)
            d["t_lora"] = round(tlora_x10 / 10.0, 1)
            d["t_imu"] = round(timu_x10 / 10.0, 1)

            if 30000 <= press_pa <= 120000:
                d["p_pa"] = press_pa
                if d["ilk_basinc"] is None:
                    d["ilk_basinc"] = press_pa
                d["baro_alt"] = irtifa_hesapla_m(press_pa, d["ilk_basinc"])
                d["deniz_alt_asl"] = irtifa_hesapla_m(press_pa, DENIZ_SEVIYESI_BASINC_PA)

            d["ax"] = round(ax_mg / 1000.0, 3)
            d["ay"] = round(ay_mg / 1000.0, 3)
            d["az"] = round(az_mg / 1000.0, 3)
            d["toplam_g"] = round(math.sqrt(d["ax"] ** 2 + d["ay"] ** 2 + d["az"] ** 2), 2)
            d["egim_deg"] = int(math.degrees(math.atan2(math.sqrt(d["ax"] ** 2 + d["ay"] ** 2), max(0.01, abs(d["az"])))))

            d["ldr0"], d["ldr1"], d["ldr2"], d["ldr3"] = ldr0, ldr1, ldr2, ldr3
            d["gunes_aci"], d["gunes_yon"], d["gunes_parlaklik"] = gunes_yonu_ve_parlaklik_hesapla(ldr0, ldr1, ldr2, ldr3)

            gps_ok = bool(flags & (1 << 6))
            d["g_sat"] = sats
            lat = lat_e7 / 1e7
            lon = lon_e7 / 1e7
            gecerli, neden = self.gps_filtresi.dogrula(lat, lon, sats, gps_ok, uptime_s)
            if gecerli:
                d["g_fix"] = 1
                d["g_lat"] = round(lat, 6)
                d["g_lon"] = round(lon, 6)
            else:
                if not gps_ok or sats < 4:
                    d["g_fix"] = 0
                if "Sıçrama" in neden or "Sınır" in neden:
                    self._log_yaz(f"[GPS FİLTRE] seq={seq} {neden} ({lat:.5f}, {lon:.5f})", "err")
            return True

        return False

    # =========================================================================
    # UPLINK KOMUT GÖNDERİMİ (SENKRON RX PENCERESİ)
    # =========================================================================
    def _baro_sifirla(self):
        if self.son_durum["p_pa"] > 0:
            self.son_durum["ilk_basinc"] = self.son_durum["p_pa"]
            self.son_durum["baro_alt"] = 0.0
            self._log_yaz(f"[PC] Bağıl irtifa 0.0 m sıfırlandı (Ref: {self.son_durum['p_pa']} Pa).", "cmd")

    def _reset_komut_onayli(self):
        if messagebox.askyesno("Uydu Reset Onayı", "Uyduya CMD_RESET (0x04) göndermek istediğinize emin misiniz?"):
            self._uydu_komut_planla("RESET", bytes([CMD_RESET]))

    def _uydu_komut_planla(self, ad, payload):
        if not (self.bagli and self.ser and self.ser.is_open):
            messagebox.showwarning("Bağlantı Yok", "Önce Yer İstasyonu COM portuna bağlanın.")
            return

        # Paket yeni bittiyse (<150 ms) uydu listen() moduna otursun diye kisa bekle, yoksa hemen gonder
        gecen = time.time() - self.son_rx_zamani
        if gecen < 0.15:
            self.root.after(150, lambda a=ad, p=payload: self._uplink_gonder_simdi(a, p))
        else:
            self._uplink_gonder_simdi(ad, payload)

    def _uplink_gonder_simdi(self, ad, payload):
        if not (self.bagli and self.ser and self.ser.is_open):
            return
        try:
            cerceve = paket_olustur(TYPE_CMD, payload)
            hex_str = cerceve.hex()
            self.ser.write(f"TX {hex_str}\n".encode("ascii"))
            self.son_komut_zamani = time.time()
            self.son_komut_adi = ad
            self.son_durum["son_ack"] = f"GÖNDERİLDİ: {ad}"
            self.lbl_ack.configure(text=f"GÖNDERİLDİ: {ad} (ACK bekleniyor)", fg="#58a6ff")
            self._log_yaz(f"[UPLINK TX] {ad} -> {hex_str}", "cmd")
        except Exception as e:
            self._log_yaz(f"[UPLINK HATA] {e}", "err")

    def _haritayi_guncelle(self, lat_f, lon_f):
        self.son_lat, self.son_lon = lat_f, lon_f
        yatay_m = round(haversine_mesafe_m(self.ev_lat, self.ev_lon, lat_f, lon_f), 1)
        self.son_durum["yatay_menzil_m"] = yatay_m
        self.lbl_menzil.configure(text=f"MENZİL: {yatay_m:.1f} m ({yatay_m / 1000.0:.2f} km)")

        if HARITA_MODULU_VAR:
            etiket = f"SFN2 (AGL:{self.son_durum['baro_alt']:.1f}m | ASL:{self.son_durum['deniz_alt_asl']:.0f}m)"
            if self.uydu_marker is None:
                self.uydu_marker = self.map_widget.set_marker(lat_f, lon_f, text=etiket)
            else:
                self.uydu_marker.set_position(lat_f, lon_f)
                self.uydu_marker.set_text(etiket)

            if not self.rota_noktalari or haversine_mesafe_m(self.rota_noktalari[-1][0], self.rota_noktalari[-1][1], lat_f, lon_f) >= 2.0:
                self.rota_noktalari.append((lat_f, lon_f))
                if len(self.rota_noktalari) >= 2:
                    if self.rota_cizgisi is None:
                        self.rota_cizgisi = self.map_widget.set_path(self.rota_noktalari, color="#58a6ff", width=3)
                    else:
                        self.rota_cizgisi.set_position_list(self.rota_noktalari)

    # =========================================================================
    # SD KART (tlm.csv) & LOG DOSYASI OKUMA + HARİTA ÇİZİMİ
    # =========================================================================
    def _analiz_dosyasi_ac(self):
        yol = filedialog.askopenfilename(
            title="Uydu tlm.csv veya Yer İstasyonu CSV Seçin",
            filetypes=[("CSV / Log Dosyaları", "*.csv *.txt *.log"), ("Tüm Dosyalar", "*.*")],
        )
        if yol:
            try:
                self._dosyayi_ayristir_ve_yukle(yol)
            except Exception as e:
                messagebox.showerror("Dosya Okuma Hatası", str(e))

    def _dosyayi_ayristir_ve_yukle(self, dosya_yolu):
        self.csv_dosya.flush()
        self.analiz_verileri.clear()
        self.analiz_sutunlari.clear()

        with open(dosya_yolu, "r", encoding="utf-8", errors="ignore") as f:
            satirlar = [s.strip() for s in f if s.strip()]
        if not satirlar:
            raise ValueError("Dosya boş!")

        ilk = satirlar[0]
        if ilk.startswith("PC_Saat,"):
            okuyucu = csv.DictReader(satirlar)
            self.analiz_sutunlari = list(okuyucu.fieldnames or [])
            self.analiz_verileri = [dict(r) for r in okuyucu]
        elif ilk.startswith("uptime,"):
            # Doğrudan uydunun /sd/tlm.csv formatı!
            okuyucu = csv.DictReader(satirlar)
            self.analiz_sutunlari = [
                "Uptime_s", "Mod", "V_Bat_V", "I_Yuk_mA", "Guc_W",
                "T_Batarya_C", "T_LoRa_C", "T_IMU_C",
                "Basinc_Pa", "Bagil_Irtifa_AGL_m", "Deniz_Seviyesi_Irtifa_ASL_m",
                "AX_g", "AY_g", "AZ_g", "Toplam_G",
                "LDR0_pX_mV", "LDR1_nX_mV", "LDR2_pY_mV", "LDR3_nY_mV",
                "GPS_Lat", "GPS_Lon", "GPS_Uydu",
            ]
            ref_pa = None
            for r in okuyucu:
                p_pa = guvenli_float(r.get("press_pa"), 0.0)
                if ref_pa is None and p_pa and p_pa > 30000:
                    ref_pa = p_pa
                v_v = round((guvenli_float(r.get("vbus_mv"), 0.0) or 0.0) / 1000.0, 3)
                i_ma = guvenli_float(r.get("current_ma"), 0.0) or 0.0
                ax = round((guvenli_float(r.get("ax"), 0.0) or 0.0) / 1000.0, 3)
                ay = round((guvenli_float(r.get("ay"), 0.0) or 0.0) / 1000.0, 3)
                az = round((guvenli_float(r.get("az"), 0.0) or 0.0) / 1000.0, 3)
                self.analiz_verileri.append({
                    "Uptime_s": r.get("uptime", "0"),
                    "Mod": r.get("mode", "1"),
                    "V_Bat_V": v_v,
                    "I_Yuk_mA": i_ma,
                    "Guc_W": round(v_v * max(0.0, i_ma) / 1000.0, 3),
                    "T_Batarya_C": r.get("tbatt", "0"),
                    "T_LoRa_C": r.get("tlora", "0"),
                    "T_IMU_C": r.get("timu", "0"),
                    "Basinc_Pa": p_pa,
                    "Bagil_Irtifa_AGL_m": irtifa_hesapla_m(p_pa, ref_pa) if ref_pa else 0.0,
                    "Deniz_Seviyesi_Irtifa_ASL_m": irtifa_hesapla_m(p_pa, DENIZ_SEVIYESI_BASINC_PA) if p_pa > 30000 else 0.0,
                    "AX_g": ax, "AY_g": ay, "AZ_g": az,
                    "Toplam_G": round(math.sqrt(ax ** 2 + ay ** 2 + az ** 2), 2),
                    "LDR0_pX_mV": r.get("ldr0", "0"),
                    "LDR1_nX_mV": r.get("ldr1", "0"),
                    "LDR2_pY_mV": r.get("ldr2", "0"),
                    "LDR3_nY_mV": r.get("ldr3", "0"),
                    "GPS_Lat": r.get("lat", ""),
                    "GPS_Lon": r.get("lon", ""),
                    "GPS_Uydu": r.get("sats", "0"),
                })
        else:
            raise ValueError("Desteklenmeyen dosya başlığı (PC_Saat,... veya uptime,... bekleniyor).")

        if not self.analiz_verileri:
            raise ValueError("Geçerli satır bulunamadı!")

        self.lbl_analiz_dosya.configure(text=f"Yüklendi: {os.path.basename(dosya_yolu)} ({len(self.analiz_verileri)} kayıt)", fg="#3fb950")
        self.cmb_x["values"] = self.analiz_sutunlari
        self.cmb_y1["values"] = self.analiz_sutunlari
        self.cmb_y2["values"] = ["(Yok)"] + self.analiz_sutunlari

        self.cmb_x.set("Uptime_s" if "Uptime_s" in self.analiz_sutunlari else self.analiz_sutunlari[0])
        self.cmb_y1.set("V_Bat_V" if "V_Bat_V" in self.analiz_sutunlari else self.analiz_sutunlari[1])
        self.cmb_y2.set("I_Yuk_mA" if "I_Yuk_mA" in self.analiz_sutunlari else "(Yok)")

        self._analiz_istatistik_ve_harita()
        self._analiz_tablosunu_doldur()
        self._ozel_analiz_grafigi_ciz()

    def _analiz_istatistik_ve_harita(self):
        v = self.analiz_verileri
        uptimes = [guvenli_float(d.get("Uptime_s")) for d in v if guvenli_float(d.get("Uptime_s")) is not None]
        sure = (max(uptimes) - min(uptimes)) if len(uptimes) >= 2 else 0
        agls = [guvenli_float(d.get("Bagil_Irtifa_AGL_m")) for d in v if guvenli_float(d.get("Bagil_Irtifa_AGL_m")) is not None]
        asls = [guvenli_float(d.get("Deniz_Seviyesi_Irtifa_ASL_m")) for d in v if guvenli_float(d.get("Deniz_Seviyesi_Irtifa_ASL_m")) is not None]
        gs = [guvenli_float(d.get("Toplam_G")) for d in v if guvenli_float(d.get("Toplam_G")) is not None]
        vs = [guvenli_float(d.get("V_Bat_V")) for d in v if guvenli_float(d.get("V_Bat_V")) is not None and guvenli_float(d.get("V_Bat_V")) > 0]
        tlora = [guvenli_float(d.get("T_LoRa_C")) for d in v if guvenli_float(d.get("T_LoRa_C")) is not None]
        tbat = [guvenli_float(d.get("T_Batarya_C")) for d in v if guvenli_float(d.get("T_Batarya_C")) is not None]

        # Analiz GPS filtresi ve harita çizimi
        f_gps = GpsFiltresi()
        rota = []
        for idx, d in enumerate(v):
            lat = guvenli_float(d.get("GPS_Lat"))
            lon = guvenli_float(d.get("GPS_Lon"))
            sats = int(guvenli_float(d.get("GPS_Uydu"), 0) or 0)
            t_sn = guvenli_float(d.get("Uptime_s"), idx) or idx
            ok, _ = f_gps.dogrula(lat, lon, sats, sats >= 4, t_sn)
            if ok:
                rota.append((lat, lon))

        self.ist_kartlar["ist_paket"].configure(text=f"{len(v)} Kayıt (Δt: {sure:.0f}s)")
        self.ist_kartlar["ist_irtifa"].configure(text=f"AGL:{max(agls) if agls else 0:.1f}m | ASL:{max(asls) if asls else 0:.0f}m")
        self.ist_kartlar["ist_ivme"].configure(text=f"{max(gs) if gs else 0:.2f} G")
        self.ist_kartlar["ist_pil"].configure(text=f"{min(vs) if vs else 0:.2f}V / {max(vs) if vs else 0:.2f}V")
        self.ist_kartlar["ist_sicaklik"].configure(text=f"LoRa:{max(tlora) if tlora else 0:.1f}°C | Pil:{max(tbat) if tbat else 0:.1f}°C")
        self.ist_kartlar["ist_gps"].configure(text=f"{len(rota)} Nokta ({f_gps.elenen_sayisi} glitch elendi)")

        if HARITA_MODULU_VAR:
            if self.analiz_rota_cizgisi:
                self.analiz_rota_cizgisi.delete()
                self.analiz_rota_cizgisi = None
            for m in self.analiz_markerlar:
                m.delete()
            self.analiz_markerlar.clear()

            if rota:
                self.analiz_map.set_position(rota[0][0], rota[0][1])
                self.analiz_map.set_zoom(15)
                self.analiz_markerlar.append(self.analiz_map.set_marker(rota[0][0], rota[0][1], text="BAŞLANGIÇ"))
                if len(rota) >= 2:
                    self.analiz_markerlar.append(self.analiz_map.set_marker(rota[-1][0], rota[-1][1], text="BİTİŞ"))
                    self.analiz_rota_cizgisi = self.analiz_map.set_path(rota, color="#3fb950", width=3)

    def _ozel_analiz_grafigi_ciz(self):
        if not GRAFIK_MODULU_VAR or not self.analiz_verileri:
            return
        x_s, y1_s, y2_s = self.cmb_x.get(), self.cmb_y1.get(), self.cmb_y2.get()
        self.fig_analiz.clf()
        ax1 = self.fig_analiz.add_subplot(111)
        xs, y1s, y2s = [], [], []
        for idx, d in enumerate(self.analiz_verileri):
            xv, y1v = guvenli_float(d.get(x_s), idx), guvenli_float(d.get(y1_s))
            if xv is not None and y1v is not None:
                xs.append(xv)
                y1s.append(y1v)
                if y2_s != "(Yok)":
                    y2s.append(guvenli_float(d.get(y2_s), 0.0))
        self._grafik_stili_uygula(ax1, f"{y1_s} vs {x_s}", x_s, y1_s)
        ax1.plot(xs, y1s, color="#58a6ff", linewidth=1.8, label=y1_s)
        ax1.legend(loc="upper left", facecolor="#0d1117", edgecolor="#30363d", labelcolor="#c9d1d9")
        if y2_s != "(Yok)" and y2s:
            ax2 = ax1.twinx()
            ax2.plot(xs, y2s, color="#f0883e", linewidth=1.5, linestyle="--", label=y2_s)
            ax2.set_ylabel(y2_s, color="#f0883e", fontsize=9)
            ax2.tick_params(colors="#f0883e", labelsize=8)
            ax2.legend(loc="upper right", facecolor="#0d1117", edgecolor="#30363d", labelcolor="#c9d1d9")
        self.canvas_analiz.draw_idle()

    def _analiz_tablosunu_doldur(self):
        self.tree_analiz.delete(*self.tree_analiz.get_children())
        self.tree_analiz["columns"] = self.analiz_sutunlari
        for col in self.analiz_sutunlari:
            self.tree_analiz.heading(col, text=col)
            self.tree_analiz.column(col, width=95, anchor=tk.CENTER)
        for satir in self.analiz_verileri[:2000]:
            self.tree_analiz.insert("", tk.END, values=[satir.get(c, "") for c in self.analiz_sutunlari])

    def _analiz_csv_disa_aktar(self):
        if not self.analiz_verileri:
            messagebox.showwarning("Uyarı", "Önce bir dosya yükleyin!")
            return
        yol = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV Dosyası", "*.csv")])
        if yol:
            with open(yol, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=self.analiz_sutunlari)
                w.writeheader()
                w.writerows(self.analiz_verileri)
            messagebox.showinfo("Kaydedildi", yol)

    # =========================================================================
    # SERİ HABERLEŞME DÖNGÜSÜ
    # =========================================================================
    def _rozet_olustur(self, ebeveyn, metin, renk):
        lbl = tk.Label(ebeveyn, text=metin, font=("Consolas", 9, "bold"), fg=renk, bg="#0d1117", padx=10, pady=4)
        lbl.pack(side=tk.RIGHT, padx=4)
        return lbl

    def _log_yaz(self, metin, etiket="sys"):
        saat = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.txt_log.insert(tk.END, f"[{saat}] {metin}\n", etiket)
        if int(self.txt_log.index("end-1c").split(".")[0]) > 450:
            self.txt_log.delete("1.0", "60.0")
        self.txt_log.see(tk.END)

    def _portlari_yenile(self):
        portlar = [p.device for p in serial.tools.list_ports.comports()]
        self.port_combo["values"] = portlar
        if portlar:
            self.port_combo.current(0)

    def _baglanti_degistir(self):
        if self.bagli:
            self.bagli = False
            if self.ser:
                try:
                    self.ser.close()
                except Exception:
                    pass
            self.baglan_btn.configure(text="BAĞLAN", bg="#238636")
            self.lbl_baglanti.configure(text="DURUM: BAĞLI DEĞİL", fg="#f85149")
            self._log_yaz("Bağlantı kesildi.", "err")
        else:
            port = self.port_combo.get()
            if not port:
                messagebox.showwarning("Uyarı", "COM portu seçin!")
                return
            try:
                self.ser = serial.Serial(port, 115200, timeout=0.1)
                self.bagli = True
                self.baglan_btn.configure(text="KES", bg="#da3633")
                self.lbl_baglanti.configure(text=f"DURUM: BAĞLI ({port})", fg="#3fb950")
                self._log_yaz(f"{port} portuna bağlanıldı (v4.4 Birebir Protokol).", "sys")
                threading.Thread(target=self._seri_okuma_dongusu, daemon=True).start()
            except Exception as e:
                messagebox.showerror("Port Hatası", f"{e}\n\nİpucu: Thonny bu portu açık tutuyorsa kapatın.")

    def _seri_okuma_dongusu(self):
        while self.bagli and self.ser and self.ser.is_open:
            try:
                satir = self.ser.readline()
                if satir:
                    metin = satir.decode("utf-8", "ignore").strip()
                    if metin:
                        self.veri_kuyrugu.put(metin)
            except Exception:
                break

    def _uyduya_odakla(self):
        if HARITA_MODULU_VAR:
            if self.son_lat and self.son_lon:
                self.map_widget.set_position(self.son_lat, self.son_lon)
            else:
                self.map_widget.set_position(self.ev_lat, self.ev_lon)

    def _ev_konumu_ayarla(self):
        if HARITA_MODULU_VAR:
            pos = self.map_widget.get_position()
            self.ev_lat, self.ev_lon = pos[0], pos[1]
            if self.ev_marker:
                self.ev_marker.delete()
            self.ev_marker = self.map_widget.set_marker(self.ev_lat, self.ev_lon, text="YER İSTASYONU")
            self._log_yaz(f"Yer İstasyonu güncellendi: {self.ev_lat:.5f}, {self.ev_lon:.5f}", "sys")

    def _canli_rotayi_temizle(self):
        self.rota_noktalari.clear()
        self.gps_filtresi.sifirla()
        if HARITA_MODULU_VAR and self.rota_cizgisi:
            self.rota_cizgisi.delete()
            self.rota_cizgisi = None

    def _kuyrugu_isle(self):
        guncellendi = False
        while not self.veri_kuyrugu.empty():
            satir = self.veri_kuyrugu.get().strip()

            if satir.startswith("CRCERR"):
                self.crc_hata_sayisi += 1
                self._log_yaz(f"[LoRa CRC HATA #{self.crc_hata_sayisi}] {satir}", "err")
                continue

            if satir.startswith("TXOK") or satir.startswith("TXERR"):
                self._log_yaz(f"[YER İSTASYONU] {satir}", "cmd" if satir.startswith("TXOK") else "err")
                continue

            # Format: "RX <hex> <rssi> <snr>" veya icinde aa55 hex bulunan satir
            eslesme = re.search(r"(aa55[0-9a-fA-F]+)", satir, re.IGNORECASE)
            if eslesme:
                hex_str = eslesme.group(1)
                kalan = satir[eslesme.end():].replace("|", " ").strip().split()
                rssi = int(float(kalan[0])) if len(kalan) >= 1 and guvenli_float(kalan[0]) is not None else self.son_durum["rssi"]
                snr = float(kalan[1]) if len(kalan) >= 2 and guvenli_float(kalan[1]) is not None else self.son_durum["snr"]

                if self._binary_hex_coz(hex_str, rssi, snr):
                    # Uydu yayini yeni bitirdi ve listen() moduna gecti -> 150 ms sonra bekleyen komutu atesle
                    if self.bekleyen_komut is not None:
                        ad, payload = self.bekleyen_komut
                        self.bekleyen_komut = None
                        self.root.after(150, lambda a=ad, p=payload: self._uplink_gonder_simdi(a, p))

                    self._arayuzu_guncelle(ham_hex=hex_str)
                    guncellendi = True
            else:
                self._log_yaz(satir, "sys")

        if guncellendi and self.notebook.index(self.notebook.select()) == 1:
            self._canli_grafikleri_guncelle()

        self.root.after(30, self._kuyrugu_isle)

    def _arayuzu_guncelle(self, ham_hex=""):
        d = self.son_durum
        rssi, snr = d["rssi"], d["snr"]
        self.lbl_rssi.configure(
            text=f"RSSI: {rssi} dBm | SNR: {snr:.1f} dB",
            fg="#3fb950" if rssi > -95 else "#d29922" if rssi > -112 else "#f85149",
        )

        yuzde, pil_str, sure_str = pil_yuzdesi_ve_sure_hesapla(d["v_bat"], d["i_yuk"])
        d["pil_yuzde_int"], d["pil_durum_str"], d["kalan_sure_str"] = yuzde, pil_str, sure_str

        self.kartlar["paket_sure"].configure(text=f"#{d['pkt']} [seq:{d['seq']} {d['pkt_tip']}] | Up: {d['up_s']}s")
        self.kartlar["pil_yuzde"].configure(text=pil_str)
        self.kartlar["pil_sure"].configure(text=sure_str)
        self.kartlar["guc"].configure(text=f"{d['v_bat']:.3f} V  |  {d['i_yuk']:.1f} mA ({d['guc_w']:.3f} W)")
        self.kartlar["t_ds"].configure(text=f"Pil: {d['t_bat']:.1f} °C  |  LoRa: {d['t_lora']:.1f} °C")
        self.kartlar["t_imu"].configure(text=f"MPU6050: {d['t_imu']:.1f} °C")
        self.kartlar["baro"].configure(text=f"{d['p_pa']} Pa  |  AGL: {d['baro_alt']:.2f} m")
        self.kartlar["deniz_irtifa"].configure(text=f"{d['deniz_alt_asl']:.1f} m (Deniz Seviyesi)")

        if d["g_fix"] and d["g_lat"] is not None and d["g_lon"] is not None:
            self.kartlar["gps_durum"].configure(text=f"3D KİLİT | {d['g_sat']} Uydu | Elenen: {self.gps_filtresi.elenen_sayisi}", fg="#3fb950")
            self.kartlar["gps_konum"].configure(text=f"{d['g_lat']:.6f}, {d['g_lon']:.6f}", fg="#3fb950")
            self._haritayi_guncelle(d["g_lat"], d["g_lon"])
        else:
            self.kartlar["gps_durum"].configure(text=f"Kilit Yok | Uydu: {d['g_sat']} | Elenen: {self.gps_filtresi.elenen_sayisi}", fg="#d29922")
            self.kartlar["gps_konum"].configure(text="Konum bekleniyor (sats >= 4)", fg="#8b949e")

        self.kartlar["gunes"].configure(text=f"{d['gunes_aci']}° {d['gunes_yon']} | %{d['gunes_parlaklik']}")
        self.kartlar["ldr_ham"].configure(text=f"+X:{d['ldr0']}  -X:{d['ldr1']}  +Y:{d['ldr2']}  -Y:{d['ldr3']} mV")
        self.kartlar["imu_a"].configure(text=f"X:{d['ax']:.2f}g  Y:{d['ay']:.2f}g  Z:{d['az']:.2f}g")
        self.kartlar["imu_g"].configure(text=f"Toplam: {d['toplam_g']:.2f} G  |  Eğim: {d['egim_deg']}°")
        mod_ad = "NOMINAL" if d["mode"] == MODE_NOMINAL else "SAFE"
        self.kartlar["flags_kart"].configure(text=f"{mod_ad} | {bayrak_metni(d['bayrak'])}", fg="#3fb950" if d["bayrak"] == 0xFF else "#d29922")
        self.kartlar["ack_kart"].configure(text=f"{d['son_ack']} | CRC:{self.crc_hata_sayisi} CSUM:{self.csum_hata_sayisi}")

        if d["pkt_tip"] == "TLM":
            self.canli_veri["zaman"].append(d["up_s"])
            self.canli_veri["baro_alt"].append(d["baro_alt"])
            self.canli_veri["deniz_alt_asl"].append(d["deniz_alt_asl"])
            self.canli_veri["p_pa"].append(d["p_pa"])
            self.canli_veri["v_bat"].append(d["v_bat"])
            self.canli_veri["i_yuk"].append(d["i_yuk"])
            self.canli_veri["t_bat"].append(d["t_bat"])
            self.canli_veri["t_lora"].append(d["t_lora"])
            self.canli_veri["t_imu"].append(d["t_imu"])
            self.canli_veri["ax"].append(d["ax"])
            self.canli_veri["ay"].append(d["ay"])
            self.canli_veri["az"].append(d["az"])
            for k in self.canli_veri:
                if len(self.canli_veri[k]) > self.max_canli_nokta:
                    self.canli_veri[k].pop(0)

            self._log_yaz(
                f"[TLM #{d['seq']:<3}] Up:{d['up_s']}s | {d['v_bat']:.3f}V {d['i_yuk']:.0f}mA | Pil:{d['t_bat']}°C LoRa:{d['t_lora']}°C | {d['p_pa']}Pa | LDR:{d['ldr0']},{d['ldr1']},{d['ldr2']},{d['ldr3']} | GPS:{d['g_sat']}sat | Flags:0x{d['bayrak']:02X}",
                "rx",
            )
        elif d["pkt_tip"] == "BEACON":
            self._log_yaz(
                f"[BCN #{d['seq']:<3}] Mod:{mod_ad} | {d['v_bat']:.3f}V | Pil:{d['t_bat']}°C | Flags:0x{d['bayrak']:02X} | RSSI:{rssi} dBm",
                "rx_fast",
            )

        ack_mi = d["pkt_tip"] in ("ACK", "NACK")
        self.csv_yazici.writerow([
            datetime.now().strftime("%H:%M:%S.%f")[:-3],
            rssi, snr, "" if ack_mi else d["pkt"], "" if ack_mi else d["seq"], d["pkt_tip"], d["up_s"],
            mod_ad, f"0x{d['bayrak']:02X}", d["v_bat"], d["i_yuk"], d["guc_w"], yuzde,
            d["t_bat"], d["t_lora"], d["t_imu"],
            d["p_pa"], d["baro_alt"], d["deniz_alt_asl"],
            d["ax"], d["ay"], d["az"], d["toplam_g"], d["egim_deg"],
            d["gunes_aci"], d["gunes_yon"], d["gunes_parlaklik"],
            d["ldr0"], d["ldr1"], d["ldr2"], d["ldr3"],
            d["g_fix"], d["g_sat"], d["g_lat"] or "", d["g_lon"] or "",
            d["yatay_menzil_m"], d["son_ack"], ham_hex,
        ])
        self.csv_dosya.flush()


if __name__ == "__main__":
    root = tk.Tk()
    app = YerIstasyonuUygulamasi(root)
    root.mainloop()
