#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AkePardusDosyaYöneticisi — iki panelli, sekmeli dosya yöneticisi (PyQt6)

Kısayollar
  Tab ............ Paneller arası geçiş        Ctrl+T / Ctrl+W ... Yeni / kapat sekme
  F2 ............. Yeniden adlandır            Alt+Sol / Alt+Sağ .. Geri / ileri
  F3 / F4 ........ Göster / Düzenle            Alt+Yukarı ......... Üst klasör (Backspace)
  F5 / F6 ........ Kopyala / Taşı              Ctrl+L ............. Adres çubuğu
  F7 ............. Yeni klasör                 Ctrl+D ............. Yer imi ekle
  F8 / Del ....... Çöpe at                     Ctrl+H ............. Gizli dosyalar
  Shift+F8 ....... Kalıcı sil                  Ctrl+P ............. Önizleme paneli
  F9 ............. Zip arşivle                 Ctrl+E ............. Arşivi çıkar
  F10 ............ Terminal aç                 Alt+F7 ............. Dosya ara
  Alt+Enter ...... Özellikler                  Ctrl+K ............. Panelleri karşılaştır
  Ctrl+Tekerlek .. Yazı boyutu                 Sürükle-bırak ...... Kopyala (Shift = taşı)
"""
import sys
import os
import json
import time
import shutil
import zipfile
import tarfile
import fnmatch
import subprocess
import datetime
import stat as stat_modul
from urllib.parse import quote

try:
    import pwd
    import grp
except ImportError:  # Windows vb.
    pwd = grp = None

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QGridLayout,
    QTreeView, QHeaderView, QPushButton, QInputDialog, QMessageBox, QTextEdit,
    QDialog, QLabel, QLineEdit, QProgressBar, QSplitter, QTabWidget, QMenu,
    QCheckBox, QAbstractItemView, QScrollArea, QTableWidget, QTableWidgetItem,
    QListWidget, QListWidgetItem
)
from PyQt6.QtGui import (
    QFileSystemModel, QFont, QIcon, QAction, QKeySequence, QPixmap, QImageReader
)
from PyQt6.QtCore import (
    QDir, Qt, QSortFilterProxyModel, QSettings, QTimer, QThread, pyqtSignal,
    QStorageInfo, QByteArray, QStandardPaths
)

# ======================================================================
#  TEMALAR VE GENEL DURUM
# ======================================================================
TEMALAR = {
    "acik": dict(arka="#fcfcfc", metin="#2c3e50", alt="#f5f7f8",
                 cerceve_pasif="#dcdde1", cerceve_aktif="#2980b9",
                 secim_aktif="#3498db", secim_pasif="#bdc3c7",
                 yol_arka="#333333", yol_metin="#ffffff"),
    "koyu": dict(arka="#1f2329", metin="#e6e6e6", alt="#252a31",
                 cerceve_pasif="#444b55", cerceve_aktif="#3498db",
                 secim_aktif="#2980b9", secim_pasif="#4a515d",
                 yol_arka="#14171b", yol_metin="#e6e6e6"),
}

UYGULAMA_KOYU_STIL = """
QMainWindow, QDialog, QWidget { background-color: #2b2f36; color: #e6e6e6; }
QPushButton { background-color: #3a404a; border: 1px solid #555b66; padding: 4px 8px; border-radius: 3px; }
QPushButton:hover { background-color: #4a515d; }
QPushButton:disabled { color: #777; }
QLineEdit, QTextEdit, QListWidget, QTableWidget { background-color: #1f2329; color: #e6e6e6; border: 1px solid #555b66; }
QMenuBar { background-color: #2b2f36; }
QMenuBar::item:selected { background-color: #3a404a; }
QMenu { background-color: #2b2f36; color: #e6e6e6; border: 1px solid #555b66; }
QMenu::item:selected { background-color: #2980b9; }
QTabWidget::pane { border: 1px solid #555b66; }
QTabBar::tab { background: #3a404a; padding: 4px 10px; border: 1px solid #555b66; }
QTabBar::tab:selected { background: #2980b9; }
QHeaderView::section { background-color: #3a404a; color: #e6e6e6; border: 1px solid #555b66; padding: 3px; }
QStatusBar { background-color: #2b2f36; }
QCheckBox { spacing: 6px; }
"""

DURUM = {"tema": "acik", "yazi": 10}

RESIM_UZANTILARI = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg", ".ico", ".tif", ".tiff"}
ARSIV_UZANTILARI = (".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2", ".txz", ".tar", ".zip")


def tema():
    return TEMALAR[DURUM["tema"]]


# ======================================================================
#  YARDIMCI FONKSİYONLAR
# ======================================================================
def boyut_yaz(b):
    b = float(b)
    for birim in ("B", "KB", "MB", "GB", "TB"):
        if b < 1024 or birim == "TB":
            return f"{b:.0f} {birim}" if birim == "B" else f"{b:.1f} {birim}"
        b /= 1024


def tarih_yaz(zaman):
    try:
        return datetime.datetime.fromtimestamp(zaman).strftime("%d.%m.%Y %H:%M:%S")
    except (OverflowError, OSError, ValueError):
        return "-"


def arsiv_mi(yol):
    return yol.lower().endswith(ARSIV_UZANTILARI)


def arsiv_govdesi(ad):
    kucuk = ad.lower()
    for uzanti in ARSIV_UZANTILARI:
        if kucuk.endswith(uzanti):
            return ad[:-len(uzanti)] or ad
    return ad


def benzersiz_ad(dizin, ad, klasor_mu=False):
    """Çakışmayan bir ad üretir: 'ad (kopya).uzanti', 'ad (kopya 2).uzanti' ..."""
    govde, uzanti = (ad, "") if klasor_mu else os.path.splitext(ad)
    aday = ad
    n = 1
    while os.path.lexists(os.path.join(dizin, aday)):
        aday = f"{govde} (kopya){uzanti}" if n == 1 else f"{govde} (kopya {n}){uzanti}"
        n += 1
    return aday


def bos_yol(yol):
    """Var olan hiçbir öğeyle çakışmayan geçici/yedek yol üretir."""
    aday, n = yol, 1
    while os.path.lexists(aday):
        aday, n = f"{yol}{n}", n + 1
    return aday


def yol_boyutu(yol):
    """Dosya veya klasörün toplam boyutu (sembolik bağlantılar izlenmez)."""
    try:
        if os.path.islink(yol):
            return 0
        if os.path.isdir(yol):
            toplam = 0
            for ad in os.listdir(yol):
                toplam += yol_boyutu(os.path.join(yol, ad))
            return toplam
        return os.path.getsize(yol)
    except OSError:
        return 0


def cope_at(yol):
    """Öğeyi çöp kutusuna taşır. Başarılıysa None, hata varsa hata metni döner."""
    hata = ""
    if shutil.which("gio"):
        try:
            sonuc = subprocess.run(["gio", "trash", yol], capture_output=True, text=True)
            if sonuc.returncode == 0:
                return None
            hata = sonuc.stderr.strip()
        except OSError as h:
            hata = str(h)
    # Yedek: freedesktop çöp kutusu standardına göre elle taşı
    try:
        kok = os.path.expanduser("~/.local/share/Trash")
        dosyalar = os.path.join(kok, "files")
        bilgi = os.path.join(kok, "info")
        os.makedirs(dosyalar, exist_ok=True)
        os.makedirs(bilgi, exist_ok=True)
        klasor_mu = os.path.isdir(yol) and not os.path.islink(yol)
        yeni_ad = benzersiz_ad(dosyalar, os.path.basename(yol), klasor_mu)
        tam_yol = os.path.abspath(yol)
        with open(os.path.join(bilgi, yeni_ad + ".trashinfo"), "w", encoding="utf-8") as f:
            f.write("[Trash Info]\n")
            f.write(f"Path={quote(tam_yol)}\n")
            f.write("DeletionDate=" + datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S") + "\n")
        shutil.move(yol, os.path.join(dosyalar, yeni_ad))
        return None
    except Exception as h:
        return hata or str(h)


def terminal_ac(dizin):
    for ad in ("x-terminal-emulator", "xfce4-terminal", "gnome-terminal", "mate-terminal",
               "konsole", "lxterminal", "qterminal", "tilix", "xterm"):
        yol = shutil.which(ad)
        if yol:
            try:
                subprocess.Popen([yol], cwd=dizin, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
                return True
            except OSError:
                continue
    return False


def hex_goster(veri):
    satirlar = []
    for i in range(0, len(veri), 16):
        parca = veri[i:i + 16]
        hex_kismi = " ".join(f"{b:02x}" for b in parca).ljust(47)
        ascii_kismi = "".join(chr(b) if 32 <= b < 127 else "." for b in parca)
        satirlar.append(f"{i:08x}  {hex_kismi}  {ascii_kismi}")
    return "\n".join(satirlar)


# ======================================================================
#  BİLDİRİM POPUP'I
# ======================================================================
class AkilliBilgiPopup(QDialog):
    """İşlemler bittiğinde sağ altta açılıp kendi kendine kapanan popup"""
    def __init__(self, mesaj, durum="bilgi", ebeveyn=None):
        super().__init__(ebeveyn, Qt.WindowType.FramelessWindowHint | Qt.WindowType.ToolTip)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setObjectName("popup")
        self.setStyleSheet("#popup { background: transparent; }")
        self.setFixedSize(320, 80)

        renk = "#2980b9"
        if durum == "basarili":
            renk = "#27ae60"
        elif durum == "uyari":
            renk = "#e67e22"

        yerlesim = QVBoxLayout(self)
        yerlesim.setContentsMargins(5, 5, 5, 5)

        govde = QWidget(self)
        govde.setObjectName("govde")
        govde.setStyleSheet(f"#govde {{ background-color: #2c3e50; border: 2px solid {renk}; border-radius: 10px; }}")
        govde_yerlesim = QVBoxLayout(govde)

        self.etiket = QLabel(mesaj, govde)
        self.etiket.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.etiket.setWordWrap(True)
        self.etiket.setStyleSheet("color: white; font-size: 12px; font-weight: bold; border: none; background: transparent;")
        govde_yerlesim.addWidget(self.etiket)
        yerlesim.addWidget(govde)

        if ebeveyn:
            merkez = ebeveyn.frameGeometry().center()
            self.move(merkez.x() - self.width() // 2,
                      merkez.y() - self.height() // 2)

        self.zamanlayici = QTimer(self)
        self.zamanlayici.setSingleShot(True)
        self.zamanlayici.timeout.connect(self.close)
        self.zamanlayici.start(1800)


# ======================================================================
#  ARKA PLAN İŞ PARÇACIKLARI
# ======================================================================
class IslemIptal(Exception):
    pass


class KopyalamaIsParcacigi(QThread):
    """
    Plan: [(kaynak, hedef_tam_yol), ...] listesini sırayla kopyalar/taşır.
    - Hedef önce geçici adla yazılır, başarılı olunca yerine konur (veri kaybı olmaz).
    - Klasörler dosya dosya kopyalanır, gerçek ilerleme yüzdesi verilir, iptal edilebilir.
    """
    ilerleme_sinyali = pyqtSignal(int, str, str)   # yüzde, öğe adı, detay
    bitti_sinyali = pyqtSignal(str, str, list)     # durum (tamam/hata/iptal), mesaj, hatalar

    def __init__(self, plan, islem_turu="kopyala"):
        super().__init__()
        self.plan = plan
        self.islem_turu = islem_turu
        self.aktif = True
        self.toplam = 1
        self.biten = 0
        self._son = 0.0
        self._oge = ""

    # --- yardımcılar ---
    def _yayinla(self, zorla=False):
        simdi = time.monotonic()
        if not zorla and simdi - self._son < 0.05:
            return
        self._son = simdi
        yuzde = min(100, int(self.biten * 100 / self.toplam))
        self.ilerleme_sinyali.emit(yuzde, self._oge, f"{boyut_yaz(self.biten)} / {boyut_yaz(self.toplam)}")

    def _sil(self, yol, sessiz=True):
        try:
            if os.path.islink(yol) or os.path.isfile(yol):
                os.remove(yol)
            elif os.path.isdir(yol):
                shutil.rmtree(yol)
        except OSError:
            if not sessiz:
                raise

    def _dosya_kopyala(self, kaynak, hedef):
        with open(kaynak, "rb") as fk, open(hedef, "wb") as fh:
            while True:
                if not self.aktif:
                    raise IslemIptal()
                blok = fk.read(1024 * 1024)
                if not blok:
                    break
                fh.write(blok)
                self.biten += len(blok)
                self._yayinla()
            if self.islem_turu == "tasi":
                # Kaynak silinmeden önce veri diske (USB vb.) gerçekten yazılsın
                fh.flush()
                os.fsync(fh.fileno())
        try:
            shutil.copystat(kaynak, hedef)
        except OSError:
            pass

    def _kopyala(self, kaynak, hedef):
        if not self.aktif:
            raise IslemIptal()
        if os.path.islink(kaynak):
            os.symlink(os.readlink(kaynak), hedef)
        elif os.path.isdir(kaynak):
            os.makedirs(hedef)
            for ad in sorted(os.listdir(kaynak)):
                self._kopyala(os.path.join(kaynak, ad), os.path.join(hedef, ad))
            try:
                shutil.copystat(kaynak, hedef)
            except OSError:
                pass
        else:
            self._dosya_kopyala(kaynak, hedef)

    def _yer_degistir(self, kaynak, hedef):
        """kaynak yolunu hedef yoluna güvenle yerleştirir (hedef varsa yedeğe alınır)."""
        if os.path.lexists(hedef):
            yedek = bos_yol(hedef + ".akeyedek")
            os.rename(hedef, yedek)
            try:
                os.rename(kaynak, hedef)
            except Exception:
                os.rename(yedek, hedef)
                raise
            self._sil(yedek)
        else:
            os.rename(kaynak, hedef)

    def _tek_isle(self, kaynak, hedef):
        os.makedirs(os.path.dirname(hedef), exist_ok=True)
        boyut = yol_boyutu(kaynak)

        if self.islem_turu == "tasi":
            try:
                ayni_disk = os.lstat(kaynak).st_dev == os.stat(os.path.dirname(hedef)).st_dev
            except OSError:
                ayni_disk = False
            if ayni_disk:
                self._yer_degistir(kaynak, hedef)
                self.biten += boyut
                self._yayinla(True)
                return

        gecici = bos_yol(hedef + ".akegecici")
        try:
            self._kopyala(kaynak, gecici)
            self._yer_degistir(gecici, hedef)
        except BaseException:
            self._sil(gecici)
            raise
        if self.islem_turu == "tasi":
            self._sil(kaynak, sessiz=False)

    def run(self):
        hatalar = []
        try:
            self.ilerleme_sinyali.emit(0, "", "Boyutlar hesaplanıyor...")
            self.toplam = max(1, sum(yol_boyutu(k) for k, _ in self.plan))
            for kaynak, hedef in self.plan:
                if not self.aktif:
                    raise IslemIptal()
                self._oge = os.path.basename(kaynak)
                try:
                    self._tek_isle(kaynak, hedef)
                except IslemIptal:
                    raise
                except Exception as h:
                    hatalar.append(f"{self._oge}: {h}")
            self._yayinla(True)
        except IslemIptal:
            self.bitti_sinyali.emit("iptal", "İşlem kullanıcı tarafından iptal edildi.", hatalar)
            return
        if hatalar:
            self.bitti_sinyali.emit("hata", "; ".join(hatalar), hatalar)
        else:
            self.bitti_sinyali.emit("tamam", "İşlem başarıyla tamamlandı.", [])


class SilmeIsParcacigi(QThread):
    ilerleme_sinyali = pyqtSignal(int, str, str)
    bitti_sinyali = pyqtSignal(str, str, list)

    def __init__(self, yollar, kalici):
        super().__init__()
        self.yollar = yollar
        self.kalici = kalici
        self.aktif = True

    def run(self):
        hatalar = []
        n = len(self.yollar)
        for i, yol in enumerate(self.yollar):
            if not self.aktif:
                self.bitti_sinyali.emit("iptal", "İşlem iptal edildi.", hatalar)
                return
            ad = os.path.basename(yol)
            self.ilerleme_sinyali.emit(int(i * 100 / n), ad, f"{i + 1} / {n}")
            try:
                if self.kalici:
                    if os.path.islink(yol) or not os.path.isdir(yol):
                        os.remove(yol)
                    else:
                        shutil.rmtree(yol)
                else:
                    hata = cope_at(yol)
                    if hata:
                        raise OSError(hata)
            except Exception as h:
                hatalar.append(f"{ad}: {h}")
        self.ilerleme_sinyali.emit(100, "", "")
        self.bitti_sinyali.emit("hata" if hatalar else "tamam", "; ".join(hatalar), hatalar)


class ZipIsParcacigi(QThread):
    ilerleme_sinyali = pyqtSignal(int, str, str)
    bitti_sinyali = pyqtSignal(str, str, list)

    def __init__(self, kaynaklar, zip_yolu):
        super().__init__()
        self.kaynaklar = kaynaklar
        self.zip_yolu = zip_yolu
        self.aktif = True

    def run(self):
        gecici = self.zip_yolu + ".akegecici"
        hedef_gercek = os.path.realpath(self.zip_yolu)
        gecici_gercek = os.path.realpath(gecici)
        hatalar = []
        try:
            self.ilerleme_sinyali.emit(0, "", "Dosyalar listeleniyor...")
            girdiler = []   # (tam_yol, arsiv_adi, klasor_mu)
            for kaynak in self.kaynaklar:
                ust = os.path.dirname(kaynak)
                if os.path.isdir(kaynak) and not os.path.islink(kaynak):
                    for kok, dizinler, dosyalar in os.walk(kaynak):
                        if not self.aktif:
                            raise IslemIptal()
                        girdiler.append((kok, os.path.relpath(kok, ust), True))
                        for d in dizinler:
                            if os.path.islink(os.path.join(kok, d)):
                                continue
                        for f in dosyalar:
                            tam = os.path.join(kok, f)
                            gercek = os.path.realpath(tam)
                            if gercek in (hedef_gercek, gecici_gercek):
                                continue
                            girdiler.append((tam, os.path.relpath(tam, ust), False))
                else:
                    girdiler.append((kaynak, os.path.basename(kaynak), False))

            toplam = 0
            for tam, _, klasor in girdiler:
                if not klasor:
                    try:
                        toplam += os.path.getsize(tam)
                    except OSError:
                        pass
            toplam = max(1, toplam)
            biten = 0
            son = 0.0

            with zipfile.ZipFile(gecici, "w", zipfile.ZIP_DEFLATED) as zipf:
                for tam, arsiv_adi, klasor in girdiler:
                    if not self.aktif:
                        raise IslemIptal()
                    try:
                        zipf.write(tam, arsiv_adi)
                        if not klasor:
                            biten += os.path.getsize(tam)
                    except (OSError, ValueError) as h:
                        hatalar.append(f"{os.path.basename(tam)}: {h}")
                    simdi = time.monotonic()
                    if simdi - son > 0.05:
                        son = simdi
                        self.ilerleme_sinyali.emit(min(100, int(biten * 100 / toplam)),
                                                   os.path.basename(tam),
                                                   f"{boyut_yaz(biten)} / {boyut_yaz(toplam)}")
            os.replace(gecici, self.zip_yolu)
            self.ilerleme_sinyali.emit(100, "", "")
        except IslemIptal:
            if os.path.exists(gecici):
                os.remove(gecici)
            self.bitti_sinyali.emit("iptal", "Arşivleme iptal edildi.", hatalar)
            return
        except Exception as h:
            if os.path.exists(gecici):
                try:
                    os.remove(gecici)
                except OSError:
                    pass
            self.bitti_sinyali.emit("hata", str(h), [str(h)])
            return
        if hatalar:
            self.bitti_sinyali.emit("hata", "; ".join(hatalar), hatalar)
        else:
            self.bitti_sinyali.emit("tamam", "Arşiv hazır.", [])


class CikarmaIsParcacigi(QThread):
    ilerleme_sinyali = pyqtSignal(int, str, str)
    bitti_sinyali = pyqtSignal(str, str, list)

    def __init__(self, arsiv, hedef_dizin):
        super().__init__()
        self.arsiv = arsiv
        self.hedef = hedef_dizin
        self.aktif = True
        self.toplam = 1
        self.biten = 0
        self._son = 0.0

    def _guvenli(self, ad):
        """Zip-slip koruması: arşiv içeriği hedef klasörün dışına yazamaz."""
        hedef = os.path.realpath(os.path.join(self.hedef, ad))
        kok = os.path.realpath(self.hedef)
        if hedef != kok and not hedef.startswith(kok + os.sep):
            raise ValueError(f"Güvensiz arşiv yolu: {ad}")
        return hedef

    def _akit(self, kaynak_f, yol, ad):
        with open(yol, "wb") as hedef_f:
            while True:
                if not self.aktif:
                    raise IslemIptal()
                blok = kaynak_f.read(1024 * 1024)
                if not blok:
                    break
                hedef_f.write(blok)
                self.biten += len(blok)
                simdi = time.monotonic()
                if simdi - self._son > 0.05:
                    self._son = simdi
                    self.ilerleme_sinyali.emit(min(100, int(self.biten * 100 / self.toplam)), ad,
                                               f"{boyut_yaz(self.biten)} / {boyut_yaz(self.toplam)}")

    def _zip(self):
        with zipfile.ZipFile(self.arsiv) as zf:
            uyeler = zf.infolist()
            self.toplam = max(1, sum(u.file_size for u in uyeler))
            for u in uyeler:
                if not self.aktif:
                    raise IslemIptal()
                yol = self._guvenli(u.filename)
                if u.is_dir():
                    os.makedirs(yol, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(yol), exist_ok=True)
                with zf.open(u) as kaynak_f:
                    self._akit(kaynak_f, yol, os.path.basename(u.filename))
                izin = (u.external_attr >> 16) & 0o777
                if izin:
                    try:
                        os.chmod(yol, izin)
                    except OSError:
                        pass

    def _tar(self):
        with tarfile.open(self.arsiv) as tf:
            uyeler = tf.getmembers()
            self.toplam = max(1, sum(m.size for m in uyeler if m.isfile()))
            for m in uyeler:
                if not self.aktif:
                    raise IslemIptal()
                yol = self._guvenli(m.name)
                if m.isdir():
                    os.makedirs(yol, exist_ok=True)
                elif m.isfile():
                    os.makedirs(os.path.dirname(yol), exist_ok=True)
                    kaynak_f = tf.extractfile(m)
                    if kaynak_f is not None:
                        self._akit(kaynak_f, yol, os.path.basename(m.name))
                        try:
                            os.chmod(yol, m.mode & 0o777)
                        except OSError:
                            pass
                # bağlantılar ve aygıt dosyaları güvenlik için atlanır

    def run(self):
        olusturuldu = not os.path.exists(self.hedef)
        try:
            os.makedirs(self.hedef, exist_ok=True)
            if zipfile.is_zipfile(self.arsiv):
                self._zip()
            elif tarfile.is_tarfile(self.arsiv):
                self._tar()
            else:
                raise ValueError("Desteklenmeyen arşiv türü.")
            self.ilerleme_sinyali.emit(100, "", "")
            self.bitti_sinyali.emit("tamam", "Arşiv çıkarıldı.", [])
        except IslemIptal:
            if olusturuldu:
                shutil.rmtree(self.hedef, ignore_errors=True)
            self.bitti_sinyali.emit("iptal", "Çıkarma iptal edildi.", [])
        except Exception as h:
            self.bitti_sinyali.emit("hata", str(h), [str(h)])


class BoyutHesaplayici(QThread):
    sonuc = pyqtSignal(object)   # (boyut, dosya_sayisi, klasor_sayisi, bitti_mi)

    def __init__(self, yollar):
        super().__init__()
        self.yollar = yollar
        self.aktif = True

    def run(self):
        boyut = dosya = klasor = 0
        son = time.monotonic()
        for yol in self.yollar:
            if os.path.islink(yol) or not os.path.isdir(yol):
                try:
                    boyut += os.lstat(yol).st_size
                    dosya += 1
                except OSError:
                    pass
                continue
            for kok, dizinler, dosyalar in os.walk(yol):
                if not self.aktif:
                    return
                klasor += len(dizinler)
                for f in dosyalar:
                    try:
                        boyut += os.lstat(os.path.join(kok, f)).st_size
                        dosya += 1
                    except OSError:
                        pass
                if time.monotonic() - son > 0.3:
                    son = time.monotonic()
                    self.sonuc.emit((boyut, dosya, klasor, False))
        self.sonuc.emit((boyut, dosya, klasor, True))


class AramaIsParcacigi(QThread):
    bulundu = pyqtSignal(str)
    bitti = pyqtSignal(int)

    def __init__(self, kok, desen, icerik, alt_klasor, gizli):
        super().__init__()
        self.kok = kok
        self.desen = desen.lower().strip()
        self.icerik = icerik.lower()
        self.alt_klasor = alt_klasor
        self.gizli = gizli
        self.aktif = True

    def _icerikte(self, yol):
        try:
            if os.path.getsize(yol) > 10 * 1024 * 1024:
                return False
            with open(yol, "rb") as f:
                ilk = f.read(4096)
                if b"\0" in ilk:
                    return False
                veri = ilk + f.read()
            return self.icerik in veri.decode("utf-8", errors="ignore").lower()
        except OSError:
            return False

    def run(self):
        sayac = 0
        joker = any(c in self.desen for c in "*?[")
        for kok, dizinler, dosyalar in os.walk(self.kok):
            if not self.aktif or sayac >= 3000:
                break
            if not self.gizli:
                dizinler[:] = [d for d in dizinler if not d.startswith(".")]
                dosyalar = [f for f in dosyalar if not f.startswith(".")]
            adaylar = dosyalar if self.icerik else (dizinler + dosyalar)
            for ad in adaylar:
                if not self.aktif:
                    break
                if self.desen:
                    kucuk = ad.lower()
                    eslesme = fnmatch.fnmatchcase(kucuk, self.desen) if joker else (self.desen in kucuk)
                    if not eslesme:
                        continue
                tam = os.path.join(kok, ad)
                if self.icerik and not self._icerikte(tam):
                    continue
                self.bulundu.emit(tam)
                sayac += 1
            if not self.alt_klasor:
                break
        self.bitti.emit(sayac)


class KarsilastirmaIsParcacigi(QThread):
    bitti = pyqtSignal(object)   # (farklar listesi, özdeş sayısı)

    def __init__(self, sol, sag, alt_klasor):
        super().__init__()
        self.sol = sol
        self.sag = sag
        self.alt = alt_klasor
        self.aktif = True

    def _tara(self, kok):
        sonuc = {}
        if self.alt:
            for k, _dizinler, dosyalar in os.walk(kok):
                if not self.aktif:
                    return sonuc
                for f in dosyalar:
                    tam = os.path.join(k, f)
                    try:
                        st = os.lstat(tam)
                        sonuc[os.path.relpath(tam, kok)] = (st.st_size, st.st_mtime)
                    except OSError:
                        pass
        else:
            for f in os.listdir(kok):
                tam = os.path.join(kok, f)
                if os.path.isfile(tam):
                    try:
                        st = os.lstat(tam)
                        sonuc[f] = (st.st_size, st.st_mtime)
                    except OSError:
                        pass
        return sonuc

    def run(self):
        try:
            s = self._tara(self.sol)
            g = self._tara(self.sag)
        except OSError:
            self.bitti.emit(([], 0))
            return
        farklar = []
        ozdes = 0

        def bilgi(d):
            return f"{boyut_yaz(d[0])}  {tarih_yaz(d[1])}"

        for rel in sorted(set(s) | set(g)):
            if not self.aktif:
                return
            if rel in s and rel not in g:
                farklar.append((rel, "sadece_sol", bilgi(s[rel]), "—"))
            elif rel in g and rel not in s:
                farklar.append((rel, "sadece_sag", "—", bilgi(g[rel])))
            else:
                (ss, sm), (gs, gm) = s[rel], g[rel]
                if ss == gs and abs(sm - gm) <= 2:
                    ozdes += 1
                    continue
                if sm > gm + 2:
                    durum = "sol_yeni"
                elif gm > sm + 2:
                    durum = "sag_yeni"
                else:
                    durum = "farkli"
                farklar.append((rel, durum, bilgi(s[rel]), bilgi(g[rel])))
        self.bitti.emit((farklar, ozdes))


# ======================================================================
#  İLERLEME PENCERESİ
# ======================================================================
class IslemDurumPencerem(QDialog):
    """Herhangi bir işlem iş parçacığı için yüzde gösteren durum penceresi"""
    def __init__(self, baslik, motor, ebeveyn=None):
        super().__init__(ebeveyn)
        self.setWindowTitle(baslik)
        self.setFixedSize(420, 170)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setWindowOpacity(0.0)   # kısa işlemlerde pencere göz kırpmasın

        self.motor = motor
        self._bitti = False
        self.sonuc = ("iptal", "", [])

        yerlesim = QVBoxLayout(self)
        self.bilgi_etiketi = QLabel("Öğe: -\nDurum: Hazırlanıyor...", self)
        self.bilgi_etiketi.setWordWrap(True)

        self.durum_cubugu = QProgressBar(self)
        self.durum_cubugu.setValue(0)
        self.durum_cubugu.setStyleSheet("""
            QProgressBar { border: 1px solid #bdc3c7; border-radius: 4px; text-align: center; font-weight: bold; height: 25px; }
            QProgressBar::chunk { background-color: #2ecc71; }
        """)

        self.detay_etiketi = QLabel("", self)
        self.detay_etiketi.setAlignment(Qt.AlignmentFlag.AlignRight)

        self.iptal_butonu = QPushButton("İptal Et", self)
        self.iptal_butonu.setStyleSheet("background-color: #e74c3c; color: white; font-weight: bold;")
        self.iptal_butonu.clicked.connect(self.islemi_iptal_et)

        yerlesim.addWidget(self.bilgi_etiketi)
        yerlesim.addWidget(self.durum_cubugu)
        yerlesim.addWidget(self.detay_etiketi)
        yerlesim.addWidget(self.iptal_butonu)

        motor.ilerleme_sinyali.connect(self.ilerlemeyi_guncelle)
        motor.bitti_sinyali.connect(self.islem_bitti)
        QTimer.singleShot(350, lambda: self.setWindowOpacity(1.0))
        motor.start()

    def ilerlemeyi_guncelle(self, yuzde, oge, detay):
        self.durum_cubugu.setValue(yuzde)
        self.detay_etiketi.setText(f"{detay} (Kalan: %{100 - yuzde})" if detay else "")
        if oge:
            self.bilgi_etiketi.setText(f"Öğe: {oge}\nDurum: İşleniyor...")

    def islemi_iptal_et(self):
        self.motor.aktif = False
        self.iptal_butonu.setEnabled(False)
        self.bilgi_etiketi.setText("İşlem iptal ediliyor, lütfen bekleyin...")

    def islem_bitti(self, durum, mesaj, hatalar):
        self._bitti = True
        self.sonuc = (durum, mesaj, hatalar)
        self.motor.wait()
        self.accept()

    def reject(self):
        # Esc / pencere kapatma: işlem sürüyorsa kapatmak yerine iptal iste
        if not self._bitti:
            self.islemi_iptal_et()
            return
        super().reject()


# ======================================================================
#  LİSTE GÖRÜNÜMÜ VE MODELLER
# ======================================================================
class OzelAgaçGorunumu(QTreeView):
    """Odak durumuna göre çerçeve değiştiren, çoklu seçimli, sürükle-bırak destekli liste"""
    def __init__(self, sekme):
        super().__init__(sekme)
        self.sekme = sekme
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setAlternatingRowColors(True)
        self.setSortingEnabled(True)
        self.setRootIsDecorated(False)
        self.setItemsExpandable(False)
        self.setUniformRowHeights(True)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.guncelle_stil()

    # --- odak ---
    def focusInEvent(self, etkinlik):
        super().focusInEvent(etkinlik)
        self.guncelle_stil()
        self.sekme.pencere.sekme_odaklandi(self.sekme)

    def focusOutEvent(self, etkinlik):
        super().focusOutEvent(etkinlik)
        self.guncelle_stil()

    # --- yazı boyutu ---
    def wheelEvent(self, etkinlik):
        if etkinlik.modifiers() == Qt.KeyboardModifier.ControlModifier:
            derece = etkinlik.angleDelta().y()
            if derece != 0:
                self.sekme.pencere.yazi_degistir(1 if derece > 0 else -1)
            etkinlik.accept()
        else:
            super().wheelEvent(etkinlik)

    # --- klavye ---
    def keyPressEvent(self, etkinlik):
        if etkinlik.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and \
                etkinlik.modifiers() == Qt.KeyboardModifier.NoModifier:
            self.sekme.ac()
            etkinlik.accept()
        elif etkinlik.key() == Qt.Key.Key_Backspace:
            self.sekme.yukari()
            etkinlik.accept()
        else:
            super().keyPressEvent(etkinlik)

    # --- sürükle-bırak (dışarıdan veya paneller arası) ---
    def dragEnterEvent(self, etkinlik):
        if etkinlik.mimeData().hasUrls():
            etkinlik.acceptProposedAction()
        else:
            etkinlik.ignore()

    def dragMoveEvent(self, etkinlik):
        if etkinlik.mimeData().hasUrls():
            etkinlik.acceptProposedAction()
        else:
            etkinlik.ignore()

    def dropEvent(self, etkinlik):
        if not etkinlik.mimeData().hasUrls():
            etkinlik.ignore()
            return
        yollar = [u.toLocalFile() for u in etkinlik.mimeData().urls() if u.isLocalFile()]
        hedef = self.sekme.birakma_hedefi(etkinlik.position().toPoint())
        tasi = bool(etkinlik.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        # Kaynak görünümün model üzerinde "taşıma" yapmaması için her zaman kopya olarak kabul et
        etkinlik.setDropAction(Qt.DropAction.CopyAction)
        etkinlik.accept()
        if yollar:
            # Sürükleme bitmeden modal pencere açmamak için ertele
            QTimer.singleShot(0, lambda: self.sekme.pencere.birakildi(yollar, hedef, tasi))

    # --- stil ---
    def guncelle_stil(self):
        t = tema()
        aktif = self.hasFocus()
        cerceve = t["cerceve_aktif"] if aktif else t["cerceve_pasif"]
        secim = t["secim_aktif"] if aktif else t["secim_pasif"]
        self.setStyleSheet(f"""
            QTreeView {{
                background-color: {t['arka']};
                color: {t['metin']};
                font-size: {DURUM['yazi']}pt;
                font-family: 'Liberation Sans', sans-serif;
                border: 2px solid {cerceve};
                border-radius: 4px;
            }}
            QTreeView::item:alternate {{
                background-color: {t['alt']};
            }}
            QTreeView::item:selected {{
                background-color: {secim};
                color: white;
            }}
        """)


class TurkceDosyaModeli(QFileSystemModel):
    def headerData(self, bolum, oryantasyon, rol=Qt.ItemDataRole.DisplayRole):
        if oryantasyon == Qt.Orientation.Horizontal and rol == Qt.ItemDataRole.DisplayRole:
            if bolum == 0:
                return "Adı"
            if bolum == 1:
                return "Boyut"
            if bolum == 2:
                return "Tür"
            if bolum == 3:
                return "Değiştirilme Tarihi"
        return super().headerData(bolum, oryantasyon, rol)


class OzelSiralamaModeli(QSortFilterProxyModel):
    """'..' en üstte, isteğe bağlı klasörler önce, boyut/tarih doğru sıralama, anlık arama filtresi"""
    def __init__(self):
        super().__init__()
        self.kok_yol = ""
        self.arama = ""
        self.klasorler_once = True
        self.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

    def arama_ayarla(self, metin):
        self.arama = metin.lower().strip()
        self.invalidateFilter()

    def yeniden_sirala(self):
        self.invalidate()

    def filterAcceptsRow(self, satir, ust):
        if not self.arama:
            return True
        kaynak = self.sourceModel()
        if kaynak.filePath(ust) != self.kok_yol:
            return True   # sadece görüntülenen klasörün öğeleri süzülür
        ad = kaynak.fileName(kaynak.index(satir, 0, ust))
        if ad == "..":
            return True
        ad = ad.lower()
        if any(c in self.arama for c in "*?["):
            return fnmatch.fnmatchcase(ad, self.arama)
        return self.arama in ad

    def lessThan(self, sol, sag):
        m = self.sourceModel()
        sol_ad = m.fileName(sol)
        sag_ad = m.fileName(sag)
        artan = self.sortOrder() == Qt.SortOrder.AscendingOrder

        if sol_ad == "..":
            return artan
        if sag_ad == "..":
            return not artan

        sol_klasor = m.isDir(sol)
        sag_klasor = m.isDir(sag)
        if self.klasorler_once:
            if sol_klasor and not sag_klasor:
                return artan
            if not sol_klasor and sag_klasor:
                return not artan

        kolon = sol.column()
        if kolon == 1:
            a, b = m.size(sol), m.size(sag)
            if a != b:
                return a < b
        elif kolon == 2:
            a, b = m.type(sol).lower(), m.type(sag).lower()
            if a != b:
                return a < b
        elif kolon == 3:
            a, b = m.lastModified(sol), m.lastModified(sag)
            if a != b:
                return a < b
        return sol_ad.casefold() < sag_ad.casefold()


# ======================================================================
#  GÖSTERİCİ, ÖNİZLEME, ÖZELLİKLER, ARAMA, KARŞILAŞTIRMA PENCERELERİ
# ======================================================================
class DosyaGostericiPencerem(QDialog):
    def __init__(self, dosya_yolu, ebeveyn=None):
        super().__init__(ebeveyn)
        dosya_adi = os.path.basename(dosya_yolu)
        self.setWindowTitle(f"AkePardus Gösterici - {dosya_adi}")
        self.resize(760, 540)
        yerlesim = QVBoxLayout(self)

        uzanti = os.path.splitext(dosya_yolu)[1].lower()
        if not os.path.isfile(dosya_yolu):
            self._metin_ekle(yerlesim, "Bu öğe normal bir dosya değil.")
            return

        if uzanti in RESIM_UZANTILARI:
            pix = QPixmap(dosya_yolu)
            if not pix.isNull():
                etiket = QLabel()
                etiket.setPixmap(pix)
                etiket.setAlignment(Qt.AlignmentFlag.AlignCenter)
                kaydirma = QScrollArea()
                kaydirma.setWidget(etiket)
                kaydirma.setWidgetResizable(True)
                yerlesim.addWidget(kaydirma)
                self.setWindowTitle(f"AkePardus Gösterici - {dosya_adi} ({pix.width()}x{pix.height()})")
                return

        try:
            with open(dosya_yolu, "rb") as f:
                veri = f.read(2 * 1024 * 1024 + 1)
            kesildi = len(veri) > 2 * 1024 * 1024
            veri = veri[:2 * 1024 * 1024]
            if b"\0" in veri[:4096]:
                metin = "(İkili dosya — ilk 4 KB onaltılık gösteriliyor)\n\n" + hex_goster(veri[:4096])
            else:
                metin = veri.decode("utf-8", errors="replace")
                if kesildi:
                    metin += "\n\n--- Dosya büyük olduğu için ilk 2 MB gösterildi ---"
        except Exception as hata:
            metin = f"Dosya okunurken bir hata oluştu:\n{hata}"
        self._metin_ekle(yerlesim, metin)

    def _metin_ekle(self, yerlesim, metin):
        alan = QTextEdit(self)
        alan.setReadOnly(True)
        alan.setFont(QFont("Monospace", 10))
        alan.setPlainText(metin)
        yerlesim.addWidget(alan)


class OnizlemePaneli(QWidget):
    """Seçili dosyanın hızlı önizlemesi (resim / metin / klasör bilgisi)"""
    def __init__(self, ebeveyn=None):
        super().__init__(ebeveyn)
        self.setMinimumWidth(220)
        yer = QVBoxLayout(self)
        yer.setContentsMargins(4, 0, 0, 0)
        self.baslik = QLabel("Önizleme")
        self.baslik.setWordWrap(True)
        self.baslik.setStyleSheet("font-weight: bold;")
        self.resim = QLabel()
        self.resim.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.resim.hide()
        self.metin = QTextEdit()
        self.metin.setReadOnly(True)
        self.metin.setFont(QFont("Monospace", 9))
        yer.addWidget(self.baslik)
        yer.addWidget(self.resim)
        yer.addWidget(self.metin, 1)

    def goster(self, yol):
        self.resim.hide()
        self.metin.show()
        self.metin.clear()
        if not yol or not os.path.lexists(yol):
            self.baslik.setText("Önizleme")
            return
        ad = os.path.basename(yol)
        try:
            if os.path.isdir(yol):
                self.baslik.setText(f"📁 {ad}")
                self.metin.setPlainText(f"Klasör\n{len(os.listdir(yol))} öğe")
                return
            if not os.path.isfile(yol):
                self.baslik.setText(ad)
                self.metin.setPlainText("Özel dosya türü (önizleme yok)")
                return
            boyut = os.path.getsize(yol)
            self.baslik.setText(f"{ad}\n{boyut_yaz(boyut)}")
            if os.path.splitext(yol)[1].lower() in RESIM_UZANTILARI:
                okuyucu = QImageReader(yol)
                okuyucu.setAutoTransform(True)
                boy = okuyucu.size()
                if boy.isValid():
                    boy.scale(max(120, self.width() - 20), 260, Qt.AspectRatioMode.KeepAspectRatio)
                    okuyucu.setScaledSize(boy)
                resim = okuyucu.read()
                if not resim.isNull():
                    self.resim.setPixmap(QPixmap.fromImage(resim))
                    self.resim.show()
                    self.metin.hide()
                    return
            with open(yol, "rb") as f:
                veri = f.read(20000)
            if b"\0" in veri[:4096]:
                self.metin.setPlainText("(İkili dosya — önizleme yok)")
            else:
                self.metin.setPlainText(veri.decode("utf-8", errors="replace"))
        except OSError as h:
            self.metin.setPlainText(str(h))


class OzelliklerPencere(QDialog):
    """Boyut (klasörler için arka planda), tarihler, sahip ve izin (chmod) düzenleme"""
    def __init__(self, yollar, ebeveyn=None):
        super().__init__(ebeveyn)
        self.yollar = yollar
        self.setWindowTitle("Özellikler")
        self.setMinimumWidth(430)
        yer = QVBoxLayout(self)
        izgara = QGridLayout()
        yer.addLayout(izgara)

        satirlar = []
        tek = len(yollar) == 1
        self.izin_kutulari = []
        st = None
        if tek:
            yol = yollar[0]
            try:
                st = os.lstat(yol)
            except OSError as h:
                st = None
                satirlar.append(("Hata", str(h)))
            satirlar.append(("Ad", os.path.basename(yol) or yol))
            satirlar.append(("Konum", os.path.dirname(yol) or "/"))
            if os.path.islink(yol):
                tur = f"Sembolik bağlantı → {os.readlink(yol)}"
            elif os.path.isdir(yol):
                tur = "Klasör"
            else:
                uz = os.path.splitext(yol)[1]
                tur = f"{uz[1:].upper()} dosyası" if uz else "Dosya"
            satirlar.append(("Tür", tur))
        else:
            satirlar.append(("Seçili öğe", f"{len(yollar)} öğe"))
            satirlar.append(("Konum", os.path.dirname(yollar[0]) or "/"))

        satir_no = 0
        for etiket, deger in satirlar:
            self._satir(izgara, satir_no, etiket, deger)
            satir_no += 1

        self.boyut_etiketi = QLabel("Hesaplanıyor...")
        self.boyut_etiketi.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        izgara.addWidget(self._kalin("Boyut"), satir_no, 0)
        izgara.addWidget(self.boyut_etiketi, satir_no, 1)
        satir_no += 1

        if tek and st is not None:
            self._satir(izgara, satir_no, "Değiştirilme", tarih_yaz(st.st_mtime)); satir_no += 1
            self._satir(izgara, satir_no, "Erişim", tarih_yaz(st.st_atime)); satir_no += 1
            self._satir(izgara, satir_no, "Durum değişimi", tarih_yaz(st.st_ctime)); satir_no += 1
            sahip = grup = "-"
            try:
                sahip = pwd.getpwuid(st.st_uid).pw_name if pwd else str(st.st_uid)
            except KeyError:
                sahip = str(st.st_uid)
            try:
                grup = grp.getgrgid(st.st_gid).gr_name if grp else str(st.st_gid)
            except KeyError:
                grup = str(st.st_gid)
            self._satir(izgara, satir_no, "Sahip / Grup", f"{sahip} / {grup}"); satir_no += 1

            yer.addWidget(self._kalin("İzinler"))
            izin_izgara = QGridLayout()
            yer.addLayout(izin_izgara)
            baslik = ["", "Oku", "Yaz", "Çalıştır"]
            for j, b in enumerate(baslik):
                izin_izgara.addWidget(QLabel(b), 0, j)
            bitler = [
                ("Sahip", (stat_modul.S_IRUSR, stat_modul.S_IWUSR, stat_modul.S_IXUSR)),
                ("Grup", (stat_modul.S_IRGRP, stat_modul.S_IWGRP, stat_modul.S_IXGRP)),
                ("Diğer", (stat_modul.S_IROTH, stat_modul.S_IWOTH, stat_modul.S_IXOTH)),
            ]
            self.izin_bitleri = []
            for i, (ad, uclu) in enumerate(bitler, start=1):
                izin_izgara.addWidget(QLabel(ad), i, 0)
                for j, bit in enumerate(uclu, start=1):
                    kutu = QCheckBox()
                    kutu.setChecked(bool(st.st_mode & bit))
                    izin_izgara.addWidget(kutu, i, j)
                    self.izin_kutulari.append((kutu, bit))
            self.mod_etiketi = QLabel(f"Sekizlik: {oct(st.st_mode & 0o777)[2:]}")
            yer.addWidget(self.mod_etiketi)
            uygula = QPushButton("İzinleri Uygula")
            uygula.clicked.connect(self.izinleri_uygula)
            yer.addWidget(uygula)

        kapat = QPushButton("Kapat")
        kapat.clicked.connect(self.accept)
        yer.addWidget(kapat)

        self.hesap = BoyutHesaplayici(yollar)
        self.hesap.sonuc.connect(self.boyut_geldi)
        self.hesap.start()

    def _kalin(self, metin):
        e = QLabel(metin + ":")
        e.setStyleSheet("font-weight: bold;")
        return e

    def _satir(self, izgara, no, etiket, deger):
        izgara.addWidget(self._kalin(etiket), no, 0)
        d = QLabel(str(deger))
        d.setWordWrap(True)
        d.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        izgara.addWidget(d, no, 1)

    def boyut_geldi(self, sonuc):
        boyut, dosya, klasor, bitti = sonuc
        metin = f"{boyut_yaz(boyut)} ({boyut:,} bayt)".replace(",", ".")
        if dosya > 1 or klasor > 0:
            metin += f" — {dosya} dosya, {klasor} klasör"
        if not bitti:
            metin += " …hesaplanıyor"
        self.boyut_etiketi.setText(metin)

    def izinleri_uygula(self):
        yol = self.yollar[0]
        try:
            mod = os.lstat(yol).st_mode & ~0o777
            for kutu, bit in self.izin_kutulari:
                if kutu.isChecked():
                    mod |= bit
            os.chmod(yol, mod)
            self.mod_etiketi.setText(f"Sekizlik: {oct(mod & 0o777)[2:]} (uygulandı)")
        except OSError as h:
            QMessageBox.critical(self, "Hata", f"İzinler değiştirilemedi:\n{h}")

    def done(self, kod):
        self.hesap.aktif = False
        self.hesap.wait()
        super().done(kod)


class AramaPencere(QDialog):
    """Alt+F7: ada (joker destekli) veya dosya içeriğine göre arama"""
    def __init__(self, baslangic_dizin, pencere):
        super().__init__(pencere)
        self.pencere = pencere
        self.motor = None
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Dosya Ara")
        self.resize(640, 480)
        yer = QVBoxLayout(self)

        izgara = QGridLayout()
        self.dizin_kutusu = QLineEdit(baslangic_dizin)
        self.ad_kutusu = QLineEdit()
        self.ad_kutusu.setPlaceholderText("örn: *.py veya rapor")
        self.icerik_kutusu = QLineEdit()
        self.icerik_kutusu.setPlaceholderText("(isteğe bağlı) dosya içinde geçen metin")
        izgara.addWidget(QLabel("Klasör:"), 0, 0)
        izgara.addWidget(self.dizin_kutusu, 0, 1)
        izgara.addWidget(QLabel("Ad:"), 1, 0)
        izgara.addWidget(self.ad_kutusu, 1, 1)
        izgara.addWidget(QLabel("İçerik:"), 2, 0)
        izgara.addWidget(self.icerik_kutusu, 2, 1)
        yer.addLayout(izgara)

        secenekler = QHBoxLayout()
        self.alt_kutusu = QCheckBox("Alt klasörler")
        self.alt_kutusu.setChecked(True)
        self.gizli_kutusu = QCheckBox("Gizli dosyalar")
        self.gizli_kutusu.setChecked(pencere.gizli_goster)
        self.ara_butonu = QPushButton("🔍 Ara")
        self.ara_butonu.clicked.connect(self.ara)
        self.durdur_butonu = QPushButton("⏹ Durdur")
        self.durdur_butonu.setEnabled(False)
        self.durdur_butonu.clicked.connect(self.durdur)
        secenekler.addWidget(self.alt_kutusu)
        secenekler.addWidget(self.gizli_kutusu)
        secenekler.addStretch(1)
        secenekler.addWidget(self.ara_butonu)
        secenekler.addWidget(self.durdur_butonu)
        yer.addLayout(secenekler)

        self.liste = QListWidget()
        self.liste.itemDoubleClicked.connect(self.sonuca_git)
        yer.addWidget(self.liste, 1)
        self.durum = QLabel("Hazır. Sonuca çift tıklayınca ana pencerede açılır.")
        yer.addWidget(self.durum)

        self.ad_kutusu.returnPressed.connect(self.ara)
        self.icerik_kutusu.returnPressed.connect(self.ara)
        self.ad_kutusu.setFocus()

    def ara(self):
        if self.motor and self.motor.isRunning():
            return
        kok = os.path.expanduser(self.dizin_kutusu.text().strip())
        if not os.path.isdir(kok):
            self.durum.setText("⚠️ Geçerli bir klasör girin.")
            return
        if not self.ad_kutusu.text().strip() and not self.icerik_kutusu.text().strip():
            self.durum.setText("⚠️ Ad veya içerik girin.")
            return
        self.liste.clear()
        self.durum.setText("Aranıyor...")
        self.ara_butonu.setEnabled(False)
        self.durdur_butonu.setEnabled(True)
        self.motor = AramaIsParcacigi(kok, self.ad_kutusu.text(), self.icerik_kutusu.text(),
                                      self.alt_kutusu.isChecked(), self.gizli_kutusu.isChecked())
        self.motor.bulundu.connect(self.sonuc_ekle)
        self.motor.bitti.connect(self.arama_bitti)
        self.motor.start()

    def sonuc_ekle(self, yol):
        oge = QListWidgetItem(yol)
        oge.setData(Qt.ItemDataRole.UserRole, yol)
        self.liste.addItem(oge)
        self.durum.setText(f"Aranıyor... {self.liste.count()} sonuç")

    def arama_bitti(self, sayi):
        self.ara_butonu.setEnabled(True)
        self.durdur_butonu.setEnabled(False)
        self.durum.setText(f"Tamamlandı: {sayi} sonuç" + (" (üst sınır 3000)" if sayi >= 3000 else ""))

    def durdur(self):
        if self.motor:
            self.motor.aktif = False

    def sonuca_git(self, oge):
        self.pencere.dosyaya_git(oge.data(Qt.ItemDataRole.UserRole))

    def done(self, kod):
        if self.motor:
            self.motor.aktif = False
            self.motor.wait()
        super().done(kod)


class KarsilastirmaPencere(QDialog):
    """İki panelin klasörünü karşılaştırır ve tek yönlü eşitleme yapar"""
    DURUMLAR = {
        "sadece_sol": "Sadece solda",
        "sadece_sag": "Sadece sağda",
        "sol_yeni": "Sol daha yeni",
        "sag_yeni": "Sağ daha yeni",
        "farkli": "Farklı (boyut)",
    }

    def __init__(self, sol, sag, pencere):
        super().__init__(pencere)
        self.pencere = pencere
        self.sol = sol
        self.sag = sag
        self.farklar = []
        self.motor = None
        self.setWindowTitle("Panelleri Karşılaştır")
        self.resize(900, 520)
        yer = QVBoxLayout(self)
        yer.addWidget(QLabel(f"Sol:  {sol}\nSağ: {sag}"))

        ust = QHBoxLayout()
        self.alt_kutusu = QCheckBox("Alt klasörler dahil")
        self.alt_kutusu.setChecked(True)
        yenile = QPushButton("🔄 Yeniden Tara")
        yenile.clicked.connect(self.tara)
        ust.addWidget(self.alt_kutusu)
        ust.addStretch(1)
        ust.addWidget(yenile)
        yer.addLayout(ust)

        self.tablo = QTableWidget(0, 4)
        self.tablo.setHorizontalHeaderLabels(["Dosya", "Durum", "Sol", "Sağ"])
        self.tablo.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tablo.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tablo.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tablo.setColumnWidth(1, 120)
        self.tablo.setColumnWidth(2, 190)
        self.tablo.setColumnWidth(3, 190)
        yer.addWidget(self.tablo, 1)

        self.ozet = QLabel("Taranıyor...")
        yer.addWidget(self.ozet)

        alt = QHBoxLayout()
        sag_buton = QPushButton("→ Sağa Eşitle (yeni/eksik olanları kopyala)")
        sag_buton.clicked.connect(lambda: self.esitle("sag"))
        sol_buton = QPushButton("← Sola Eşitle (yeni/eksik olanları kopyala)")
        sol_buton.clicked.connect(lambda: self.esitle("sol"))
        kapat = QPushButton("Kapat")
        kapat.clicked.connect(self.accept)
        alt.addWidget(sol_buton)
        alt.addWidget(sag_buton)
        alt.addStretch(1)
        alt.addWidget(kapat)
        yer.addLayout(alt)
        self.tara()

    def tara(self):
        if self.motor and self.motor.isRunning():
            return
        self.ozet.setText("Taranıyor...")
        self.tablo.setRowCount(0)
        self.motor = KarsilastirmaIsParcacigi(self.sol, self.sag, self.alt_kutusu.isChecked())
        self.motor.bitti.connect(self.tarama_bitti)
        self.motor.start()

    def tarama_bitti(self, sonuc):
        self.farklar, ozdes = sonuc
        self.tablo.setRowCount(len(self.farklar))
        for i, (rel, durum, s, g) in enumerate(self.farklar):
            for j, metin in enumerate((rel, self.DURUMLAR.get(durum, durum), s, g)):
                self.tablo.setItem(i, j, QTableWidgetItem(metin))
        self.ozet.setText(f"{len(self.farklar)} fark, {ozdes} özdeş dosya.")

    def esitle(self, yon):
        if yon == "sag":
            turler = ("sadece_sol", "sol_yeni")
            kaynak_kok, hedef_kok = self.sol, self.sag
        else:
            turler = ("sadece_sag", "sag_yeni")
            kaynak_kok, hedef_kok = self.sag, self.sol
        # Hedefte aynı adlı bir klasör varsa eşitleme onu silmesin
        secilen = [f for f in self.farklar if f[1] in turler
                   and not os.path.isdir(os.path.join(hedef_kok, f[0]))]
        if not secilen:
            QMessageBox.information(self, "Eşitle", "Kopyalanacak dosya yok.")
            return
        onay = QMessageBox.question(
            self, "Eşitleme Onayı",
            f"{len(secilen)} dosya şuraya kopyalanacak:\n{hedef_kok}\n\n(Daha eski/farklı dosyaların üzerine yazılır.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if onay != QMessageBox.StandardButton.Yes:
            return
        plan = [(os.path.join(kaynak_kok, rel), os.path.join(hedef_kok, rel)) for rel, *_ in secilen]
        self.pencere.plan_calistir(plan, "kopyala", self)
        self.tara()

    def done(self, kod):
        if self.motor:
            self.motor.aktif = False
            self.motor.wait()
        super().done(kod)


# ======================================================================
#  SEKME (tek bir klasör görünümü) VE SEKMELİ PANEL
# ======================================================================
class Sekme(QWidget):
    def __init__(self, pencere, model, yol):
        super().__init__()
        self.pencere = pencere
        self.model = model
        self.panel = None
        self.dizin = yol
        self.gecmis = []
        self.gecmis_i = -1

        self.proxy = OzelSiralamaModeli()
        self.proxy.setSourceModel(model)
        self.proxy.klasorler_once = pencere.klasorler_once

        yer = QVBoxLayout(self)
        yer.setContentsMargins(0, 0, 0, 0)

        # --- üst düğmeler ---
        butonlar = QHBoxLayout()
        self.geri_btn = self._buton("◀", "Geri (Alt+Sol)", self.geri)
        self.ileri_btn = self._buton("▶", "İleri (Alt+Sağ)", self.ileri)
        self.yukari_btn = self._buton("⬆", "Üst klasör (Backspace)", self.yukari)
        ev_btn = self._buton("🏠 Ev", "Ev klasörü", lambda: self.git(QDir.homePath()))
        kok_btn = self._buton("💻 Kök", "Kök dizin", lambda: self.git(QDir.rootPath()))
        self.yer_btn = QPushButton("⭐")
        self.yer_btn.setToolTip("Yer imleri")
        self.yer_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.yer_menu = QMenu(self)
        self.yer_menu.aboutToShow.connect(lambda: self.pencere.yer_imi_menusu_doldur(self.yer_menu, self))
        self.yer_btn.setMenu(self.yer_menu)
        self.disk_btn = QPushButton("💽")
        self.disk_btn.setToolTip("Diskler / USB")
        self.disk_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.disk_menu = QMenu(self)
        self.disk_menu.aboutToShow.connect(lambda: self.pencere.disk_menusu_doldur(self.disk_menu, self))
        self.disk_btn.setMenu(self.disk_menu)
        for b in (self.geri_btn, self.ileri_btn, self.yukari_btn, ev_btn, kok_btn, self.yer_btn, self.disk_btn):
            butonlar.addWidget(b)
        yer.addLayout(butonlar)

        # --- adres çubuğu ve arama ---
        self.adres = QLineEdit(yol)
        self.adres.setToolTip("Yolu yazıp Enter'a basın (Ctrl+L)")
        self.adres.returnPressed.connect(self.adrese_git)
        self.arama = QLineEdit()
        self.arama.setPlaceholderText("🔍 Bu klasörde anlık ara... (* ve ? kullanılabilir)")
        self.arama.setClearButtonEnabled(True)
        self.arama.textChanged.connect(self.proxy.arama_ayarla)
        yer.addWidget(self.adres)
        yer.addWidget(self.arama)

        # --- liste ---
        self.agac = OzelAgaçGorunumu(self)
        self.agac.setModel(self.proxy)
        self.agac.header().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.agac.setColumnWidth(0, 260)
        self.agac.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.agac.doubleClicked.connect(self.ac)
        self.agac.customContextMenuRequested.connect(self._baglam_istegi)
        self.agac.selectionModel().selectionChanged.connect(lambda *_: self.pencere.secim_degisti(self))
        self.agac.selectionModel().currentChanged.connect(lambda *_: self.pencere.secim_degisti(self))
        yer.addWidget(self.agac, 1)

        self.stil_yenile()

    # --- yardımcılar ---
    def _buton(self, metin, ipucu, fonk):
        b = QPushButton(metin)
        b.setToolTip(ipucu)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(lambda checked=False, f=fonk: f())
        return b

    def stil_yenile(self):
        t = tema()
        self.adres.setStyleSheet(
            f"background-color: {t['yol_arka']}; color: {t['yol_metin']}; padding: 5px; font-weight: bold;")
        self.agac.guncelle_stil()

    def baslik(self):
        ad = os.path.basename(self.dizin.rstrip(os.sep))
        return (ad or os.sep)[:22]

    def _baglam_istegi(self, konum):
        self.pencere.baglam_menusu(self, self.agac.viewport().mapToGlobal(konum), self.agac.indexAt(konum))

    # --- gezinme ---
    def git(self, yol, kaydet=True):
        yol = os.path.abspath(os.path.expanduser(yol))
        if not os.path.isdir(yol):
            self.pencere.bildirim_goster("⚠️ Klasör bulunamadı", "uyari")
            return False
        if not os.access(yol, os.R_OK | os.X_OK):
            self.pencere.bildirim_goster("⛔ Bu klasöre erişim izniniz yok", "uyari")
            return False
        self.arama.clear()
        self.dizin = yol
        self.proxy.kok_yol = yol
        self.agac.setRootIndex(self.proxy.mapFromSource(self.model.index(yol)))
        self.proxy.arama_ayarla("")
        self.adres.setText(yol)
        if kaydet:
            del self.gecmis[self.gecmis_i + 1:]
            if not self.gecmis or self.gecmis[-1] != yol:
                self.gecmis.append(yol)
            self.gecmis_i = len(self.gecmis) - 1
        self.geri_btn.setEnabled(self.gecmis_i > 0)
        self.ileri_btn.setEnabled(self.gecmis_i < len(self.gecmis) - 1)
        self.pencere.sekme_dizin_degisti(self)
        return True

    def geri(self):
        if self.gecmis_i > 0:
            self.gecmis_i -= 1
            self.git(self.gecmis[self.gecmis_i], kaydet=False)

    def ileri(self):
        if self.gecmis_i < len(self.gecmis) - 1:
            self.gecmis_i += 1
            self.git(self.gecmis[self.gecmis_i], kaydet=False)

    def yukari(self):
        ust = os.path.dirname(self.dizin)
        if ust and ust != self.dizin:
            eski = self.dizin
            if self.git(ust):
                QTimer.singleShot(250, lambda: self.dosya_sec(eski))

    def adrese_git(self):
        metin = self.adres.text().strip()
        if not metin:
            self.adres.setText(self.dizin)
            return
        yol = os.path.abspath(os.path.expanduser(metin))
        if os.path.isdir(yol):
            self.git(yol)
        elif os.path.isfile(yol):
            if self.git(os.path.dirname(yol)):
                QTimer.singleShot(250, lambda: self.dosya_sec(yol))
        else:
            self.pencere.bildirim_goster("⚠️ Geçersiz yol", "uyari")
            self.adres.setText(self.dizin)
        self.agac.setFocus()

    def ac(self, proxy_idx=None):
        if proxy_idx is None or isinstance(proxy_idx, bool):
            proxy_idx = self.agac.currentIndex()
        if not proxy_idx.isValid():
            return
        kaynak = self.proxy.mapToSource(proxy_idx)
        ad = self.model.fileName(kaynak)
        yol = self.model.filePath(kaynak)
        if ad == "..":
            self.yukari()
        elif self.model.isDir(kaynak):
            self.git(yol)
        elif os.path.isfile(yol):
            self.pencere.dosya_ac(yol)

    def dosya_sec(self, yol):
        idx = self.proxy.mapFromSource(self.model.index(yol))
        if idx.isValid():
            self.agac.setCurrentIndex(idx)
            self.agac.scrollTo(idx)

    # --- seçim ---
    def gecerli_yol(self):
        idx = self.agac.currentIndex()
        if not idx.isValid():
            return None
        kaynak = self.proxy.mapToSource(idx)
        if self.model.fileName(kaynak) == "..":
            return None
        return self.model.filePath(kaynak)

    def secili_yollar(self):
        yollar = []
        for idx in self.agac.selectionModel().selectedIndexes():
            if idx.column() != 0:
                continue
            kaynak = self.proxy.mapToSource(idx)
            if self.model.fileName(kaynak) == "..":
                continue
            yol = self.model.filePath(kaynak)
            if yol not in yollar:
                yollar.append(yol)
        if not yollar:
            gecerli = self.gecerli_yol()
            if gecerli:
                yollar.append(gecerli)
        return yollar

    def oge_sayisi(self):
        n = self.proxy.rowCount(self.agac.rootIndex())
        if self.dizin != os.sep:
            n -= 1   # '..' satırı
        return max(0, n)

    def birakma_hedefi(self, konum):
        idx = self.agac.indexAt(konum)
        if idx.isValid():
            kaynak = self.proxy.mapToSource(idx)
            ad = self.model.fileName(kaynak)
            if ad == "..":
                return os.path.dirname(self.dizin) or self.dizin
            if self.model.isDir(kaynak):
                return self.model.filePath(kaynak)
        return self.dizin


class SekmeliPanel(QTabWidget):
    def __init__(self, pencere):
        super().__init__()
        self.pencere = pencere
        self.setTabsClosable(True)
        self.setMovable(True)
        self.setDocumentMode(True)
        self.tabCloseRequested.connect(lambda i: pencere.sekme_kapat(self, i))
        self.currentChanged.connect(lambda i: pencere.sekme_degisti(self))
        yeni = QPushButton("＋")
        yeni.setToolTip("Yeni sekme (Ctrl+T)")
        yeni.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        yeni.setMaximumWidth(30)
        yeni.clicked.connect(lambda checked=False: pencere.yeni_sekme(self))
        self.setCornerWidget(yeni, Qt.Corner.TopRightCorner)


# ======================================================================
#  ANA PENCERE
# ======================================================================
class AkePardusDosyaYöneticisi(QMainWindow):
    def __init__(self):
        super().__init__()
        self.hazir = False
        self.aktif_panel = None
        self.arama_penceresi = None
        self.setWindowTitle("AkePardusDosyaYöneticisi")
        self.resize(1250, 740)
        self.setWindowIcon(QIcon.fromTheme("system-file-manager"))
        self.ayarlar = QSettings("AkeYazilim", "AkePardusDosyaYöneticisi")

        # --- kayıtlı ayarlar ---
        DURUM["tema"] = self._json_oku("tema", "acik") if self._json_oku("tema", "acik") in TEMALAR else "acik"
        yazi = self._json_oku("yazi_boyutu", 10)
        DURUM["yazi"] = yazi if isinstance(yazi, int) and 8 <= yazi <= 24 else 10
        self.gizli_goster = bool(self._json_oku("gizli", False))
        self.klasorler_once = bool(self._json_oku("klasorler_once", True))
        yer_imleri = self._json_oku("yer_imleri", [])
        self.yer_imleri = [y for y in yer_imleri if isinstance(y, str)] if isinstance(yer_imleri, list) else []
        self.sutun_durumu = self._json_oku("sutun_durumu", None)

        self.dosya_modeli = TurkceDosyaModeli()
        self.filtre_uygula()
        self.dosya_modeli.setRootPath(QDir.rootPath())

        self.arayuz_olustur()
        self.menu_olustur()
        self.sekmeleri_yukle()
        self.tema_uygula()

        geometri = self._json_oku("geometri", None)
        if isinstance(geometri, str):
            self.restoreGeometry(QByteArray.fromBase64(geometri.encode()))
        boyutlar = self._json_oku("ayrac_boyutlari", None)
        if isinstance(boyutlar, list) and len(boyutlar) == 3 and all(isinstance(b, int) for b in boyutlar):
            self.panel_ayraci.setSizes(boyutlar)

        self.hazir = True
        self.aktif_panel = self.sol_panel
        s = self.aktif_sekme()
        if s:
            s.agac.setFocus()
        self.disk_bilgisini_guncelle()
        self.durum_guncelle()

    # ------------------------------------------------------------------
    #  Ayarlar
    # ------------------------------------------------------------------
    def _json_oku(self, anahtar, varsayilan):
        try:
            return json.loads(self.ayarlar.value(anahtar, ""))
        except (ValueError, TypeError):
            return varsayilan

    def _json_yaz(self, anahtar, deger):
        self.ayarlar.setValue(anahtar, json.dumps(deger))

    def ayarlari_kaydet(self):
        self._json_yaz("tema", DURUM["tema"])
        self._json_yaz("yazi_boyutu", DURUM["yazi"])
        self._json_yaz("gizli", self.gizli_goster)
        self._json_yaz("klasorler_once", self.klasorler_once)
        self._json_yaz("yer_imleri", self.yer_imleri)
        self._json_yaz("onizleme", self.onizleme.isVisible())
        self._json_yaz("geometri", bytes(self.saveGeometry().toBase64()).decode())
        self._json_yaz("ayrac_boyutlari", self.panel_ayraci.sizes())
        for panel, anahtar in ((self.sol_panel, "sol"), (self.sag_panel, "sag")):
            self._json_yaz(f"{anahtar}_sekmeler", [panel.widget(i).dizin for i in range(panel.count())])
            self._json_yaz(f"{anahtar}_aktif", panel.currentIndex())
        s = self.aktif_sekme()
        if s:
            self._json_yaz("sutun_durumu", bytes(s.agac.header().saveState().toBase64()).decode())

    # ------------------------------------------------------------------
    #  Arayüz
    # ------------------------------------------------------------------
    def filtre_uygula(self):
        filtre = QDir.Filter.AllEntries | QDir.Filter.NoDot
        if self.gizli_goster:
            filtre |= QDir.Filter.Hidden
        self.dosya_modeli.setFilter(filtre)

    def arayuz_olustur(self):
        ana_yerlesim = QVBoxLayout()

        self.sol_panel = SekmeliPanel(self)
        self.sag_panel = SekmeliPanel(self)
        self.onizleme = OnizlemePaneli()

        self.panel_ayraci = QSplitter(Qt.Orientation.Horizontal)
        self.panel_ayraci.setChildrenCollapsible(False)
        self.panel_ayraci.addWidget(self.sol_panel)
        self.panel_ayraci.addWidget(self.sag_panel)
        self.panel_ayraci.addWidget(self.onizleme)
        self.panel_ayraci.setSizes([575, 575, 0])
        self.onizleme.hide()

        # --- disk alanı ---
        self.disk_bilgi_etiketi = QLabel("Disk: Hesaplanıyor...")
        self.disk_bilgi_etiketi.setStyleSheet("font-weight: bold;")
        self.disk_ilerleme_cubuğu = QProgressBar()
        self.disk_ilerleme_cubuğu.setMaximumHeight(15)
        self.disk_ilerleme_cubuğu.setTextVisible(True)
        self.disk_ilerleme_cubuğu.setStyleSheet("""
            QProgressBar { border: 1px solid #bbb; border-radius: 3px; text-align: center; font-size: 10px; font-weight: bold; }
            QProgressBar::chunk { background-color: #2980b9; width: 10px; }
        """)
        disk_yerlesimi = QHBoxLayout()
        disk_yerlesimi.addWidget(self.disk_bilgi_etiketi, 3)
        disk_yerlesimi.addWidget(self.disk_ilerleme_cubuğu, 1)

        # --- alt fonksiyon tuşları ---
        fonksiyon_cubugu = QHBoxLayout()
        tus_listesi = [
            ("F2 Adlandır", self.f2_adlandir),
            ("F3 Göster", self.f3_goster),
            ("F4 Düzenle", self.f4_duzenle),
            ("F5 Kopyala", self.f5_kopyala),
            ("F6 Taşı", self.f6_tasi),
            ("F7 Klasör", self.f7_klasor_ac),
            ("F8 Sil", self.f8_sil),
            ("F9 Zip", self.f9_arsivle),
            ("F10 Terminal", self.terminal_ac_aktif),
            ("🔍 Ara", self.arama_ac),
            ("⚖ Karşılaştır", self.karsilastir),
            ("🔗 Eşitle", self.pencereleri_esitle),
            ("Çıkış", self.close),
        ]
        for metin, fonksiyon in tus_listesi:
            buton = QPushButton(metin)
            buton.clicked.connect(lambda checked=False, f=fonksiyon: f())
            if "Eşitle" in metin:
                buton.setStyleSheet("background-color: #2c3e50; color: white; font-weight: bold;")
            buton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            fonksiyon_cubugu.addWidget(buton)

        ana_yerlesim.addWidget(self.panel_ayraci, 1)
        ana_yerlesim.addLayout(disk_yerlesimi)
        ana_yerlesim.addLayout(fonksiyon_cubugu)

        merkezi_govde = QWidget()
        merkezi_govde.setLayout(ana_yerlesim)
        self.setCentralWidget(merkezi_govde)
        self.statusBar().showMessage("Hazır")

    def _eylem(self, metin, kisayol, fonk, menu=None, kontrol=False, isaretli=False):
        eylem = QAction(metin, self)
        if kisayol:
            if isinstance(kisayol, (list, tuple)):
                eylem.setShortcuts([QKeySequence(k) for k in kisayol])
            else:
                eylem.setShortcut(QKeySequence(kisayol))
        if kontrol:
            eylem.setCheckable(True)
            eylem.setChecked(isaretli)
            eylem.triggered.connect(lambda durum, f=fonk: f(durum))
        else:
            eylem.triggered.connect(lambda checked=False, f=fonk: f())
        self.addAction(eylem)
        if menu is not None:
            menu.addAction(eylem)
        return eylem

    def menu_olustur(self):
        cubuk = self.menuBar()
        dosya = cubuk.addMenu("&Dosya")
        self._eylem("Yeni Sekme", "Ctrl+T", lambda: self.yeni_sekme(self.aktif_panel), dosya)
        self._eylem("Sekmeyi Kapat", "Ctrl+W",
                    lambda: self.sekme_kapat(self.aktif_panel, self.aktif_panel.currentIndex()), dosya)
        dosya.addSeparator()
        self._eylem("Yeniden Adlandır", "F2", self.f2_adlandir, dosya)
        self._eylem("Yeni Klasör", "F7", self.f7_klasor_ac, dosya)
        self._eylem("Arşivi Çıkar...", "Ctrl+E", self.arsiv_cikar, dosya)
        self._eylem("Özellikler", ["Alt+Return", "Alt+Enter"], self.ozellikler, dosya)
        dosya.addSeparator()
        self._eylem("Çıkış", "Ctrl+Q", self.close, dosya)

        duzen = cubuk.addMenu("D&üzen")
        self._eylem("Göster", "F3", self.f3_goster, duzen)
        self._eylem("Düzenle", "F4", self.f4_duzenle, duzen)
        self._eylem("Karşı Panele Kopyala", "F5", self.f5_kopyala, duzen)
        self._eylem("Karşı Panele Taşı", "F6", self.f6_tasi, duzen)
        self._eylem("Çöpe At", ["F8", "Delete"], self.f8_sil, duzen)
        self._eylem("Kalıcı Sil", ["Shift+F8", "Shift+Delete"], self.f8_kalici_sil, duzen)
        self._eylem("Zip Arşivle", "F9", self.f9_arsivle, duzen)

        git = cubuk.addMenu("&Git")
        self._eylem("Geri", "Alt+Left", lambda: self._sekme_islem("geri"), git)
        self._eylem("İleri", "Alt+Right", lambda: self._sekme_islem("ileri"), git)
        self._eylem("Üst Klasör", "Alt+Up", lambda: self._sekme_islem("yukari"), git)
        self._eylem("Ev Klasörü", "Alt+Home", lambda: self.aktif_sekme().git(QDir.homePath()), git)
        self._eylem("Adres Çubuğuna Git", "Ctrl+L", self.adres_odak, git)
        self._eylem("Arama Kutusuna Git", "Ctrl+F", self.arama_odak, git)
        self._eylem("Yer İmi Ekle", "Ctrl+D", self.yer_imi_ekle, git)
        self._eylem("Panel Değiştir", "Tab", self.panel_degistir, git)

        gorunum = cubuk.addMenu("&Görünüm")
        self._eylem("Gizli Dosyalar", "Ctrl+H", self.gizli_degistir, gorunum, True, self.gizli_goster)
        self.onizleme_eylemi = self._eylem("Önizleme Paneli", "Ctrl+P", self.onizleme_degistir, gorunum, True, False)
        self.tema_eylemi = self._eylem("Koyu Tema", None, self.tema_degistir, gorunum, True, DURUM["tema"] == "koyu")
        self._eylem("Klasörler Önce", None, self.klasor_once_degistir, gorunum, True, self.klasorler_once)
        sirala = gorunum.addMenu("Sırala")
        for ad, kol in (("Ada göre", 0), ("Boyuta göre", 1), ("Türe göre", 2), ("Tarihe göre", 3)):
            self._eylem(ad, None, lambda k=kol: self.sirala(k), sirala)
        sirala.addSeparator()
        self._eylem("Artan", None, lambda: self.sirala_yon(Qt.SortOrder.AscendingOrder), sirala)
        self._eylem("Azalan", None, lambda: self.sirala_yon(Qt.SortOrder.DescendingOrder), sirala)

        araclar = cubuk.addMenu("&Araçlar")
        self._eylem("Dosya Ara...", "Alt+F7", self.arama_ac, araclar)
        self._eylem("Panelleri Karşılaştır / Eşitle...", "Ctrl+K", self.karsilastir, araclar)
        self._eylem("Karşı Paneli Bu Klasöre Eşitle", None, self.pencereleri_esitle, araclar)
        self._eylem("Terminali Burada Aç", "F10", self.terminal_ac_aktif, araclar)

    # ------------------------------------------------------------------
    #  Sekme / panel yönetimi
    # ------------------------------------------------------------------
    def tum_sekmeler(self):
        for panel in (self.sol_panel, self.sag_panel):
            for i in range(panel.count()):
                yield panel.widget(i)

    def aktif_sekme(self):
        return self.aktif_panel.currentWidget() if self.aktif_panel else None

    def karsi_panel(self):
        return self.sag_panel if self.aktif_panel is self.sol_panel else self.sol_panel

    def karsi_sekme(self):
        return self.karsi_panel().currentWidget()

    def sekme_ekle(self, panel, yol):
        if not os.path.isdir(yol):
            yol = QDir.homePath()
        s = Sekme(self, self.dosya_modeli, yol)
        s.panel = panel
        durum = None
        mevcut = panel.currentWidget()
        if mevcut is not None:
            durum = mevcut.agac.header().saveState()
        elif isinstance(self.sutun_durumu, str):
            durum = QByteArray.fromBase64(self.sutun_durumu.encode())
        indeks = panel.addTab(s, s.baslik())
        if durum is not None:
            s.agac.header().restoreState(durum)
        s.git(yol)
        panel.setCurrentIndex(indeks)
        return s

    def sekmeleri_yukle(self):
        varsayilan = QDir.homePath()
        for panel, anahtar, eski in ((self.sol_panel, "sol", "sol_panel_yolu"),
                                     (self.sag_panel, "sag", "sag_panel_yolu")):
            yollar = self._json_oku(f"{anahtar}_sekmeler", None)
            if not isinstance(yollar, list) or not yollar:
                yollar = [self.ayarlar.value(eski, varsayilan)]
            yollar = [y for y in yollar if isinstance(y, str) and os.path.isdir(y)] or [varsayilan]
            for y in yollar:
                self.sekme_ekle(panel, y)
            aktif = self._json_oku(f"{anahtar}_aktif", 0)
            if isinstance(aktif, int) and 0 <= aktif < panel.count():
                panel.setCurrentIndex(aktif)
        if self._json_oku("onizleme", False):
            self.onizleme_eylemi.setChecked(True)
            self.onizleme_degistir(True)

    def yeni_sekme(self, panel):
        mevcut = panel.currentWidget()
        self.sekme_ekle(panel, mevcut.dizin if mevcut else QDir.homePath())

    def sekme_kapat(self, panel, indeks):
        if panel.count() <= 1:
            self.bildirim_goster("⚠️ Son sekme kapatılamaz", "uyari")
            return
        w = panel.widget(indeks)
        panel.removeTab(indeks)
        w.deleteLater()

    def sekme_degisti(self, panel):
        if not self.hazir:
            return
        self.aktif_panel = panel
        s = panel.currentWidget()
        if s:
            s.agac.setFocus()
        self.disk_bilgisini_guncelle()
        self.durum_guncelle()

    def sekme_odaklandi(self, sekme):
        if sekme.panel is not None:
            self.aktif_panel = sekme.panel
        self.disk_bilgisini_guncelle()
        self.durum_guncelle()
        self.onizleme_guncelle()

    def sekme_dizin_degisti(self, sekme):
        if sekme.panel is not None:
            i = sekme.panel.indexOf(sekme)
            if i >= 0:
                sekme.panel.setTabText(i, sekme.baslik())
                sekme.panel.setTabToolTip(i, sekme.dizin)
        if self.hazir and sekme is self.aktif_sekme():
            self.disk_bilgisini_guncelle()
            self.durum_guncelle()

    def secim_degisti(self, sekme):
        if self.hazir and sekme is self.aktif_sekme():
            self.durum_guncelle()
            self.onizleme_guncelle()

    def panel_degistir(self):
        s = self.karsi_sekme()
        if s:
            s.agac.setFocus()

    def _sekme_islem(self, ad):
        s = self.aktif_sekme()
        if s:
            getattr(s, ad)()

    def adres_odak(self):
        s = self.aktif_sekme()
        if s:
            s.adres.setFocus()
            s.adres.selectAll()

    def arama_odak(self):
        s = self.aktif_sekme()
        if s:
            s.arama.setFocus()
            s.arama.selectAll()

    def pencereleri_esitle(self):
        a, k = self.aktif_sekme(), self.karsi_sekme()
        if a and k and os.path.exists(a.dizin):
            if k.git(a.dizin):
                self.bildirim_goster("🔗 Karşı Panel Eşitlendi", "basarili")

    # ------------------------------------------------------------------
    #  Görünüm / durum
    # ------------------------------------------------------------------
    def bildirim_goster(self, mesaj, durum="bilgi"):
        popup = AkilliBilgiPopup(mesaj, durum, self)
        popup.show()

    def disk_bilgisini_guncelle(self):
        try:
            s = self.aktif_sekme()
            mevcut_dizin = s.dizin if s else QDir.rootPath()
            if not os.path.exists(mevcut_dizin):
                mevcut_dizin = QDir.rootPath()
            toplam, kullanilan, bos = shutil.disk_usage(mevcut_dizin)
            self.disk_bilgi_etiketi.setText(
                f"💾 Konum: {mevcut_dizin} | Toplam: {toplam / (1024 ** 3):.1f} GB | "
                f"Boş: {bos / (1024 ** 3):.1f} GB | 💡 Ctrl+Tekerlek: yazı boyutu")
            self.disk_ilerleme_cubuğu.setValue(int((kullanilan / toplam) * 100))
        except Exception:
            self.disk_bilgi_etiketi.setText("Disk bilgisi alınamadı.")

    def durum_guncelle(self):
        s = self.aktif_sekme()
        if not s:
            return
        toplam = s.oge_sayisi()
        yollar = s.secili_yollar()
        if yollar:
            boyut = 0
            for y in yollar:
                try:
                    if not os.path.isdir(y):
                        boyut += os.lstat(y).st_size
                except OSError:
                    pass
            self.statusBar().showMessage(
                f"{len(yollar)} öğe seçili ({boyut_yaz(boyut)}, klasör boyutları hariç)  —  klasörde toplam {toplam} öğe")
        else:
            self.statusBar().showMessage(f"{toplam} öğe")

    def onizleme_guncelle(self):
        if self.onizleme.isVisible():
            s = self.aktif_sekme()
            self.onizleme.goster(s.gecerli_yol() if s else None)

    def stilleri_yenile(self):
        for s in self.tum_sekmeler():
            s.stil_yenile()
        t = tema()
        self.panel_ayraci.setStyleSheet(f"QSplitter::handle {{ background-color: {t['cerceve_pasif']}; width: 4px; }}")

    def tema_uygula(self):
        QApplication.instance().setStyleSheet(UYGULAMA_KOYU_STIL if DURUM["tema"] == "koyu" else "")
        self.stilleri_yenile()

    def tema_degistir(self, koyu):
        DURUM["tema"] = "koyu" if koyu else "acik"
        self.tema_uygula()

    def yazi_degistir(self, yon):
        yeni = DURUM["yazi"] + yon
        if 8 <= yeni <= 24:
            DURUM["yazi"] = yeni
            self.stilleri_yenile()

    def gizli_degistir(self, goster):
        self.gizli_goster = goster
        self.filtre_uygula()

    def onizleme_degistir(self, goster):
        self.onizleme.setVisible(goster)
        if goster:
            self.panel_ayraci.setSizes([450, 450, 300])
            self.onizleme_guncelle()

    def klasor_once_degistir(self, deger):
        self.klasorler_once = deger
        for s in self.tum_sekmeler():
            s.proxy.klasorler_once = deger
            s.proxy.yeniden_sirala()

    def sirala(self, kolon):
        s = self.aktif_sekme()
        if s:
            s.agac.sortByColumn(kolon, s.agac.header().sortIndicatorOrder())

    def sirala_yon(self, yon):
        s = self.aktif_sekme()
        if s:
            s.agac.sortByColumn(s.agac.header().sortIndicatorSection(), yon)

    # ------------------------------------------------------------------
    #  Yer imleri ve diskler
    # ------------------------------------------------------------------
    def yer_imi_menusu_doldur(self, menu, sekme):
        menu.clear()
        SL = QStandardPaths.StandardLocation
        standart = [
            ("🏠 Ev", QDir.homePath()),
            ("🖥 Masaüstü", QStandardPaths.writableLocation(SL.DesktopLocation)),
            ("📄 Belgeler", QStandardPaths.writableLocation(SL.DocumentsLocation)),
            ("⬇ İndirilenler", QStandardPaths.writableLocation(SL.DownloadLocation)),
            ("🖼 Resimler", QStandardPaths.writableLocation(SL.PicturesLocation)),
        ]
        for ad, yol in standart:
            if yol and os.path.isdir(yol):
                a = menu.addAction(ad)
                a.triggered.connect(lambda checked=False, y=yol: sekme.git(y))
        menu.addSeparator()
        for yol in self.yer_imleri:
            a = menu.addAction("📌 " + (os.path.basename(yol.rstrip(os.sep)) or yol))
            a.setToolTip(yol)
            a.triggered.connect(lambda checked=False, y=yol: sekme.git(y))
        if self.yer_imleri:
            menu.addSeparator()
        ekle = menu.addAction("➕ Bu klasörü yer imlerine ekle")
        ekle.triggered.connect(lambda checked=False: self.yer_imi_ekle())
        if self.yer_imleri:
            sil = menu.addMenu("🗑 Yer imi sil")
            for yol in self.yer_imleri:
                a = sil.addAction(yol)
                a.triggered.connect(lambda checked=False, y=yol: self.yer_imi_sil(y))

    def yer_imi_ekle(self, yol=None):
        if not yol:
            s = self.aktif_sekme()
            yol = s.dizin if s else None
        if not yol:
            return
        if yol in self.yer_imleri:
            self.bildirim_goster("ℹ️ Zaten yer imlerinde", "bilgi")
            return
        self.yer_imleri.append(yol)
        self.bildirim_goster("⭐ Yer imi eklendi", "basarili")

    def yer_imi_sil(self, yol):
        if yol in self.yer_imleri:
            self.yer_imleri.remove(yol)
            self.bildirim_goster("🗑 Yer imi silindi", "uyari")

    def disk_menusu_doldur(self, menu, sekme):
        menu.clear()
        dislanan_fs = {"tmpfs", "devtmpfs", "squashfs", "overlay", "proc", "sysfs", "cgroup", "cgroup2",
                       "efivarfs", "devpts", "ramfs", "fuse.gvfsd-fuse", "fuse.portal", "autofs", "binfmt_misc"}
        dislanan_yol = ("/boot", "/snap", "/sys", "/proc", "/dev", "/run/user", "/run/lock", "/run/snapd")
        cikarilabilir = []
        for v in QStorageInfo.mountedVolumes():
            if not v.isValid() or not v.isReady():
                continue
            kok = v.rootPath()
            fs = bytes(v.fileSystemType()).decode(errors="ignore")
            if fs in dislanan_fs or kok.startswith(dislanan_yol):
                continue
            ad = v.displayName() or kok
            metin = f"💽 {ad} — {kok}  ({boyut_yaz(v.bytesAvailable())} boş / {boyut_yaz(v.bytesTotal())})"
            a = menu.addAction(metin)
            a.triggered.connect(lambda checked=False, y=kok: sekme.git(y))
            if kok.startswith(("/media", "/run/media", "/mnt")):
                cikarilabilir.append((ad, kok, bytes(v.device()).decode(errors="ignore")))
        if not menu.actions():
            menu.addAction("(Disk bulunamadı)").setEnabled(False)
        if cikarilabilir:
            menu.addSeparator()
            alt = menu.addMenu("⏏ Güvenle Çıkar")
            for ad, kok, aygit in cikarilabilir:
                a = alt.addAction(f"{ad} ({kok})")
                a.triggered.connect(lambda checked=False, ay=aygit, k=kok: self.diski_cikar(ay, k))

    def diski_cikar(self, aygit, kok):
        # Bu diskin içindeki sekmeleri ev klasörüne al
        for s in list(self.tum_sekmeler()):
            if s.dizin == kok or s.dizin.startswith(kok.rstrip(os.sep) + os.sep):
                s.git(QDir.homePath())
        komutlar = []
        if aygit:
            komutlar.append(["udisksctl", "unmount", "-b", aygit])
        komutlar.append(["gio", "mount", "-u", kok])
        son_hata = "Çıkarma aracı bulunamadı (udisksctl / gio)."
        for komut in komutlar:
            try:
                sonuc = subprocess.run(komut, capture_output=True, text=True, timeout=60)
                if sonuc.returncode == 0:
                    self.bildirim_goster("⏏ Disk güvenle çıkarıldı", "basarili")
                    return
                son_hata = (sonuc.stderr or sonuc.stdout).strip() or son_hata
            except (OSError, subprocess.TimeoutExpired) as h:
                son_hata = str(h)
        QMessageBox.critical(self, "Hata", f"Disk çıkarılamadı:\n{son_hata}")

    # ------------------------------------------------------------------
    #  Bağlam menüsü
    # ------------------------------------------------------------------
    def baglam_menusu(self, sekme, global_konum, idx):
        self.aktif_panel = sekme.panel
        if idx.isValid() and not sekme.agac.selectionModel().isSelected(idx):
            sekme.agac.setCurrentIndex(idx)
        yollar = sekme.secili_yollar() if idx.isValid() else []
        menu = QMenu(self)

        def ekle(hedef_menu, metin, fonk):
            a = hedef_menu.addAction(metin)
            a.triggered.connect(lambda checked=False, f=fonk: f())
            return a

        if yollar:
            tek = len(yollar) == 1
            ilk = yollar[0]
            klasor = tek and os.path.isdir(ilk)
            if tek:
                ekle(menu, "📂 Aç", lambda: sekme.ac())
            if klasor:
                ekle(menu, "🗂 Yeni sekmede aç", lambda: self.sekme_ekle(sekme.panel, ilk))
                ekle(menu, "➡ Karşı panelde aç", lambda: self.karsi_sekme().git(ilk))
            menu.addSeparator()
            ekle(menu, "📋 Karşı panele kopyala (F5)", self.f5_kopyala)
            ekle(menu, "✂ Karşı panele taşı (F6)", self.f6_tasi)
            if tek:
                ekle(menu, "✏ Yeniden adlandır (F2)", self.f2_adlandir)
            ekle(menu, "🗑 Çöpe at (F8)", self.f8_sil)
            ekle(menu, "❌ Kalıcı sil (Shift+F8)", self.f8_kalici_sil)
            menu.addSeparator()
            ekle(menu, "📦 Zip arşivle (F9)", self.f9_arsivle)
            if tek and arsiv_mi(ilk) and os.path.isfile(ilk):
                ekle(menu, "📤 Arşivi çıkar (Ctrl+E)", self.arsiv_cikar)
            if klasor:
                ekle(menu, "⭐ Yer imlerine ekle", lambda: self.yer_imi_ekle(ilk))
            menu.addSeparator()
        ekle(menu, "📁 Yeni klasör (F7)", self.f7_klasor_ac)
        ekle(menu, "⌨ Terminali burada aç (F10)", self.terminal_ac_aktif)
        ekle(menu, "ℹ Özellikler (Alt+Enter)", self.ozellikler)
        menu.exec(global_konum)

    # ------------------------------------------------------------------
    #  Dosya işlemleri
    # ------------------------------------------------------------------
    def dosya_ac(self, yol):
        try:
            subprocess.Popen(["xdg-open", yol], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError as h:
            QMessageBox.warning(self, "Açılamadı", f"xdg-open çalıştırılamadı:\n{h}")

    def dosyaya_git(self, yol):
        s = self.aktif_sekme()
        if not s or not os.path.exists(yol):
            return
        if os.path.isdir(yol):
            s.git(yol)
        elif s.git(os.path.dirname(yol)):
            QTimer.singleShot(300, lambda: s.dosya_sec(yol))

    def islem_calistir(self, baslik, motor, basari_mesaji, basari_durum="basarili", ebeveyn=None):
        pencere = IslemDurumPencerem(baslik, motor, ebeveyn or self)
        pencere.exec()
        durum, mesaj, hatalar = pencere.sonuc
        if durum == "tamam":
            self.bildirim_goster(basari_mesaji, basari_durum)
        elif durum == "iptal":
            self.bildirim_goster("⚠️ İşlem İptal Edildi!", "uyari")
        else:
            ayrinti = "\n".join(hatalar[:10]) + ("\n..." if len(hatalar) > 10 else "")
            QMessageBox.critical(self, "Hata", f"İşlem tamamlanamadı:\n{ayrinti or mesaj}")
        self.disk_bilgisini_guncelle()
        return durum

    def plan_calistir(self, plan, tur, ebeveyn=None):
        motor = KopyalamaIsParcacigi(plan, tur)
        baslik = "Dosyalar Taşınıyor" if tur == "tasi" else "Dosyalar Kopyalanıyor"
        return self.islem_calistir(baslik, motor, "✅ İşlem Başarılı!", "basarili", ebeveyn)

    def cakisma_sor(self, kaynak, hedef):
        mk = QMessageBox(self)
        mk.setIcon(QMessageBox.Icon.Question)
        mk.setWindowTitle("Dosya Çakışması")
        mk.setText(f"Hedef klasörde '{os.path.basename(hedef)}' adında bir öğe zaten var.")

        def bilgi(y):
            try:
                st = os.lstat(y)
                boy = "Klasör" if os.path.isdir(y) and not os.path.islink(y) else boyut_yaz(st.st_size)
                return f"{boy} — {tarih_yaz(st.st_mtime)}"
            except OSError:
                return "-"

        ayrinti = f"Mevcut: {bilgi(hedef)}\nYeni:     {bilgi(kaynak)}"
        if os.path.isdir(hedef) and not os.path.islink(hedef):
            ayrinti += ("\n\nDİKKAT: Üzerine yazılırsa mevcut klasör İÇİNDEKİLERLE BİRLİKTE "
                        "kalıcı olarak silinir (birleştirilmez).")
        mk.setInformativeText(ayrinti)
        yaz_b = mk.addButton("Üzerine Yaz", QMessageBox.ButtonRole.YesRole)
        yeni_b = mk.addButton("Sadece Yeniyse Yaz", QMessageBox.ButtonRole.ActionRole)
        ad_b = mk.addButton("Yeniden Adlandır", QMessageBox.ButtonRole.ActionRole)
        atla_b = mk.addButton("Atla", QMessageBox.ButtonRole.NoRole)
        iptal_b = mk.addButton("İptal", QMessageBox.ButtonRole.RejectRole)
        mk.setDefaultButton(atla_b)
        mk.setEscapeButton(iptal_b)
        kutu = QCheckBox("Sonraki tüm çakışmalara aynısını uygula")
        mk.setCheckBox(kutu)
        mk.exec()
        karar = {yaz_b: "yaz", yeni_b: "yeni", ad_b: "adlandir", atla_b: "atla"}.get(mk.clickedButton(), "iptal")
        return karar, kutu.isChecked()

    def plan_olustur(self, kaynaklar, hedef_dizin, tur):
        """Çakışmaları çözerek (kaynak, hedef) planı üretir. İptal edilirse None döner."""
        plan = []
        hepsi = None
        hedef_gercek = os.path.realpath(hedef_dizin)
        for kaynak in kaynaklar:
            ad = os.path.basename(kaynak.rstrip(os.sep))
            if not ad:
                continue
            kaynak_gercek = os.path.realpath(kaynak)
            klasor = os.path.isdir(kaynak) and not os.path.islink(kaynak)

            # Aynı klasöre işlem
            if os.path.realpath(os.path.dirname(kaynak)) == hedef_gercek:
                if tur == "tasi":
                    continue   # zaten orada
                plan.append((kaynak, os.path.join(hedef_dizin, benzersiz_ad(hedef_dizin, ad, klasor))))
                continue

            # Klasörü kendi içine kopyalama/taşıma
            if klasor and (hedef_gercek == kaynak_gercek or hedef_gercek.startswith(kaynak_gercek + os.sep)):
                self.bildirim_goster(f"⚠️ '{ad}' kendi içine konamaz", "uyari")
                continue

            hedef = os.path.join(hedef_dizin, ad)
            if os.path.lexists(hedef):
                klasor_hedef = os.path.isdir(hedef) and not os.path.islink(hedef)
                # Toplu "üzerine yaz" kararı klasörler için sormadan uygulanmaz
                if hepsi and not (klasor_hedef and hepsi in ("yaz", "yeni")):
                    karar = hepsi
                else:
                    karar, hepsi_mi = self.cakisma_sor(kaynak, hedef)
                    if hepsi_mi and karar != "iptal":
                        hepsi = karar
                if karar == "iptal":
                    return None
                if karar == "atla":
                    continue
                if karar == "adlandir":
                    hedef = os.path.join(hedef_dizin, benzersiz_ad(hedef_dizin, ad, klasor))
                elif karar == "yeni":
                    try:
                        if os.path.getmtime(kaynak) <= os.path.getmtime(hedef):
                            continue
                    except OSError:
                        pass
            plan.append((kaynak, hedef))
        return plan

    def kopyala_tasi(self, tur, kaynaklar, hedef_dizin, onay_iste):
        s = self.aktif_sekme()
        if kaynaklar is None:
            kaynaklar = s.secili_yollar() if s else []
        if not kaynaklar:
            self.bildirim_goster("ℹ️ Seçili öğe yok", "bilgi")
            return
        if hedef_dizin is None:
            k = self.karsi_sekme()
            hedef_dizin = k.dizin if k else None
        if not hedef_dizin or not os.path.isdir(hedef_dizin):
            QMessageBox.warning(self, "Hedef Yok", "Hedef klasör bulunamadı.")
            return
        fiil = "kopyalanacak" if tur == "kopyala" else "taşınacak"
        if onay_iste:
            ad = os.path.basename(kaynaklar[0]) if len(kaynaklar) == 1 else f"{len(kaynaklar)} öğe"
            onay = QMessageBox.question(
                self, "Kopyalama Onayı" if tur == "kopyala" else "Taşıma Onayı",
                f"'{ad}' şuraya {fiil}:\n{hedef_dizin}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if onay != QMessageBox.StandardButton.Yes:
                return
        plan = self.plan_olustur(kaynaklar, hedef_dizin, tur)
        if plan is None:
            return
        if not plan:
            self.bildirim_goster("ℹ️ Yapılacak işlem yok", "bilgi")
            return
        self.plan_calistir(plan, tur)

    def birakildi(self, yollar, hedef, tasi):
        self.kopyala_tasi("tasi" if tasi else "kopyala", yollar, hedef, False)

    def f5_kopyala(self):
        self.kopyala_tasi("kopyala", None, None, True)

    def f6_tasi(self):
        self.kopyala_tasi("tasi", None, None, True)

    def f2_adlandir(self):
        s = self.aktif_sekme()
        yol = s.gecerli_yol() if s else None
        if not yol:
            return
        ad = os.path.basename(yol)
        yeni, onay = QInputDialog.getText(self, "Yeniden Adlandır", "Yeni ad:", QLineEdit.EchoMode.Normal, ad)
        yeni = yeni.strip()
        if not onay or not yeni or yeni == ad:
            return
        if "/" in yeni or yeni in (".", ".."):
            QMessageBox.warning(self, "Geçersiz Ad", "Ad '/' içeremez ve '.' ya da '..' olamaz.")
            return
        hedef = os.path.join(os.path.dirname(yol), yeni)
        if os.path.lexists(hedef):
            QMessageBox.warning(self, "Zaten Var", f"'{yeni}' adında bir öğe zaten var.")
            return
        try:
            os.rename(yol, hedef)
            self.bildirim_goster("✏ Yeniden Adlandırıldı", "basarili")
            QTimer.singleShot(300, lambda: s.dosya_sec(hedef))
        except OSError as h:
            QMessageBox.critical(self, "Hata", f"Yeniden adlandırılamadı:\n{h}")

    def f3_goster(self):
        s = self.aktif_sekme()
        yol = s.gecerli_yol() if s else None
        if not yol or os.path.isdir(yol):
            return
        DosyaGostericiPencerem(yol, self).exec()

    def f4_duzenle(self):
        s = self.aktif_sekme()
        yol = s.gecerli_yol() if s else None
        if not yol or os.path.isdir(yol):
            return
        self.dosya_ac(yol)

    def f7_klasor_ac(self):
        s = self.aktif_sekme()
        if not s:
            return
        klasor_adi, onay = QInputDialog.getText(self, "Yeni Klasör", "Oluşturulacak klasörün adı:")
        klasor_adi = klasor_adi.strip()
        if onay and klasor_adi:
            hedef = os.path.join(s.dizin, klasor_adi)
            try:
                os.makedirs(hedef, exist_ok=True)
                self.bildirim_goster("📁 Klasör Oluşturuldu", "basarili")
                QTimer.singleShot(300, lambda: s.dosya_sec(hedef))
            except OSError as h:
                QMessageBox.critical(self, "Hata", f"Klasör oluşturulamadı:\n{h}")

    def _silme(self, kalici):
        s = self.aktif_sekme()
        yollar = s.secili_yollar() if s else []
        if not yollar:
            self.bildirim_goster("ℹ️ Seçili öğe yok", "bilgi")
            return
        if kalici:
            ad = os.path.basename(yollar[0]) if len(yollar) == 1 else f"{len(yollar)} öğe"
            onay = QMessageBox.question(
                self, "Kalıcı Silme Onayı", f"'{ad}' KALICI olarak silinecek. Geri alınamaz!",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if onay != QMessageBox.StandardButton.Yes:
                return
        motor = SilmeIsParcacigi(yollar, kalici)
        if kalici:
            self.islem_calistir("Kalıcı Siliniyor", motor, "🗑️ Kalıcı Olarak Silindi", "uyari")
        else:
            self.islem_calistir("Çöpe Taşınıyor", motor, "🗑️ Çöp Kutusuna Taşındı", "bilgi")

    def f8_sil(self):
        self._silme(False)

    def f8_kalici_sil(self):
        self._silme(True)

    def f9_arsivle(self):
        s = self.aktif_sekme()
        kaynaklar = s.secili_yollar() if s else []
        k = self.karsi_sekme()
        if not kaynaklar or not k:
            self.bildirim_goster("ℹ️ Seçili öğe yok", "bilgi")
            return
        hedef_dizin = k.dizin
        varsayilan = f"{os.path.basename(kaynaklar[0])}.zip" if len(kaynaklar) == 1 else "arsiv.zip"
        zip_adi, onay = QInputDialog.getText(self, "Arşive Ekle", "Oluşturulacak Zip dosyasının adı:",
                                             QLineEdit.EchoMode.Normal, varsayilan)
        zip_adi = zip_adi.strip()
        if not onay or not zip_adi:
            return
        if "/" in zip_adi:
            QMessageBox.warning(self, "Geçersiz Ad", "Ad '/' içeremez.")
            return
        if not zip_adi.lower().endswith(".zip"):
            zip_adi += ".zip"
        hedef_zip = os.path.join(hedef_dizin, zip_adi)
        if os.path.exists(hedef_zip):
            cevap = QMessageBox.question(self, "Dosya Var", f"'{zip_adi}' zaten var. Üzerine yazılsın mı?",
                                         QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if cevap != QMessageBox.StandardButton.Yes:
                return
        motor = ZipIsParcacigi(kaynaklar, hedef_zip)
        self.islem_calistir("Arşivleniyor", motor, "🎁 Zip Arşivi Hazır!")

    def arsiv_cikar(self):
        s = self.aktif_sekme()
        yol = s.gecerli_yol() if s else None
        if not yol or not os.path.isfile(yol) or not arsiv_mi(yol):
            self.bildirim_goster("⚠️ Desteklenen bir arşiv seçin (zip, tar, tar.gz...)", "uyari")
            return
        k = self.karsi_sekme()
        taban = k.dizin if k else s.dizin
        govde = arsiv_govdesi(os.path.basename(yol))
        oneri = os.path.join(taban, benzersiz_ad(taban, govde, True))
        hedef, onay = QInputDialog.getText(self, "Arşivi Çıkar", "Çıkarılacak klasör:",
                                           QLineEdit.EchoMode.Normal, oneri)
        hedef = os.path.abspath(os.path.expanduser(hedef.strip()))
        if not onay or not hedef:
            return
        if os.path.exists(hedef):
            if not os.path.isdir(hedef):
                QMessageBox.warning(self, "Hata", "Hedef bir dosya, klasör olmalı.")
                return
            cevap = QMessageBox.question(
                self, "Klasör Var", "Klasör zaten var. İçine çıkarılsın mı?\n(Aynı adlı dosyaların üzerine yazılır.)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if cevap != QMessageBox.StandardButton.Yes:
                return
        motor = CikarmaIsParcacigi(yol, hedef)
        self.islem_calistir("Arşiv Çıkarılıyor", motor, "📤 Arşiv Çıkarıldı!")

    def ozellikler(self):
        s = self.aktif_sekme()
        if not s:
            return
        yollar = s.secili_yollar() or [s.dizin]
        OzelliklerPencere(yollar, self).exec()

    def terminal_ac_aktif(self):
        s = self.aktif_sekme()
        if not s:
            return
        if not terminal_ac(s.dizin):
            QMessageBox.warning(self, "Terminal Yok", "Kurulu bir terminal uygulaması bulunamadı.")

    def arama_ac(self):
        s = self.aktif_sekme()
        self.arama_penceresi = AramaPencere(s.dizin if s else QDir.homePath(), self)
        self.arama_penceresi.show()

    def karsilastir(self):
        a, k = self.aktif_sekme(), self.karsi_sekme()
        if not a or not k:
            return
        sol = self.sol_panel.currentWidget().dizin
        sag = self.sag_panel.currentWidget().dizin
        if os.path.realpath(sol) == os.path.realpath(sag):
            self.bildirim_goster("⚠️ İki panel aynı klasörde", "uyari")
            return
        KarsilastirmaPencere(sol, sag, self).exec()

    # ------------------------------------------------------------------
    def closeEvent(self, etkinlik):
        self.ayarlari_kaydet()
        etkinlik.accept()


if __name__ == "__main__":
    uygulama = QApplication(sys.argv)
    uygulama.setApplicationName("AkePardusDosyaYöneticisi")
    pencere = AkePardusDosyaYöneticisi()
    pencere.show()
    sys.exit(uygulama.exec())
