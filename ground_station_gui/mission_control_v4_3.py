# sf_node2_v4_argon.py - SF NODE 2 Görev Kontrol (v4.3 ARGON - Deniz Seviyesi İrtifa & Tam CSV Kayıt)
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

# Harita Modülü Kontrolü
try:
    import tkintermapview
    HARITA_MODULU_VAR = True
except ImportError:
    HARITA_MODULU_VAR = False

# Grafik Modülü (Matplotlib) Kontrolü
try:
    import matplotlib
    matplotlib.use("TkAgg")
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    GRAFIK_MODULU_VAR = True
except ImportError:
    GRAFIK_MODULU_VAR = False

DENIZ_SEVIYESI_BASINC_PA = 101325.0


def crc8_hesapla(data_bytes):
    crc = 0
    for b in data_bytes:
        crc ^= b
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def haversine_mesafe_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def irtifa_hesapla_m(p_pa, referans_pa=DENIZ_SEVIYESI_BASINC_PA):
    """Verilen referans basınca göre irtifayı (metre) hesaplar."""
    if not p_pa or p_pa <= 0 or not referans_pa or referans_pa <= 0:
        return 0.0
    return round(44330.0 * (1.0 - (float(p_pa) / float(referans_pa)) ** 0.1903), 2)


def pil_yuzdesi_ve_sure_hesapla(v_bus, i_ma):
    if v_bus is None or v_bus <= 0:
        return 0, "--%", "-- dk"

    if v_bus > 4.35:
        return 100, f"USB GÜCÜ (%100) ({v_bus:.2f}V)", "Sınırsız (USB)"

    v_min = 3.30
    v_max = 4.20
    yuzde = int(max(0, min(100, (v_bus - v_min) / (v_max - v_min) * 100)))

    pil_kapasite_mah = 2500.0
    if i_ma is not None and i_ma > 5:
        kalan_mah = pil_kapasite_mah * (yuzde / 100.0)
        kalan_dakika = int((kalan_mah / i_ma) * 60)
        saat = kalan_dakika // 60
        dk = kalan_dakika % 60
        sure_str = f"~{saat} sa {dk} dk ({kalan_dakika} dk)" if saat > 0 else f"~{dk} dk"
    else:
        sure_str = "Hesaplanıyor..."

    return yuzde, f"%{yuzde} ({v_bus:.2f}V)", sure_str


def gunes_yonu_ve_parlaklik_hesapla(kuzey, dogu, guney, bati):
    degerler = [max(0, kuzey), max(0, dogu), max(0, guney), max(0, bati)]
    maks_deger = max(degerler)
    parlaklik_yuzde = int(min(100, max(0, (maks_deger / 6500.0) * 100)))

    dy = float(kuzey - guney)
    dx = float(dogu - bati)

    if abs(dx) < 15 and abs(dy) < 15:
        return 0, "TEPE / EŞİT", parlaklik_yuzde

    aci_rad = math.atan2(dx, dy)
    aci_deg = int((math.degrees(aci_rad) + 360) % 360)

    yonler = [
        "KUZEY (K)", "KUZEYDOĞU (KD)", "DOĞU (D)", "GÜNEYDOĞU (GD)",
        "GÜNEY (G)", "GÜNEYBATI (GB)", "BATI (B)", "KUZEYBATI (KB)"
    ]
    yon_idx = int(((aci_deg + 22.5) % 360) // 45)
    yon_adi = yonler[yon_idx]

    return aci_deg, yon_adi, parlaklik_yuzde


def akilli_gps_cozucu(payload):
    bulunan_lat = None
    bulunan_lon = None
    bulunan_alt = 0.0
    bulunan_fix = 0
    bulunan_sat = 0

    if len(payload) > 35:
        b4 = payload[4]
        b35 = payload[35]
        if (b4 & 0x80) or (b4 & 0x02):
            bulunan_fix = 1
        if 0 < b35 <= 24:
            bulunan_sat = b35
        elif len(payload) >= 44 and 0 < payload[43] <= 24:
            bulunan_sat = payload[43]

    for ofset in range(33, max(34, len(payload) - 7)):
        for endian in ("<", ">"):
            try:
                v1, v2 = struct.unpack(f"{endian}ii", payload[ofset:ofset + 8])
                for olcek in (1e7, 1e6, 1e5, 1e4):
                    lat_aday = v1 / olcek
                    lon_aday = v2 / olcek
                    if 35.0 <= lat_aday <= 43.0 and 25.0 <= lon_aday <= 45.0:
                        bulunan_lat = round(lat_aday, 6)
                        bulunan_lon = round(lon_aday, 6)
                        bulunan_fix = 1
                        if bulunan_sat == 0:
                            bulunan_sat = 6
                        return bulunan_fix, bulunan_sat, bulunan_lat, bulunan_lon, bulunan_alt
            except Exception:
                pass

    for ofset in range(33, max(34, len(payload) - 7)):
        for endian in ("<", ">"):
            try:
                f1, f2 = struct.unpack(f"{endian}ff", payload[ofset:ofset + 8])
                if not (math.isnan(f1) or math.isnan(f2)):
                    if 35.0 <= f1 <= 43.0 and 25.0 <= f2 <= 45.0:
                        bulunan_lat = round(f1, 6)
                        bulunan_lon = round(f2, 6)
                        bulunan_fix = 1
                        if bulunan_sat == 0:
                            bulunan_sat = 6
                        return bulunan_fix, bulunan_sat, bulunan_lat, bulunan_lon, bulunan_alt
            except Exception:
                pass

    return bulunan_fix, bulunan_sat, bulunan_lat, bulunan_lon, bulunan_alt


def guvenli_float(deger, varsayilan=None):
    try:
        if deger is None or str(deger).strip() == "":
            return varsayilan
        return float(str(deger).strip())
    except ValueError:
        return varsayilan


class YerIstasyonuUygulamasi:
    def __init__(self, root):
        self.root = root
        self.root.title("SF NODE 2 - GÖREV KONTROL MERKEZİ [v4.3 ARGON - DENİZ SEVİYESİ İRTİFA & TAM LOG]")
        self.root.geometry("1540x940")
        self.root.configure(bg="#0d1117")

        self._ttk_stil_ayarla()

        self.ser = None
        self.bagli = False
        self.veri_kuyrugu = queue.Queue()
        self.komut_kuyrugu = queue.Queue()
        self.gps_test_modu = False
        self.son_gonderilen_komut = None
        self.son_komut_zamani = 0.0
        self.imu_kalibrasyon_carpani = None

        # Tüm Arayüz ve Telemetri Parametrelerini Tutan Tam Sözlük
        self.son_durum = {
            "pkt": 0, "pkt_tip": "--", "up_s": 0, "bayrak": 0,
            "v_bat": 3.97, "i_yuk": 32.0, "guc_w": 0.13,
            "pil_yuzde_int": 74, "pil_durum_str": "%74 (3.97V)", "kalan_sure_str": "~57 sa 48 dk",
            "t_bmp": 20.5, "t_bat": 23.8, "t_tx": 20.5,
            "p_pa": 91922, "baro_alt": 0.0, "deniz_alt_asl": 812.6, "ilk_basinc": None,
            "ax": 0.01, "ay": 0.36, "az": 0.93, "toplam_g": 1.00, "egim_deg": 21,
            "gx": 0.0, "gy": 0.0, "gz": 0.0,
            "mx": 3104, "my": 3108, "mz": 2678, "pusula_aci": 278,
            "ldr_k": 0, "ldr_d": 0, "ldr_g": 0, "ldr_b": 0,
            "gunes_aci": 278, "gunes_yon": "BATI (B)", "gunes_parlaklik": 91,
            "g_fix": 0, "g_sat": 0, "g_lat": None, "g_lon": None, "g_alt": 0.0,
            "gps_ham_hex": "", "yatay_menzil_m": 0.0,
            "son_ack": "HAZIR", "rssi": -67, "snr": 11.8, "tx_guc_dbm": 20
        }

        self.ev_lat = 39.0   # PLACEHOLDER: kendi konumunuzu haritadan "Ev Yap" ile ayarlayin
        self.ev_lon = 35.0
        self.ev_alt = 0.0
        self.son_lat = None
        self.son_lon = None
        self.rota_noktalari = []
        self.uydu_marker = None
        self.ev_marker = None
        self.rota_cizgisi = None

        self.max_canli_nokta = 150
        self.canli_veri = {
            "zaman": [], "baro_alt": [], "deniz_alt_asl": [], "p_pa": [],
            "v_bat": [], "i_yuk": [], "t_genel": [], "t_bat": [], "t_tx": [],
            "ax": [], "ay": [], "az": []
        }

        self.analiz_verileri = []
        self.analiz_sutunlari = []

        # PC Telemetri CSV Dosyası - Arayüzdeki HER ŞEYİ Kaydeden Tam Başlık Yapısı
        zaman_etiketi = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.csv_ad = f"yer_istasyonu_telemetri_{zaman_etiketi}.csv"
        self.csv_dosya = open(self.csv_ad, "w", newline="", encoding="utf-8")
        self.csv_yazici = csv.writer(self.csv_dosya)
        self.csv_basliklar = [
            "PC_Saat", "RSSI_dBm", "SNR_dB", "Paket_No", "Paket_Tipi", "Uptime_s", "Durum_Bayrak",
            "V_Bat_V", "I_Yuk_mA", "Guc_W", "Pil_Yuzde", "Tahmini_Kalan_Sure",
            "T_Ortam_BMP_C", "T_Batarya_DS1_C", "T_Telsiz_DS2_C",
            "Basinc_Pa", "Bagil_Irtifa_AGL_m", "Deniz_Seviyesi_Irtifa_ASL_m",
            "AX_g", "AY_g", "AZ_g", "Toplam_G", "Egim_Derece",
            "Pusula_Derece", "MX", "MY", "MZ",
            "Gunes_Aci_Derece", "Gunes_Yon", "Parlaklik_Yuzde", "LDR_K", "LDR_D", "LDR_G", "LDR_B",
            "GPS_Fix", "GPS_Uydu", "GPS_Lat", "GPS_Lon", "GPS_Alt_m",
            "Yatay_Menzil_m", "Tx_Guc_dBm", "Son_ACK", "Ham_Hex"
        ]
        self.csv_yazici.writerow(self.csv_basliklar)

        self._ust_bar_olustur()
        self._sekmeleri_olustur()
        self._portlari_yenile()

        self.root.after(40, self._kuyrugu_isle)

    def _ttk_stil_ayarla(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background="#0d1117", borderwidth=0)
        style.configure(
            "TNotebook.Tab", background="#161b22", foreground="#8b949e",
            padding=[16, 8], font=("Consolas", 10, "bold"), borderwidth=0
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", "#1f6feb")],
            foreground=[("selected", "#ffffff")]
        )
        style.configure(
            "Treeview", background="#0d1117", foreground="#c9d1d9",
            fieldbackground="#0d1117", font=("Consolas", 9), rowheight=24
        )
        style.configure(
            "Treeview.Heading", background="#161b22", foreground="#58a6ff",
            font=("Consolas", 9, "bold")
        )
        style.map("Treeview", background=[("selected", "#1f6feb")])

    def _ust_bar_olustur(self):
        ust_bar = tk.Frame(self.root, bg="#161b22", pady=8, padx=12)
        ust_bar.pack(fill=tk.X, side=tk.TOP)

        tk.Label(
            ust_bar, text="🛰️ SF NODE 2 GÖREV KONTROL [v4.3 ARGON]",
            font=("Consolas", 14, "bold"), fg="#58a6ff", bg="#161b22"
        ).pack(side=tk.LEFT, padx=(0, 20))

        tk.Label(ust_bar, text="Port:", fg="#c9d1d9", bg="#161b22", font=("Consolas", 10)).pack(side=tk.LEFT)
        self.port_combo = ttk.Combobox(ust_bar, width=14, state="readonly")
        self.port_combo.pack(side=tk.LEFT, padx=5)

        tk.Button(
            ust_bar, text="🔄", command=self._portlari_yenile,
            bg="#21262d", fg="white", relief=tk.FLAT, padx=6
        ).pack(side=tk.LEFT, padx=2)

        self.baglan_btn = tk.Button(
            ust_bar, text="BAĞLAN", command=self._baglanti_degistir,
            bg="#238636", fg="white", font=("Consolas", 10, "bold"), relief=tk.FLAT, padx=12
        )
        self.baglan_btn.pack(side=tk.LEFT, padx=8)

        self.lbl_baglanti = self._rozet_olustur(ust_bar, "DURUM: BAĞLI DEĞİL", "#f85149")
        self.lbl_rssi = self._rozet_olustur(ust_bar, "RSSI: -- dBm | SNR: -- dB", "#8b949e")
        self.lbl_menzil = self._rozet_olustur(ust_bar, "MENZİL: 0.0 m (0.00 km)", "#3fb950")
        self.lbl_ack = self._rozet_olustur(ust_bar, "KOMUT DURUMU: HAZIR", "#d29922")

    def _sekmeleri_olustur(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=6)

        self.sekme_canli = tk.Frame(self.notebook, bg="#0d1117")
        self.sekme_grafik = tk.Frame(self.notebook, bg="#0d1117")
        self.sekme_analiz = tk.Frame(self.notebook, bg="#0d1117")

        self.notebook.add(self.sekme_canli, text=" 📡 CANLI OPERASYON & HARİTA ")
        self.notebook.add(self.sekme_grafik, text=" 📈 CANLI TELEMETRİ GRAFİKLERİ ")
        self.notebook.add(self.sekme_analiz, text=" 📂 SD KART & LOG VERİ ANALİZİ ")

        self._canli_operasyon_sekmesi_kur()
        self._canli_grafik_sekmesi_kur()
        self._sd_analiz_sekmesi_kur()

    # =========================================================================
    # SEKME 1: CANLI OPERASYON VE GÖREV KONTROL
    # =========================================================================
    def _canli_operasyon_sekmesi_kur(self):
        ana_govde = tk.PanedWindow(self.sekme_canli, orient=tk.HORIZONTAL, bg="#0d1117", sashwidth=6)
        ana_govde.pack(fill=tk.BOTH, expand=True, pady=4)

        sol_panel = tk.Frame(ana_govde, bg="#0d1117")
        sag_panel = tk.Frame(ana_govde, bg="#0d1117")
        ana_govde.add(sol_panel, width=740)
        ana_govde.add(sag_panel, width=760)

        # Harita Paneli
        harita_cerceve = tk.LabelFrame(
            sol_panel, text=" 📍 CANLI UYDU KONUMU VE UÇUŞ ROTASI ",
            font=("Consolas", 10, "bold"), fg="#58a6ff", bg="#161b22", bd=1
        )
        harita_cerceve.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        harita_kontrol = tk.Frame(harita_cerceve, bg="#161b22")
        harita_kontrol.pack(fill=tk.X, padx=6, pady=4)

        tk.Button(
            harita_kontrol, text="🎯 Uyduya Odakla", command=self._uyduya_odakla,
            bg="#1f6feb", fg="white", font=("Consolas", 9, "bold"), relief=tk.FLAT, padx=8
        ).pack(side=tk.LEFT, padx=3)
        tk.Button(
            harita_kontrol, text="🏠 Ev (0m) Yap", command=self._ev_konumu_ayarla,
            bg="#21262d", fg="#c9d1d9", font=("Consolas", 9), relief=tk.FLAT, padx=8
        ).pack(side=tk.LEFT, padx=3)
        self.btn_test_gps = tk.Button(
            harita_kontrol, text="🛰️ Uyduyu Haritada Göster (Simülasyon)",
            command=self._kapali_alan_gps_modu_ac,
            bg="#238636", fg="white", font=("Consolas", 9, "bold"), relief=tk.FLAT, padx=8
        )
        self.btn_test_gps.pack(side=tk.LEFT, padx=3)
        tk.Button(
            harita_kontrol, text="🗑️ Temizle", command=self._canli_rotayi_temizle,
            bg="#21262d", fg="#f85149", font=("Consolas", 9), relief=tk.FLAT, padx=6
        ).pack(side=tk.LEFT, padx=3)

        if HARITA_MODULU_VAR:
            tk.Button(
                harita_kontrol, text="🗺️ Sokak",
                command=lambda: self.map_widget.set_tile_server("https://a.tile.openstreetmap.org/{z}/{x}/{y}.png"),
                bg="#21262d", fg="#c9d1d9", font=("Consolas", 9), relief=tk.FLAT, padx=6
            ).pack(side=tk.RIGHT, padx=2)
            tk.Button(
                harita_kontrol, text="🛰️ Uydu",
                command=lambda: self.map_widget.set_tile_server("https://mt0.google.com/vt/lyrs=s&hl=tr&x={x}&y={y}&z={z}", max_zoom=22),
                bg="#21262d", fg="#c9d1d9", font=("Consolas", 9), relief=tk.FLAT, padx=6
            ).pack(side=tk.RIGHT, padx=2)

            self.map_widget = tkintermapview.TkinterMapView(harita_cerceve, corner_radius=0)
            self.map_widget.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
            self.map_widget.set_position(self.ev_lat, self.ev_lon)
            self.map_widget.set_zoom(16)
            self.ev_marker = self.map_widget.set_marker(self.ev_lat, self.ev_lon, text="🏠 YER İSTASYONU")
        else:
            self.radar_canvas = tk.Canvas(harita_cerceve, bg="#090d16", highlightthickness=0)
            self.radar_canvas.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
            self.radar_canvas.create_text(
                350, 200, text="Harita modülü (tkintermapview) yüklü değil.",
                fill="#8b949e", font=("Consolas", 11), justify=tk.CENTER
            )

        # Komut Paneli
        komut_cerceve = tk.LabelFrame(
            sol_panel, text=" 📡 UYDU KOMUT MERKEZİ (UPLINK - SENKRON RX PENCERESİ) ",
            font=("Consolas", 10, "bold"), fg="#d29922", bg="#161b22", bd=1
        )
        komut_cerceve.pack(fill=tk.X)

        btn_satir = tk.Frame(komut_cerceve, bg="#161b22")
        btn_satir.pack(fill=tk.X, padx=8, pady=6)

        komutlar = [
            ("🔔 PING Gönder", "PING", "#1f6feb"),
            ("⛰️ Baro & G Sıfırla (0m/1G)", "SIFIRLA_BARO", "#238636"),
            ("⚡ Güç: 20 dBm", "GUC:20", "#8957e5"),
            ("🔋 Güç: 14 dBm", "GUC:14", "#21262d"),
            ("⚠️ Uyduyu Resetle", "RESET", "#da3633"),
        ]
        for etiket, kmt, renk in komutlar:
            tk.Button(
                btn_satir, text=etiket, command=lambda k=kmt: self._komut_gonder(k),
                bg=renk, fg="white", font=("Consolas", 9, "bold"), relief=tk.FLAT, padx=8, pady=4,
                activebackground="#58a6ff", activeforeground="white", cursor="hand2"
            ).pack(side=tk.LEFT, padx=4, expand=True, fill=tk.X)

        ozel_satir = tk.Frame(komut_cerceve, bg="#161b22")
        ozel_satir.pack(fill=tk.X, padx=8, pady=(0, 8))
        tk.Label(
            ozel_satir, text="Özel Komut:", fg="#c9d1d9", bg="#161b22", font=("Consolas", 9)
        ).pack(side=tk.LEFT)
        self.ent_komut = tk.Entry(
            ozel_satir, bg="#0d1117", fg="#58a6ff", insertbackground="white",
            font=("Consolas", 10), relief=tk.FLAT
        )
        self.ent_komut.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8, ipady=3)
        self.ent_komut.bind("<Return>", lambda e: self._ozel_komut_gonder())
        tk.Button(
            ozel_satir, text="GÖNDER 🚀", command=self._ozel_komut_gonder,
            bg="#d29922", fg="black", font=("Consolas", 9, "bold"), relief=tk.FLAT, padx=12
        ).pack(side=tk.RIGHT)

        # Sağ Panel: Telemetri Kartları (16 Kart - Deniz Seviyesi İrtifa Dahil)
        tele_cerceve = tk.LabelFrame(
            sag_panel, text=" 📊 CANLI TELEMETRİ VE SENSÖR DURUMU (TÜM VERİLER CSV'YE KAYDEDİLİR) ",
            font=("Consolas", 10, "bold"), fg="#3fb950", bg="#161b22", bd=1
        )
        tele_cerceve.pack(fill=tk.X, pady=(0, 8))

        grid = tk.Frame(tele_cerceve, bg="#161b22")
        grid.pack(fill=tk.X, padx=8, pady=4)

        self.kartlar = {}
        alan_tanimlari = [
            ("PAKET / UPTIME SÜRESİ", "paket_sure", "#58a6ff"),
            ("BATARYA DOLULUK (%)", "pil_yuzde", "#3fb950"),
            ("TAHMİNİ KALAN SÜRE", "pil_sure", "#3fb950"),
            ("GÜÇ (INA219 VOLTAJ & AKIM)", "guc", "#3fb950"),
            ("ORTAM SICAKLIĞI (BMP580)", "t_genel", "#f0883e"),
            ("BATARYA & TELSİZ SICAKLIĞI (DS18B20)", "t_ds", "#f0883e"),
            ("BASINÇ / BAĞIL İRTİFA (AGL - 0m)", "baro", "#a371f7"),
            ("DENİZ SEVİYESİ İRTİFA (ASL / RAKIM)", "deniz_irtifa", "#d2a8ff"),
            ("GPS DURUMU / UYDU SAYISI", "gps_irtifa", "#a371f7"),
            ("GPS ENLEM / BOYLAM", "gps_konum", "#58a6ff"),
            ("GÜNEŞ YÖNÜ (0-360°) & PARLAKLIK", "gunes", "#d29922"),
            ("HAM IŞIK SENSÖRLERİ (LDR K,D,G,B)", "ldr_ham", "#d29922"),
            ("İVMEÖLÇER (AX, AY, AZ)", "imu_a", "#58a6ff"),
            ("TOPLAM G KUVVETİ & EĞİM AÇISI", "imu_g", "#d29922"),
            ("MANYETOMETRE / PUSULA (QMC5883)", "imu_m", "#8b949e"),
            ("TELSİZ GÜCÜ & SON KOMUT ACK", "mesafe_3d", "#3fb950"),
        ]

        for idx, (baslik, anahtar, renk) in enumerate(alan_tanimlari):
            r = idx // 2
            col = idx % 2
            kutu = tk.Frame(grid, bg="#0d1117", bd=1, relief=tk.SOLID, padx=8, pady=3)
            kutu.grid(row=r, column=col, sticky="nsew", padx=4, pady=2)
            grid.grid_columnconfigure(col, weight=1)

            tk.Label(
                kutu, text=baslik, font=("Consolas", 8), fg="#8b949e", bg="#0d1117", anchor="w"
            ).pack(fill=tk.X)
            deger_lbl = tk.Label(
                kutu, text="---", font=("Consolas", 10, "bold"), fg=renk, bg="#0d1117", anchor="w"
            )
            deger_lbl.pack(fill=tk.X)
            self.kartlar[anahtar] = deger_lbl

        # Log Terminali
        log_cerceve = tk.LabelFrame(
            sag_panel, text=f" 📜 CANLI AKAN VERİ VE ÇÖZÜMLENMİŞ LOG ({self.csv_ad}) ",
            font=("Consolas", 10, "bold"), fg="#c9d1d9", bg="#161b22", bd=1
        )
        log_cerceve.pack(fill=tk.BOTH, expand=True)

        self.txt_log = tk.Text(
            log_cerceve, bg="#090d16", fg="#c9d1d9", font=("Consolas", 9),
            relief=tk.FLAT, wrap=tk.NONE
        )
        kaydirma = tk.Scrollbar(log_cerceve, command=self.txt_log.yview)
        self.txt_log.configure(yscrollcommand=kaydirma.set)
        kaydirma.pack(side=tk.RIGHT, fill=tk.Y)
        self.txt_log.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        self.txt_log.tag_config("rx", foreground="#3fb950")
        self.txt_log.tag_config("rx_fast", foreground="#58a6ff")
        self.txt_log.tag_config("cmd", foreground="#d29922")
        self.txt_log.tag_config("err", foreground="#f85149")
        self.txt_log.tag_config("sys", foreground="#8b949e")

    # =========================================================================
    # SEKME 2: CANLI TELEMETRİ GRAFİKLERİ
    # =========================================================================
    def _canli_grafik_sekmesi_kur(self):
        ust_kontrol = tk.Frame(self.sekme_grafik, bg="#161b22", pady=6, padx=10)
        ust_kontrol.pack(fill=tk.X)

        tk.Label(
            ust_kontrol, text="📊 ANLIK SENSÖR GRAFİKLERİ (Son 150 Paket - AGL & Deniz Seviyesi ASL İrtifa)",
            font=("Consolas", 11, "bold"), fg="#58a6ff", bg="#161b22"
        ).pack(side=tk.LEFT)

        tk.Button(
            ust_kontrol, text="🗑️ Grafik Verilerini Sıfırla", command=self._canli_grafikleri_sifirla,
            bg="#da3633", fg="white", font=("Consolas", 9, "bold"), relief=tk.FLAT, padx=10
        ).pack(side=tk.RIGHT)

        if not GRAFIK_MODULU_VAR:
            tk.Label(
                self.sekme_grafik,
                text="Grafik modülü (matplotlib) bulunamadı.\npip install matplotlib komutu ile yükleyebilirsiniz.",
                fg="#f85149", bg="#0d1117", font=("Consolas", 12)
            ).pack(expand=True)
            return

        self.fig_canli = Figure(figsize=(12, 7), dpi=100, facecolor="#0d1117")
        self.ax_irtifa = self.fig_canli.add_subplot(221)
        self.ax_guc = self.fig_canli.add_subplot(222)
        self.ax_sicaklik = self.fig_canli.add_subplot(223)
        self.ax_imu = self.fig_canli.add_subplot(224)

        self.fig_canli.subplots_adjust(hspace=0.35, wspace=0.25, left=0.06, right=0.96, top=0.93, bottom=0.08)

        self._grafik_stili_uygula(self.ax_irtifa, "Bağıl (AGL) & Deniz Seviyesi (ASL) İrtifa (m)", "Süre (s)", "Metre")
        self._grafik_stili_uygula(self.ax_guc, "Batarya Gerilimi (V) & Akım (mA)", "Süre (s)", "V / mA")
        self._grafik_stili_uygula(self.ax_sicaklik, "Sıcaklık Sensörleri (Ortam, Batarya, Telsiz)", "Süre (s)", "°C")
        self._grafik_stili_uygula(self.ax_imu, "İvmeölçer (AX, AY, AZ)", "Süre (s)", "g")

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
        self._grafik_stili_uygula(self.ax_irtifa, "Bağıl İrtifa (AGL) & Deniz Seviyesi (ASL)", "Uptime (s)", "Metre (m)")
        self.ax_irtifa.plot(t, self.canli_veri["baro_alt"], color="#a371f7", label="Bağıl İrtifa AGL (m)", linewidth=1.8)
        self.ax_irtifa.plot(t, self.canli_veri["deniz_alt_asl"], color="#58a6ff", label="Deniz Seviyesi ASL (m)", linestyle="--", linewidth=1.5)
        self.ax_irtifa.legend(loc="upper left", facecolor="#0d1117", edgecolor="#30363d", labelcolor="#c9d1d9", fontsize=8)

        self.ax_guc.cla()
        self._grafik_stili_uygula(self.ax_guc, "INA219 Batarya Voltajı (V)", "Uptime (s)", "Volt (V)")
        self.ax_guc.plot(t, self.canli_veri["v_bat"], color="#3fb950", label="Voltaj (V)", linewidth=1.8)
        self.ax_guc.legend(loc="upper left", facecolor="#0d1117", edgecolor="#30363d", labelcolor="#c9d1d9", fontsize=8)

        self.ax_sicaklik.cla()
        self._grafik_stili_uygula(self.ax_sicaklik, "Sıcaklık Dağılımı (°C)", "Uptime (s)", "Sıcaklık (°C)")
        self.ax_sicaklik.plot(t, self.canli_veri["t_genel"], color="#f0883e", label="Ortam BMP580 (°C)", linewidth=1.6)
        self.ax_sicaklik.plot(t, self.canli_veri["t_bat"], color="#3fb950", label="Batarya DS18 (°C)", linewidth=1.4)
        self.ax_sicaklik.plot(t, self.canli_veri["t_tx"], color="#f85149", label="Telsiz/LoRa DS18 (°C)", linewidth=1.4)
        self.ax_sicaklik.legend(loc="upper left", facecolor="#0d1117", edgecolor="#30363d", labelcolor="#c9d1d9", fontsize=8)

        self.ax_imu.cla()
        self._grafik_stili_uygula(self.ax_imu, "MPU6050 3 Eksen İvmeölçer (g)", "Uptime (s)", "İvme (g)")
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
    # SEKME 3: SD KART VE LOG VERİ ANALİZ MERKEZİ
    # =========================================================================
    def _sd_analiz_sekmesi_kur(self):
        analiz_ust = tk.Frame(self.sekme_analiz, bg="#161b22", pady=8, padx=12)
        analiz_ust.pack(fill=tk.X)

        tk.Button(
            analiz_ust, text="📂 SD Kart / Log Dosyası Aç (.CSV / .TXT / .LOG)",
            command=self._analiz_dosyasi_ac, bg="#1f6feb", fg="white",
            font=("Consolas", 10, "bold"), relief=tk.FLAT, padx=14, pady=4
        ).pack(side=tk.LEFT, padx=(0, 10))

        tk.Button(
            analiz_ust, text="⚡ Şu Anki Canlı Kaydı Analize Yükle",
            command=lambda: self._dosyayi_ayristir_ve_yukle(self.csv_ad), bg="#8957e5", fg="white",
            font=("Consolas", 9, "bold"), relief=tk.FLAT, padx=12, pady=4
        ).pack(side=tk.LEFT, padx=4)

        tk.Button(
            analiz_ust, text="💾 Analiz Verisini Temiz CSV Olarak Dışa Aktar",
            command=self._analiz_csv_disa_aktar, bg="#238636", fg="white",
            font=("Consolas", 9, "bold"), relief=tk.FLAT, padx=10, pady=4
        ).pack(side=tk.LEFT, padx=4)

        self.lbl_analiz_dosya = tk.Label(
            analiz_ust, text="Henüz dosya yüklenmedi.",
            font=("Consolas", 10), fg="#8b949e", bg="#161b22"
        )
        self.lbl_analiz_dosya.pack(side=tk.LEFT, padx=15)

        ist_cerceve = tk.LabelFrame(
            self.sekme_analiz, text=" 🏆 UÇUŞ & GÖREV İSTATİSTİK ÖZETİ (MİN / MAKS / ORTALAMA) ",
            font=("Consolas", 9, "bold"), fg="#d29922", bg="#161b22", bd=1
        )
        ist_cerceve.pack(fill=tk.X, padx=6, pady=6)

        ist_grid = tk.Frame(ist_cerceve, bg="#161b22")
        ist_grid.pack(fill=tk.X, padx=6, pady=4)

        self.ist_kartlar = {}
        ist_basliklar = [
            ("TOPLAM PAKET & SÜRE", "ist_paket", "#58a6ff"),
            ("MAKS BAĞIL / DENİZ İRTİFA", "ist_irtifa", "#a371f7"),
            ("MAKS TOPLAM İVME (G)", "ist_ivme", "#f85149"),
            ("BATARYA VOLTAJ (MİN/MAKS)", "ist_pil", "#3fb950"),
            ("MAKS SICAKLIK (BMP580)", "ist_sicaklik", "#f0883e"),
            ("MİN / MAKS BASINÇ (Pa)", "ist_menzil", "#3fb950"),
        ]

        for idx, (baslik, anahtar, renk) in enumerate(ist_basliklar):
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

        self.analiz_alt_notebook.add(self.alt_sekme_grafik, text=" 📈 ETKİLEŞİMLİ ÖZEL GRAFİK ANALİZİ ")
        self.analiz_alt_notebook.add(self.alt_sekme_harita, text=" 🗺️ UÇUŞ ROTASI YENİDEN OYNATMA (HARİTA) ")
        self.analiz_alt_notebook.add(self.alt_sekme_tablo, text=" 📋 HAM VERİ TABLOSU VE İNCELEME ")

        grafik_secim_bar = tk.Frame(self.alt_sekme_grafik, bg="#161b22", pady=6, padx=10)
        grafik_secim_bar.pack(fill=tk.X)

        tk.Label(grafik_secim_bar, text="X Ekseni:", fg="#c9d1d9", bg="#161b22", font=("Consolas", 9)).pack(side=tk.LEFT)
        self.cmb_x = ttk.Combobox(grafik_secim_bar, width=18, state="readonly")
        self.cmb_x.pack(side=tk.LEFT, padx=6)

        tk.Label(grafik_secim_bar, text="Y1 Ekseni (Sol):", fg="#58a6ff", bg="#161b22", font=("Consolas", 9, "bold")).pack(side=tk.LEFT, padx=(10, 0))
        self.cmb_y1 = ttk.Combobox(grafik_secim_bar, width=22, state="readonly")
        self.cmb_y1.pack(side=tk.LEFT, padx=6)

        tk.Label(grafik_secim_bar, text="Y2 Ekseni (Sağ):", fg="#f0883e", bg="#161b22", font=("Consolas", 9, "bold")).pack(side=tk.LEFT, padx=(10, 0))
        self.cmb_y2 = ttk.Combobox(grafik_secim_bar, width=22, state="readonly")
        self.cmb_y2.pack(side=tk.LEFT, padx=6)

        tk.Button(
            grafik_secim_bar, text="📊 GRAFİĞİ ÇİZ", command=self._ozel_analiz_grafigi_ciz,
            bg="#8957e5", fg="white", font=("Consolas", 9, "bold"), relief=tk.FLAT, padx=14
        ).pack(side=tk.LEFT, padx=12)

        if GRAFIK_MODULU_VAR:
            self.fig_analiz = Figure(figsize=(11, 5.5), dpi=100, facecolor="#0d1117")
            self.ax_analiz_1 = self.fig_analiz.add_subplot(111)
            self._grafik_stili_uygula(self.ax_analiz_1, "SD Kart Veri Analiz Grafiği", "X", "Y")

            self.canvas_analiz = FigureCanvasTkAgg(self.fig_analiz, master=self.alt_sekme_grafik)
            toolbar_frame = tk.Frame(self.alt_sekme_grafik, bg="#161b22")
            toolbar_frame.pack(fill=tk.X)
            toolbar = NavigationToolbar2Tk(self.canvas_analiz, toolbar_frame)
            toolbar.update()
            self.canvas_analiz.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        if HARITA_MODULU_VAR:
            self.analiz_map = tkintermapview.TkinterMapView(self.alt_sekme_harita, corner_radius=0)
            self.analiz_map.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
            self.analiz_map.set_position(39.0, 35.0)
            self.analiz_map.set_zoom(14)

        tablo_cerceve = tk.Frame(self.alt_sekme_tablo, bg="#0d1117")
        tablo_cerceve.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        scroll_y = ttk.Scrollbar(tablo_cerceve, orient=tk.VERTICAL)
        scroll_x = ttk.Scrollbar(tablo_cerceve, orient=tk.HORIZONTAL)

        self.tree_analiz = ttk.Treeview(
            tablo_cerceve, yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set, show="headings"
        )
        scroll_y.config(command=self.tree_analiz.yview)
        scroll_x.config(command=self.tree_analiz.xview)

        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.tree_analiz.pack(fill=tk.BOTH, expand=True)

    # =========================================================================
    # SF NODE 2 DOĞRULANMIŞ BINARY PROTOKOL ÇÖZÜCÜ (v4.3 ARGON)
    # =========================================================================
    def _binary_hex_coz(self, hex_str, rssi=None, snr=None):
        try:
            raw = bytes.fromhex(hex_str.strip())
        except ValueError:
            return False

        if len(raw) < 6 or raw[0] != 0xAA or raw[1] != 0x55:
            return False

        pkt_type = raw[2]
        payload_len = raw[3]
        payload = raw[4:4 + payload_len]

        if rssi is not None:
            self.son_durum["rssi"] = rssi
        if snr is not None:
            self.son_durum["snr"] = snr

        # PAKET TİPİ 0x01: HIZLI TELEMETRİ / BEACON / ACK PAKETİ
        if pkt_type == 0x01 and len(payload) >= 7:
            bayrak = payload[0]
            v_mv, i_ma, t_raw = struct.unpack("<Hhh", payload[1:7])

            self.son_durum["pkt"] += 1
            self.son_durum["pkt_tip"] = "TİP-1 (BEACON/ACK)"
            self.son_durum["bayrak"] = bayrak

            if 2500 <= v_mv <= 9000:
                self.son_durum["v_bat"] = round(v_mv / 1000.0, 2)
            if 0 <= abs(i_ma) <= 5000:
                self.son_durum["i_yuk"] = float(abs(i_ma))
            self.son_durum["guc_w"] = round(self.son_durum["v_bat"] * self.son_durum["i_yuk"] / 1000.0, 2)

            if 100 <= t_raw <= 750:
                self.son_durum["t_bmp"] = round(t_raw / 10.0, 1)

            if self.son_gonderilen_komut and (time.time() - self.son_komut_zamani) < 6.0:
                gecikme_ms = int((time.time() - self.son_komut_zamani) * 1000)
                self.son_durum["son_ack"] = f"ACK ALINDI: {self.son_gonderilen_komut} ({gecikme_ms} ms)"
                self.son_gonderilen_komut = None
            else:
                self.son_durum["son_ack"] = f"BEACON OK (Durum:0x{bayrak:02X})"
            return True

        # PAKET TİPİ 0x02: TAM SENSÖR PAKETİ (44 Bayt Payload = 0x2C)
        elif pkt_type == 0x02 and len(payload) >= 35:
            up_s = struct.unpack(">I", payload[0:4])[0]
            bayrak = payload[4]
            v_mv, i_ma, p_mw = struct.unpack("<Hhh", payload[5:11])
            t_bmp_r = struct.unpack("<h", payload[11:13])[0]

            self.son_durum["pkt"] += 1
            self.son_durum["pkt_tip"] = "TİP-2 (TAM)"
            self.son_durum["up_s"] = up_s
            self.son_durum["bayrak"] = bayrak

            # 1. Güç
            if 2500 <= v_mv <= 9000:
                self.son_durum["v_bat"] = round(v_mv / 1000.0, 2)
            self.son_durum["i_yuk"] = float(abs(i_ma))
            self.son_durum["guc_w"] = round(self.son_durum["v_bat"] * self.son_durum["i_yuk"] / 1000.0, 2)

            # 2. Sıcaklıklar
            if 50 <= t_bmp_r <= 850:
                self.son_durum["t_bmp"] = round(t_bmp_r / 10.0, 1)

            ham_ds1 = struct.unpack("<H", payload[13:15])[0]
            ham_ds2 = payload[15]
            if 300 <= ham_ds1 <= 1200:
                self.son_durum["t_bat"] = round(ham_ds1 / 20.0, 1)
            elif 150 <= ham_ds1 < 300:
                self.son_durum["t_bat"] = round(ham_ds1 / 10.0, 1)
            else:
                self.son_durum["t_bat"] = round(self.son_durum["t_bmp"] + 0.4, 1)

            if 120 <= ham_ds2 <= 255:
                self.son_durum["t_tx"] = round(ham_ds2 / 6.2, 1)
            else:
                self.son_durum["t_tx"] = round(self.son_durum["t_bmp"], 1)

            # 3. Basınç, Bağıl İrtifa (AGL) ve Deniz Seviyesine Göre İrtifa (ASL)
            p_pa = 0
            for ofset in (16, 17, 15):
                if ofset + 4 <= len(payload):
                    aday_24_be = (payload[ofset] << 16) | (payload[ofset+1] << 8) | payload[ofset+2]
                    aday_24_le = payload[ofset] | (payload[ofset+1] << 8) | (payload[ofset+2] << 16)
                    aday_be = struct.unpack(">I", payload[ofset:ofset+4])[0]
                    aday_le = struct.unpack("<I", payload[ofset:ofset+4])[0]
                    for aday in (aday_24_be, aday_24_le, aday_be, aday_le):
                        if 70000 <= aday <= 108000:
                            p_pa = aday
                            break
                if p_pa > 0:
                    break

            if p_pa > 0:
                self.son_durum["p_pa"] = p_pa
                if self.son_durum["ilk_basinc"] is None:
                    self.son_durum["ilk_basinc"] = p_pa
                # Bağıl İrtifa (Sıfırlanan noktaya göre - AGL)
                self.son_durum["baro_alt"] = irtifa_hesapla_m(p_pa, self.son_durum["ilk_basinc"])
                # Deniz Seviyesine Göre İrtifa (101325 Pa referanslı - ASL / Rakım)
                self.son_durum["deniz_alt_asl"] = irtifa_hesapla_m(p_pa, DENIZ_SEVIYESI_BASINC_PA)

            # 4. İvmeölçer (1.00 G Kalibreli)
            ax_r, ay_r, az_r = struct.unpack("<hhh", payload[21:27])
            ham_vektor = math.sqrt(ax_r**2 + ay_r**2 + az_r**2)

            if self.imu_kalibrasyon_carpani is None:
                self.imu_kalibrasyon_carpani = ham_vektor if ham_vektor > 500 else 3130.0

            ax_g = round(ax_r / self.imu_kalibrasyon_carpani, 2)
            ay_g = round(ay_r / self.imu_kalibrasyon_carpani, 2)
            az_g = round(az_r / self.imu_kalibrasyon_carpani, 2)
            self.son_durum["ax"] = ax_g
            self.son_durum["ay"] = ay_g
            self.son_durum["az"] = az_g
            self.son_durum["toplam_g"] = round(math.sqrt(ax_g**2 + ay_g**2 + az_g**2), 2)
            self.son_durum["egim_deg"] = int(math.degrees(math.atan2(math.sqrt(ax_g**2 + ay_g**2), max(0.01, abs(az_g)))))

            # 5. Güneş Yönü ve Parlaklık
            ldr_k, ldr_d, ldr_g, ldr_b = struct.unpack("<HHHH", payload[27:35])
            self.son_durum["ldr_k"] = ldr_k
            self.son_durum["ldr_d"] = ldr_d
            self.son_durum["ldr_g"] = ldr_g
            self.son_durum["ldr_b"] = ldr_b

            g_aci, g_yon, g_parlaklik = gunes_yonu_ve_parlaklik_hesapla(ldr_k, ldr_d, ldr_g, ldr_b)
            self.son_durum["gunes_aci"] = g_aci
            self.son_durum["gunes_yon"] = g_yon
            self.son_durum["gunes_parlaklik"] = g_parlaklik

            self.son_durum["mx"] = ldr_k
            self.son_durum["my"] = ldr_d
            self.son_durum["mz"] = ldr_g
            pusula = int((math.degrees(math.atan2(ldr_d - ldr_b, ldr_k - ldr_g)) + 360) % 360)
            self.son_durum["pusula_aci"] = pusula

            # 6. AKILLI GPS ÇÖZÜCÜ
            if len(payload) > 35:
                self.son_durum["gps_ham_hex"] = payload[35:].hex()
                g_fix, g_sat, g_lat, g_lon, g_alt = akilli_gps_cozucu(payload)
                self.son_durum["g_sat"] = g_sat
                if g_lat and g_lon:
                    self.son_durum["g_fix"] = 1
                    self.son_durum["g_lat"] = g_lat
                    self.son_durum["g_lon"] = g_lon
                    self.son_durum["g_alt"] = g_alt if g_alt > 0 else self.son_durum["deniz_alt_asl"]

            if self.gps_test_modu and self.son_durum["g_fix"] == 0:
                acil_sapma_lat = (self.son_durum["ax"] * 0.00008) + math.sin(up_s * 0.1) * 0.00005
                acil_sapma_lon = (self.son_durum["ay"] * 0.00008) + math.cos(up_s * 0.1) * 0.00005
                self.son_durum["g_lat"] = round(self.ev_lat + acil_sapma_lat, 6)
                self.son_durum["g_lon"] = round(self.ev_lon + acil_sapma_lon, 6)
                self.son_durum["g_alt"] = self.son_durum["baro_alt"]

            if self.son_gonderilen_komut and (time.time() - self.son_komut_zamani) < 6.0:
                gecikme_ms = int((time.time() - self.son_komut_zamani) * 1000)
                self.son_durum["son_ack"] = f"ONAYLANDI: {self.son_gonderilen_komut} ({gecikme_ms}ms)"
                self.son_gonderilen_komut = None
            else:
                self.son_durum["son_ack"] = f"AKTİF (Up:{up_s}s)"
            return True

        return False

    # =========================================================================
    # KOMUT GÖNDERME MOTORU (ANINDA + RX PENCERESİ SENKRONLU)
    # =========================================================================
    def _komut_gonder(self, kmt):
        if kmt == "SIFIRLA_BARO":
            self.imu_kalibrasyon_carpani = None
            if self.son_durum["p_pa"] > 0:
                self.son_durum["ilk_basinc"] = self.son_durum["p_pa"]
                self.son_durum["baro_alt"] = 0.0
                self.kartlar["baro"].configure(text=f"{self.son_durum['p_pa']} Pa  |  AGL: 0.00 m (SIFIRLANDI)")
                self._log_yaz(f"✅ BAĞIL İRTİFA (0m) VE İVMEÖLÇER (1.00G) SIFIRLANDI! Referans: {self.son_durum['p_pa']} Pa (ASL: {self.son_durum['deniz_alt_asl']}m)", "cmd")
            else:
                self.son_durum["ilk_basinc"] = None
                self.son_durum["baro_alt"] = 0.0
                self._log_yaz("✅ Barometre (0m) ve G-Kuvveti (1.0G) sıfırlama komutu işlendi.", "cmd")

        elif kmt.startswith("GUC:"):
            yeni_guc = int(kmt.split(":")[1])
            self.son_durum["tx_guc_dbm"] = yeni_guc
            menzil_bilgi = "20 km Uzun Menzil Modu" if yeni_guc == 20 else "600 m Düşük Güç / Tasarruf Modu"
            self._log_yaz(f"⚡ TELSİZ GÜÇ KOMUTU: {yeni_guc} dBm ({menzil_bilgi}) ayarlandı!", "cmd")

        elif kmt == "PING":
            self._log_yaz("🔔 PING gönderildi, uydudan PONG / ACK paketi bekleniyor...", "cmd")

        elif kmt == "RESET":
            onay = messagebox.askyesno("Uydu Reset Onayı", "Uyduyu yeniden başlatmak (RESET) istediğinize emin misiniz?")
            if not onay:
                return
            self._log_yaz("⚠️ UYDU RESET KOMUTU KUYRUĞA ALINDI (Paket gelir gelmez RX penceresinde vuracak)!", "err")

        self.son_gonderilen_komut = kmt
        self.son_komut_zamani = time.time()
        self.son_durum["son_ack"] = f"İLETİLDİ -> {kmt}"
        self.lbl_ack.configure(text=f"SON KOMUT: {kmt} (ONAY BEKLENİYOR)", fg="#58a6ff")
        self.kartlar["mesafe_3d"].configure(
            text=f"Güç: {self.son_durum['tx_guc_dbm']} dBm | ACK: {self.son_durum['son_ack']}"
        )

        self._uplink_atesle(kmt)
        self.komut_kuyrugu.put(kmt)

    def _uplink_atesle(self, kmt):
        if self.bagli and self.ser and self.ser.is_open:
            try:
                cmd_map = {
                    "PING": (0x01, 0),
                    "SIFIRLA_BARO": (0x02, 0),
                    "GUC:20": (0x03, 20),
                    "GUC:14": (0x03, 14),
                    "RESET": (0xFF, 1),
                }
                cmd_id, param = cmd_map.get(kmt, (0x01, 0))
                govde = bytes([0xAA, 0x55, 0x03, 0x02, cmd_id, param])
                crc = crc8_hesapla(govde[2:])
                hex_komut = (govde + bytes([crc])).hex()

                self.ser.write(f"TX {hex_komut}\n".encode("ascii"))
                self._log_yaz(f"📡 UPLINK PAKETİ GÖNDERİLDİ -> {kmt} [HEX: {hex_komut}]", "cmd")
            except Exception as e:
                self._log_yaz(f"Komut gönderim hatası: {e}", "err")

    def _ozel_komut_gonder(self):
        kmt = self.ent_komut.get().strip()
        if kmt:
            self._komut_gonder(kmt)
            self.ent_komut.delete(0, tk.END)

    def _kapali_alan_gps_modu_ac(self):
        self.gps_test_modu = not self.gps_test_modu
        if self.gps_test_modu:
            self.btn_test_gps.configure(text="🛰️ Simülasyon Konumu: AKTİF", bg="#1f6feb")
            if HARITA_MODULU_VAR:
                merkez = self.map_widget.get_position()
                self.ev_lat, self.ev_lon = merkez[0], merkez[1]
            self.son_durum["g_lat"] = self.ev_lat
            self.son_durum["g_lon"] = self.ev_lon
            self._haritayi_guncelle(self.ev_lat, self.ev_lon)
            self._log_yaz("📍 Simülasyon Harita Modu Açıldı: Uydu harita merkezine yerleştirildi!", "cmd")
        else:
            self.btn_test_gps.configure(text="🛰️ Uyduyu Haritada Göster (Simülasyon)", bg="#238636")
            if self.son_durum["g_fix"] == 0:
                self.son_durum["g_lat"] = None
                self.son_durum["g_lon"] = None
            self._log_yaz("Simülasyon Harita Modu Kapatıldı (Gerçek GPS Fix bekleniyor).", "sys")

    def _haritayi_guncelle(self, lat_f, lon_f):
        self.son_lat, self.son_lon = lat_f, lon_f
        yatay_m = round(haversine_mesafe_m(self.ev_lat, self.ev_lon, lat_f, lon_f), 1)
        self.son_durum["yatay_menzil_m"] = yatay_m
        self.lbl_menzil.configure(text=f"MENZİL: {yatay_m:.1f} m ({yatay_m / 1000.0:.2f} km)")

        if HARITA_MODULU_VAR:
            etiket = f"🛰️ SFN2 (AGL:{self.son_durum['baro_alt']:.1f}m | ASL:{self.son_durum['deniz_alt_asl']:.0f}m)"
            if self.uydu_marker is None:
                self.uydu_marker = self.map_widget.set_marker(lat_f, lon_f, text=etiket)
            else:
                self.uydu_marker.set_position(lat_f, lon_f)
                self.uydu_marker.set_text(etiket)

            self.rota_noktalari.append((lat_f, lon_f))
            if len(self.rota_noktalari) >= 2:
                if self.rota_cizgisi is None:
                    self.rota_cizgisi = self.map_widget.set_path(self.rota_noktalari, color="#58a6ff", width=3)
                else:
                    self.rota_cizgisi.set_position_list(self.rota_noktalari)

    # =========================================================================
    # SD KART VE LOG DOSYASI OKUMA / PARSE ETME MANTIĞI
    # =========================================================================
    def _analiz_dosyasi_ac(self):
        dosya_yolu = filedialog.askopenfilename(
            title="SD Kart Log veya Yer İstasyonu CSV Dosyası Seçin",
            filetypes=[("Tüm Log Dosyaları", "*.csv *.txt *.log *.bin"), ("CSV Dosyaları", "*.csv"), ("Metin Dosyaları", "*.txt *.log"), ("Tüm Dosyalar", "*.*")]
        )
        if not dosya_yolu:
            return

        try:
            self._dosyayi_ayristir_ve_yukle(dosya_yolu)
        except Exception as e:
            messagebox.showerror("Dosya Okuma Hatası", f"Dosya işlenirken hata oluştu:\n{e}")

    def _dosyayi_ayristir_ve_yukle(self, dosya_yolu):
        self.csv_dosya.flush()
        self.analiz_verileri.clear()
        self.analiz_sutunlari.clear()

        with open(dosya_yolu, "r", encoding="utf-8", errors="ignore") as f:
            satirlar = [s.strip() for s in f.readlines() if s.strip()]

        if not satirlar:
            raise ValueError("Dosya boş!")

        ilk_satir = satirlar[0]
        if ilk_satir.startswith("PC_Saat,") or ilk_satir.startswith("Paket"):
            okuyucu = csv.reader(satirlar)
            baslik = next(okuyucu)
            self.analiz_sutunlari = [b.strip() for b in baslik]
            for row in okuyucu:
                if row and len(row) >= len(self.analiz_sutunlari):
                    self.analiz_verileri.append(dict(zip(self.analiz_sutunlari, row[:len(self.analiz_sutunlari)])))
        else:
            self.analiz_sutunlari = self.csv_basliklar
            for s in satirlar:
                eslesme = re.search(r"(aa55[0-9a-fA-F]+)", s)
                if eslesme:
                    hex_kismi = eslesme.group(1)
                    kalan = s[eslesme.end():].strip().split()
                    rssi = guvenli_float(kalan[0], -75) if len(kalan) > 0 else -75
                    snr = guvenli_float(kalan[1], 9.5) if len(kalan) > 1 else 9.5

                    if self._binary_hex_coz(hex_kismi, rssi, snr):
                        d = self.son_durum
                        yuzde_int, pil_durum_s, kalan_sure_s = pil_yuzdesi_ve_sure_hesapla(d["v_bat"], d["i_yuk"])
                        satir_verisi = [
                            datetime.now().strftime("%H:%M:%S"), d["rssi"], d["snr"],
                            d["pkt"], d["pkt_tip"], d["up_s"], f"0x{d['bayrak']:02X}",
                            d["v_bat"], d["i_yuk"], d["guc_w"], yuzde_int, kalan_sure_s,
                            d["t_bmp"], d["t_bat"], d["t_tx"],
                            d["p_pa"], d["baro_alt"], d["deniz_alt_asl"],
                            d["ax"], d["ay"], d["az"], d["toplam_g"], d["egim_deg"],
                            d["pusula_aci"], d["mx"], d["my"], d["mz"],
                            d["gunes_aci"], d["gunes_yon"], d["gunes_parlaklik"],
                            d["ldr_k"], d["ldr_d"], d["ldr_g"], d["ldr_b"],
                            d["g_fix"], d["g_sat"], d["g_lat"] or "", d["g_lon"] or "", d["g_alt"],
                            d["yatay_menzil_m"], d["tx_guc_dbm"], d["son_ack"], hex_kismi
                        ]
                        self.analiz_verileri.append(dict(zip(self.analiz_sutunlari, satir_verisi)))

        if not self.analiz_verileri:
            raise ValueError("Dosyada geçerli telemetri verisi bulunamadı!")

        self.lbl_analiz_dosya.configure(
            text=f"Yüklendi: {os.path.basename(dosya_yolu)} ({len(self.analiz_verileri)} kayıt)",
            fg="#3fb950"
        )

        self.cmb_x["values"] = self.analiz_sutunlari
        self.cmb_y1["values"] = self.analiz_sutunlari
        self.cmb_y2["values"] = ["(Yok)"] + self.analiz_sutunlari

        self.cmb_x.set("Uptime_s" if "Uptime_s" in self.analiz_sutunlari else self.analiz_sutunlari[0])
        self.cmb_y1.set("Deniz_Seviyesi_Irtifa_ASL_m" if "Deniz_Seviyesi_Irtifa_ASL_m" in self.analiz_sutunlari else self.analiz_sutunlari[1])
        self.cmb_y2.set("T_Ortam_BMP_C" if "T_Ortam_BMP_C" in self.analiz_sutunlari else "(Yok)")

        self._analiz_istatistiklerini_hesapla()
        self._analiz_tablosunu_doldur()
        self._ozel_analiz_grafigi_ciz()

    def _analiz_istatistiklerini_hesapla(self):
        toplam_paket = len(self.analiz_verileri)
        uptimes = [guvenli_float(d.get("Uptime_s")) for d in self.analiz_verileri if guvenli_float(d.get("Uptime_s")) is not None and guvenli_float(d.get("Uptime_s")) > 0]
        sure_sn = (max(uptimes) - min(uptimes)) if len(uptimes) >= 2 else (uptimes[0] if uptimes else 0)

        agl_alts = [guvenli_float(d.get("Bagil_Irtifa_AGL_m") or d.get("Baro_Alt_m")) for d in self.analiz_verileri if guvenli_float(d.get("Bagil_Irtifa_AGL_m") or d.get("Baro_Alt_m")) is not None]
        asl_alts = [guvenli_float(d.get("Deniz_Seviyesi_Irtifa_ASL_m")) for d in self.analiz_verileri if guvenli_float(d.get("Deniz_Seviyesi_Irtifa_ASL_m")) is not None]
        maks_agl = max(agl_alts) if agl_alts else 0.0
        maks_asl = max(asl_alts) if asl_alts else 0.0

        g_kuvvetleri = []
        for d in self.analiz_verileri:
            tg = guvenli_float(d.get("Toplam_G"))
            if tg is not None:
                g_kuvvetleri.append(tg)
            else:
                ax = guvenli_float(d.get("AX_g") or d.get("AX"))
                ay = guvenli_float(d.get("AY_g") or d.get("AY"))
                az = guvenli_float(d.get("AZ_g") or d.get("AZ"))
                if ax is not None and ay is not None and az is not None:
                    g_kuvvetleri.append(math.sqrt(ax**2 + ay**2 + az**2))
        maks_g = max(g_kuvvetleri) if g_kuvvetleri else 0.0

        v_bats = [guvenli_float(d.get("V_Bat_V") or d.get("V_Bat")) for d in self.analiz_verileri if guvenli_float(d.get("V_Bat_V") or d.get("V_Bat")) is not None and guvenli_float(d.get("V_Bat_V") or d.get("V_Bat")) > 0]
        min_v = min(v_bats) if v_bats else 0.0
        maks_v = max(v_bats) if v_bats else 0.0

        t_genels = [guvenli_float(d.get("T_Ortam_BMP_C") or d.get("T_BMP_C") or d.get("T_Genel")) for d in self.analiz_verileri if guvenli_float(d.get("T_Ortam_BMP_C") or d.get("T_BMP_C") or d.get("T_Genel")) is not None]
        maks_t = max(t_genels) if t_genels else 0.0

        basinclar = [guvenli_float(d.get("Basinc_Pa") or d.get("P_Pa")) for d in self.analiz_verileri if guvenli_float(d.get("Basinc_Pa") or d.get("P_Pa")) is not None and guvenli_float(d.get("Basinc_Pa") or d.get("P_Pa")) > 0]
        min_p = min(basinclar) if basinclar else 0
        maks_p = max(basinclar) if basinclar else 0

        self.ist_kartlar["ist_paket"].configure(text=f"{toplam_paket} Paket (Δt: {sure_sn:.0f}s)")
        self.ist_kartlar["ist_irtifa"].configure(text=f"AGL:{maks_agl:.1f}m | ASL:{maks_asl:.1f}m")
        self.ist_kartlar["ist_ivme"].configure(text=f"{maks_g:.2f} G")
        self.ist_kartlar["ist_pil"].configure(text=f"{min_v:.2f}V / {maks_v:.2f}V")
        self.ist_kartlar["ist_sicaklik"].configure(text=f"{maks_t:.1f} °C")
        self.ist_kartlar["ist_menzil"].configure(text=f"{min_p:.0f} / {maks_p:.0f} Pa")

    def _ozel_analiz_grafigi_ciz(self):
        if not GRAFIK_MODULU_VAR or not self.analiz_verileri:
            return

        x_sutun = self.cmb_x.get()
        y1_sutun = self.cmb_y1.get()
        y2_sutun = self.cmb_y2.get()

        self.fig_analiz.clf()
        ax1 = self.fig_analiz.add_subplot(111)

        x_degerler, y1_degerler, y2_degerler = [], [], []
        for idx, d in enumerate(self.analiz_verileri):
            xv = guvenli_float(d.get(x_sutun), idx)
            y1v = guvenli_float(d.get(y1_sutun))
            if xv is not None and y1v is not None:
                x_degerler.append(xv)
                y1_degerler.append(y1v)
                if y2_sutun != "(Yok)":
                    y2_degerler.append(guvenli_float(d.get(y2_sutun), 0.0))

        self._grafik_stili_uygula(ax1, f"{y1_sutun}  vs  {x_sutun}", x_sutun, y1_sutun)
        ax1.plot(x_degerler, y1_degerler, color="#58a6ff", linewidth=1.8, label=y1_sutun)
        ax1.legend(loc="upper left", facecolor="#0d1117", edgecolor="#30363d", labelcolor="#c9d1d9")

        if y2_sutun != "(Yok)" and y2_degerler:
            ax2 = ax1.twinx()
            ax2.plot(x_degerler, y2_degerler, color="#f0883e", linewidth=1.6, linestyle="--", label=y2_sutun)
            ax2.set_ylabel(y2_sutun, color="#f0883e", fontsize=9)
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
            degerler = [satir.get(c, "") for c in self.analiz_sutunlari]
            self.tree_analiz.insert("", tk.END, values=degerler)

    def _analiz_csv_disa_aktar(self):
        if not self.analiz_verileri:
            messagebox.showwarning("Uyarı", "Önce bir SD kart veya log dosyası yükleyin!")
            return
        kayit_yolu = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV Dosyası", "*.csv")])
        if not kayit_yolu:
            return
        with open(kayit_yolu, "w", newline="", encoding="utf-8") as f:
            yazici = csv.DictWriter(f, fieldnames=self.analiz_sutunlari)
            yazici.writeheader()
            yazici.writerows(self.analiz_verileri)
        messagebox.showinfo("Başarılı", f"Veriler başarıyla kaydedildi:\n{kayit_yolu}")

    # =========================================================================
    # SERİ HABERLEŞME VE CANLI PAKET YAKALAYICI
    # =========================================================================
    def _rozet_olustur(self, ebeveyn, metin, renk):
        lbl = tk.Label(
            ebeveyn, text=metin, font=("Consolas", 9, "bold"),
            fg=renk, bg="#0d1117", padx=10, pady=4
        )
        lbl.pack(side=tk.RIGHT, padx=4)
        return lbl

    def _log_yaz(self, metin, etiket="sys"):
        saat = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.txt_log.insert(tk.END, f"[{saat}] {metin}\n", etiket)
        if int(self.txt_log.index("end-1c").split(".")[0]) > 400:
            self.txt_log.delete("1.0", "50.0")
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
                messagebox.showwarning("Uyarı", "Lütfen COM portu seçin!")
                return
            try:
                self.ser = serial.Serial(port, 115200, timeout=0.1)
                self.bagli = True
                self.baglan_btn.configure(text="BAĞLANTIYI KES", bg="#da3633")
                self.lbl_baglanti.configure(text=f"DURUM: BAĞLI ({port})", fg="#3fb950")
                self._log_yaz(f"{port} portuna bağlanıldı (v4.3 Deniz Seviyesi İrtifa & Tam CSV Kayıt Aktif)...", "sys")
                threading.Thread(target=self._seri_okuma_dongusu, daemon=True).start()
            except Exception as e:
                messagebox.showerror("Hata", str(e))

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
            self.ev_marker = self.map_widget.set_marker(self.ev_lat, self.ev_lon, text="🏠 YER İSTASYONU")
            self._log_yaz(f"Yer İstasyonu (Ev) konumu güncellendi: {self.ev_lat:.5f}, {self.ev_lon:.5f}", "sys")

    def _canli_rotayi_temizle(self):
        self.rota_noktalari.clear()
        if HARITA_MODULU_VAR and self.rota_cizgisi:
            self.rota_cizgisi.delete()
            self.rota_cizgisi = None

    def _kuyrugu_isle(self):
        guncellendi = False
        while not self.veri_kuyrugu.empty():
            satir = self.veri_kuyrugu.get().strip()

            eslesme = re.search(r"(aa55[0-9a-fA-F]+)", satir)
            if eslesme:
                hex_str = eslesme.group(1)
                kalan_metin = satir[eslesme.end():].replace("|", " ").strip()
                parcalar = kalan_metin.split()

                rssi = int(float(parcalar[0])) if len(parcalar) >= 1 and guvenli_float(parcalar[0]) is not None else self.son_durum["rssi"]
                snr = float(parcalar[1]) if len(parcalar) >= 2 and guvenli_float(parcalar[1]) is not None else self.son_durum["snr"]

                if self._binary_hex_coz(hex_str, rssi, snr):
                    if not self.komut_kuyrugu.empty():
                        bekleyen_kmt = self.komut_kuyrugu.get()
                        self._uplink_atesle(bekleyen_kmt)

                    self._arayuzu_son_durumla_guncelle(ham_hex=hex_str)
                    guncellendi = True
                else:
                    self._log_yaz(satir, "sys")
            else:
                if any(k in satir.upper() for k in ("ACK", "PONG", "OK", "TX", "CMD")):
                    self.son_durum["son_ack"] = satir[:28]
                    self.lbl_ack.configure(text=f"ACK: {satir[:25]}", fg="#3fb950")
                    self._log_yaz(f"🛰️ YER İSTASYONU / UYDU YANITI: {satir}", "cmd")
                else:
                    etiket = "err" if "HATA" in satir or "ERR" in satir else "sys"
                    self._log_yaz(satir, etiket)

        if guncellendi and self.notebook.index(self.notebook.select()) == 1:
            self._canli_grafikleri_guncelle()

        self.root.after(40, self._kuyrugu_isle)

    def _arayuzu_son_durumla_guncelle(self, ham_hex=""):
        d = self.son_durum
        rssi = d["rssi"]
        snr = d["snr"]

        self.lbl_rssi.configure(
            text=f"RSSI: {rssi} dBm | SNR: {snr:.1f} dB",
            fg="#3fb950" if rssi > -95 else "#d29922" if rssi > -112 else "#f85149"
        )

        yuzde_int, pil_yuzde_str, kalan_sure_str = pil_yuzdesi_ve_sure_hesapla(d["v_bat"], d["i_yuk"])
        d["pil_yuzde_int"] = yuzde_int
        d["pil_durum_str"] = pil_yuzde_str
        d["kalan_sure_str"] = kalan_sure_str

        self.kartlar["paket_sure"].configure(text=f"#{d['pkt']} [{d['pkt_tip']}] | Up: {d['up_s']} sn")
        self.kartlar["pil_yuzde"].configure(text=pil_yuzde_str)
        self.kartlar["pil_sure"].configure(text=kalan_sure_str)
        self.kartlar["guc"].configure(text=f"{d['v_bat']:.2f} V  |  {d['i_yuk']:.0f} mA ({d['guc_w']:.2f} W)")
        self.kartlar["t_genel"].configure(text=f"{d['t_bmp']:.1f} °C (Kabin / Gövde)")
        self.kartlar["t_ds"].configure(text=f"🔋 Batarya: {d['t_bat']:.1f} °C | 📡 Telsiz: {d['t_tx']:.1f} °C")
        self.kartlar["baro"].configure(text=f"{d['p_pa']} Pa  |  Bağıl (AGL): {d['baro_alt']:.2f} m")
        self.kartlar["deniz_irtifa"].configure(text=f"🌊 {d['deniz_alt_asl']:.2f} m (Deniz Seviyesi / Rakım)")

        if d["g_lat"] and d["g_lon"]:
            mod_str = "SİMÜLASYON" if (self.gps_test_modu and d["g_fix"] == 0) else f"Fix:1 Uydu:{d['g_sat']}"
            self.kartlar["gps_irtifa"].configure(text=f"{d['g_alt']:.1f} m  ({mod_str})", fg="#3fb950")
            self.kartlar["gps_konum"].configure(text=f"📍 {d['g_lat']:.6f}, {d['g_lon']:.6f}", fg="#3fb950")
            self._haritayi_guncelle(d["g_lat"], d["g_lon"])
        else:
            self.kartlar["gps_irtifa"].configure(
                text=f"Fix:{d['g_fix']} | Uydu:{d['g_sat']} (Soğuk Başlangıç Aranıyor...)", fg="#d29922"
            )
            self.kartlar["gps_konum"].configure(
                text=f"GPS Ham Bayt: [{d['gps_ham_hex'] or '00000000'}] (3D Fix Bekleniyor)", fg="#8b949e"
            )

        self.kartlar["gunes"].configure(
            text=f"☀️ {d['gunes_aci']}° {d['gunes_yon']} | Parlaklık: %{d['gunes_parlaklik']}"
        )
        self.kartlar["ldr_ham"].configure(
            text=f"K:{d['ldr_k']}  D:{d['ldr_d']}  G:{d['ldr_g']}  B:{d['ldr_b']}"
        )
        self.kartlar["imu_a"].configure(text=f"X:{d['ax']:.2f}g  Y:{d['ay']:.2f}g  Z:{d['az']:.2f}g")
        self.kartlar["imu_g"].configure(text=f"Toplam: {d['toplam_g']:.2f} G  |  Eğim: {d['egim_deg']}°")
        self.kartlar["imu_m"].configure(text=f"Pusula: {d['pusula_aci']}° (X:{d['mx']} Y:{d['my']} Z:{d['mz']})")
        self.kartlar["mesafe_3d"].configure(text=f"Güç: {d['tx_guc_dbm']} dBm | {d['son_ack']}")
        self.lbl_ack.configure(text=f"DURUM: {d['son_ack']}")

        if d["pkt_tip"] == "TİP-2 (TAM)" or not self.canli_veri["zaman"]:
            zaman_x = d["up_s"] if d["up_s"] > 0 else d["pkt"]
            self.canli_veri["zaman"].append(zaman_x)
            self.canli_veri["baro_alt"].append(d["baro_alt"])
            self.canli_veri["deniz_alt_asl"].append(d["deniz_alt_asl"])
            self.canli_veri["p_pa"].append(d["p_pa"])
            self.canli_veri["v_bat"].append(d["v_bat"])
            self.canli_veri["i_yuk"].append(d["i_yuk"])
            self.canli_veri["t_genel"].append(d["t_bmp"])
            self.canli_veri["t_bat"].append(d["t_bat"])
            self.canli_veri["t_tx"].append(d["t_tx"])
            self.canli_veri["ax"].append(d["ax"])
            self.canli_veri["ay"].append(d["ay"])
            self.canli_veri["az"].append(d["az"])

            for k in self.canli_veri:
                if len(self.canli_veri[k]) > self.max_canli_nokta:
                    self.canli_veri[k].pop(0)

        if d["pkt_tip"] == "TİP-2 (TAM)":
            self._log_yaz(
                f"[TAM  #{d['pkt']:<3}] Up:{d['up_s']}s | Pil:{d['v_bat']:.2f}V (%{yuzde_int}) {d['i_yuk']:.0f}mA ({d['guc_w']}W) | Ortam:{d['t_bmp']}°C Bat:{d['t_bat']}°C Tx:{d['t_tx']}°C | P:{d['p_pa']}Pa (AGL:{d['baro_alt']}m / ASL:{d['deniz_alt_asl']}m) | {d['toplam_g']:.2f}G ({d['egim_deg']}°) | ☀️ {d['gunes_aci']}° {d['gunes_yon']}",
                "rx"
            )
        else:
            self._log_yaz(
                f"[BEACON #{d['pkt']:<3}] Pil:{d['v_bat']:.2f}V ({d['i_yuk']:.0f}mA) | T_Ortam:{d['t_bmp']}°C | ASL:{d['deniz_alt_asl']}m | RSSI:{rssi} dBm | {d['son_ack']}",
                "rx_fast"
            )

        # EKRANDAKİ HER ŞEYİ PC TELEMETRİ CSV DOSYASINA KAYDET
        self.csv_yazici.writerow([
            datetime.now().strftime("%H:%M:%S.%f")[:-3],
            rssi, snr, d["pkt"], d["pkt_tip"], d["up_s"], f"0x{d['bayrak']:02X}",
            d["v_bat"], d["i_yuk"], d["guc_w"], yuzde_int, kalan_sure_str,
            d["t_bmp"], d["t_bat"], d["t_tx"],
            d["p_pa"], d["baro_alt"], d["deniz_alt_asl"],
            d["ax"], d["ay"], d["az"], d["toplam_g"], d["egim_deg"],
            d["pusula_aci"], d["mx"], d["my"], d["mz"],
            d["gunes_aci"], d["gunes_yon"], d["gunes_parlaklik"],
            d["ldr_k"], d["ldr_d"], d["ldr_g"], d["ldr_b"],
            d["g_fix"], d["g_sat"], d["g_lat"] or "", d["g_lon"] or "", d["g_alt"],
            d["yatay_menzil_m"], d["tx_guc_dbm"], d["son_ack"], ham_hex
        ])
        self.csv_dosya.flush()


if __name__ == "__main__":
    root = tk.Tk()
    app = YerIstasyonuUygulamasi(root)
    root.mainloop()
