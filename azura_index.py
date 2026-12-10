#!/usr/bin/env python3
"""
azura_index.py  (AZURA v0.1)

Notlar klasöründeki (Obsidian vault) proje notlarını tarar ve INDEX.md üretir.

Bir not "proje" sayılması için başında şu biçimde bir blok (frontmatter) olmalı
ve içinde `durum` alanı bulunmalı:

    ---
    durum: araştırılıyor
    alan: kozmoloji
    etiketler: [friedmann, simülasyon]
    doğrulandı: hayır
    ---

Kullanım:
    python azura_index.py                  # bulunduğun klasörü tarar
    python azura_index.py /yol/vault       # belirtilen klasörü tarar
    python azura_index.py /yol/vault --out PROJELER.md

Sadece Python'un standart kütüphanesini kullanır; kurulum gerekmez.
"""

import argparse
import re
import sys
from datetime import date
from pathlib import Path

DURUM_SIRASI = ["araştırılıyor", "fikir", "bitti"]   # tabloda bu sırayla listelenir
BEKLENEN_ALANLAR = ["durum", "alan", "etiketler", "doğrulandı"]
ATLANAN_KLASORLER = {".obsidian", ".git", ".trash", "node_modules", "_dosyalar", "_eklentiler"}

# Arayüzde, henüz projesi olmasa bile "alan" olarak önerilen bilim dalları.
# İstediğin gibi ekle / çıkar. Yeni alan oluşturmak için arayüzde de seçenek var.
VARSAYILAN_KATEGORILER = [
    "Biyoloji", "Kuantum ve Fizik", "Astrofizik ve Kozmoloji", "Nörobilim",
    "Yapay Zekâ", "Matematik", "Mühendislik", "Kimya", "Tıp ve Sağlık",
    "Yazılım ve Uygulamalar", "Eğitim", "Diğer",
]

# Proje tipleri (Ar-Ge): frontmatter'daki `tip:` alanı. Boş bırakılabilir.
TIPLER = ["araştırma", "geliştirme", "ar-ge"]

# Teknoloji Hazırlık Seviyesi (TRL): geliştirme / ar-ge projeleri için `trl: 1-9`
TRL_ACIKLAMA = {
    1: "Temel ilke gözlemlendi",
    2: "Kavram ve uygulama fikri formüle edildi",
    3: "Kavram deneysel/analitik olarak kanıtlandı",
    4: "Bileşen laboratuvar ortamında doğrulandı",
    5: "Bileşen ilgili ortamda doğrulandı",
    6: "Prototip ilgili ortamda gösterildi",
    7: "Prototip gerçek ortamda gösterildi",
    8: "Sistem tamamlandı ve nitelendirildi",
    9: "Sistem gerçek kullanımda kanıtlandı",
}

# Proje başına yüklenen dosyaların türleri (alt klasör adı olarak kullanılır)
DOSYA_TURLERI = ["Yazılar", "Veri", "Görseller", "Diğer"]


def tip_duzenle(deger):
    """'Ar-Ge', 'arge', 'AR GE' -> 'ar-ge'. Tanınmayan değer -> '' (belirtilmemiş)."""
    t = str(deger or "").strip().lower().replace(" ", "-")
    if t == "arge":
        t = "ar-ge"
    return t if t in TIPLER else ""


def trl_oku(deger):
    """'4', 'TRL 4', '4/9' -> 4. 1-9 dışında ya da okunamazsa None."""
    m = re.search(r"\d+", str(deger or ""))
    if not m:
        return None
    n = int(m.group())
    return n if 1 <= n <= 9 else None


def frontmatter_oku(metin):
    """Notun başındaki --- ... --- bloğunu sözlüğe çevirir. Yoksa {} döner."""
    satirlar = metin.splitlines()
    if not satirlar or satirlar[0].strip() != "---":
        return {}

    # Kapanış --- satırını bul
    bitis = None
    for i in range(1, len(satirlar)):
        if satirlar[i].strip() == "---":
            bitis = i
            break
    if bitis is None:
        return {}

    veri = {}
    anahtar = None
    for ham in satirlar[1:bitis]:
        satir = ham.rstrip()
        if not satir.strip():
            continue

        # Liste elemanı:  "  - kozmoloji"  (anahtarın altında)
        if satir.lstrip().startswith("- ") and anahtar is not None:
            eleman = satir.lstrip()[2:].strip().strip("\"'")
            if not isinstance(veri.get(anahtar), list):
                veri[anahtar] = []
            veri[anahtar].append(eleman)
            continue

        if ":" not in satir:
            continue

        anahtar, _, deger = satir.partition(":")
        anahtar = anahtar.strip().lower()
        deger = deger.strip()

        if deger.startswith("[") and deger.endswith("]"):
            # Satır içi liste:  [a, b, c]
            parcalar = deger[1:-1].split(",")
            veri[anahtar] = [p.strip().strip("\"'") for p in parcalar if p.strip()]
        elif deger == "":
            # Değer sonraki satırlarda liste olarak gelebilir
            veri[anahtar] = []
        else:
            veri[anahtar] = deger.strip("\"'")

    return veri


def govde_oku(metin):
    """Frontmatter bloğunu atıp notun geri kalanını döner."""
    satirlar = metin.splitlines()
    if not satirlar or satirlar[0].strip() != "---":
        return metin
    for i in range(1, len(satirlar)):
        if satirlar[i].strip() == "---":
            return "\n".join(satirlar[i + 1:]).strip()
    return metin


def liste_yap(deger):
    if isinstance(deger, list):
        return [d for d in deger if d]
    if deger:
        return [deger]
    return []


def projeleri_topla(kok, cikti_adi):
    projeler = []
    atlanan = 0
    for yol in sorted(kok.rglob("*.md")):
        goreli = yol.relative_to(kok)
        if any(parca in ATLANAN_KLASORLER for parca in goreli.parts):
            continue
        if yol.name == cikti_adi:
            continue
        try:
            metin = yol.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as hata:
            print(f"Uyarı: {yol} okunamadı ({hata})", file=sys.stderr)
            continue

        veri = frontmatter_oku(metin)
        if "durum" not in veri:
            atlanan += 1
            continue

        # Değeri boş ya da hiç olmayan alanlar "eksik" sayılır
        eksikler = [a for a in BEKLENEN_ALANLAR if not liste_yap(veri.get(a))]
        projeler.append({
            "ad": yol.stem,
            "yol": goreli,
            # Vault'taki ilk klasör = alan (kategori). Klasörsüz notlar "Kategorisiz".
            "kategori": goreli.parts[0] if len(goreli.parts) > 1 else "Kategorisiz",
            "durum": str(veri.get("durum", "")).lower(),
            "tip": tip_duzenle(veri.get("tip", "")),
            "trl": trl_oku(veri.get("trl", "")),
            "alan": ", ".join(liste_yap(veri.get("alan"))) or "-",
            # Obsidian etiketleri boşluk içeremez: "uydu sistemleri" -> "uydu-sistemleri"
            "etiketler": [e.strip().lstrip("#").replace(" ", "-")
                          for e in liste_yap(veri.get("etiketler"))],
            "dogrulandi": str(veri.get("doğrulandı", veri.get("dogrulandi", "-"))) or "-",
            "eksikler": eksikler,
        })
    return projeler, atlanan


def durum_anahtari(proje):
    try:
        return (DURUM_SIRASI.index(proje["durum"]), proje["ad"].lower())
    except ValueError:
        return (len(DURUM_SIRASI), proje["ad"].lower())


def indeks_yaz(projeler, atlanan):
    satirlar = [
        "# AZURA Proje İndeksi",
        "",
        f"_Bu dosya `azura_index.py` ile otomatik üretildi ({date.today().isoformat()}). "
        "Elle düzenleme, bir sonraki çalıştırmada silinir._",
        "",
        f"Toplam proje: **{len(projeler)}** · Proje olmayan (durum alanı yok) not: {atlanan}",
        "",
        "## Projeler",
        "",
        "| Proje | Tip | Durum | Alan | Etiketler | Doğrulandı |",
        "|---|---|---|---|---|---|",
    ]
    for p in sorted(projeler, key=durum_anahtari):
        etiket_metni = " ".join(f"#{e.lstrip('#')}" for e in p["etiketler"]) or "-"
        satirlar.append(
            f"| [[{p['ad']}]] | {p['tip'] or '-'}{' · TRL ' + str(p['trl']) if p['trl'] else ''} | "
            f"{p['durum']} | {p['alan']} | {etiket_metni} | {p['dogrulandi']} |"
        )

    # Etikete göre indeks
    etiket_haritasi = {}
    for p in projeler:
        for e in p["etiketler"]:
            etiket_haritasi.setdefault(e.lstrip("#"), []).append(p["ad"])

    satirlar += ["", "## Etikete göre", ""]
    if etiket_haritasi:
        for etiket in sorted(etiket_haritasi):
            baglar = ", ".join(f"[[{ad}]]" for ad in sorted(etiket_haritasi[etiket]))
            satirlar.append(f"- **#{etiket}**: {baglar}")
    else:
        satirlar.append("_Henüz etiket yok._")

    # Eksik alan uyarıları
    eksikli = [p for p in projeler if p["eksikler"]]
    satirlar += ["", "## Eksik bilgisi olan projeler", ""]
    if eksikli:
        for p in eksikli:
            satirlar.append(f"- [[{p['ad']}]]: eksik alanlar → {', '.join(p['eksikler'])}")
    else:
        satirlar.append("_Hepsi tam._")

    return "\n".join(satirlar) + "\n"


# ---------------------------------------------------------------------------
# Arayüzün kullandığı yardımcılar: proje oluşturma ve dosya kaydetme
# ---------------------------------------------------------------------------

# Windows'ta yasak olan karakterler + Obsidian bağlantılarını bozanlar
_YASAK_AD_KARAKTERLERI = r'[\\/:*?"<>|#^\[\]]'


def guvenli_ad(ad):
    """Dosya/klasör adı olarak güvenli bir ad üretir. Geriye kalan bir şey yoksa '' döner."""
    temiz = re.sub(_YASAK_AD_KARAKTERLERI, " ", str(ad))
    temiz = re.sub(r"\s+", " ", temiz).strip(" .")
    return temiz[:100].strip(" .")


def etiketleri_duzenle(metin):
    """'Uydu sistemleri, #veri takip' -> ['Uydu-sistemleri', 'veri-takip']"""
    sonuc = []
    for parca in str(metin).replace(";", ",").split(","):
        e = parca.strip().lstrip("#").strip().replace(" ", "-")
        e = re.sub(r"[\[\]:,]", "", e)
        if e and e not in sonuc:
            sonuc.append(e)
    return sonuc


def _tek_satir(metin):
    return " ".join(str(metin).split())


def proje_olustur(kok, kategori, ad, durum="fikir", alan="", etiketler="",
                  dogrulandi="hayır", soru="", ekler=None, tip="", trl=None):
    """
    Vault içinde <kategori>/<ad>.md notunu frontmatter ile oluşturur.
    Başarılıysa vault'a göre göreli yolu (Path) döner; sorun varsa ValueError fırlatır.
    """
    kok = Path(kok).resolve()
    ad_temiz = guvenli_ad(ad)
    if not ad_temiz:
        raise ValueError("Proje adı boş ya da geçersiz.")
    if durum not in DURUM_SIRASI:
        raise ValueError("Durum şunlardan biri olmalı: " + ", ".join(DURUM_SIRASI))
    tip_n = tip_duzenle(tip)
    if str(tip or "").strip() and not tip_n:
        raise ValueError("Tip şunlardan biri olmalı: " + ", ".join(TIPLER))
    trl_n = trl_oku(trl) if trl not in (None, "") else None
    if trl not in (None, "") and trl_n is None:
        raise ValueError("TRL 1 ile 9 arasında bir sayı olmalı.")
    if trl_n and tip_n == "araştırma":
        raise ValueError("TRL yalnızca geliştirme ve ar-ge projeleri için kullanılır.")

    kategorisiz = kategori in (None, "", "Kategorisiz")
    kat_temiz = "" if kategorisiz else guvenli_ad(kategori)
    if not kategorisiz and not kat_temiz:
        raise ValueError("Alan (klasör) adı geçersiz.")
    if kat_temiz in ATLANAN_KLASORLER or kat_temiz.startswith("_"):
        raise ValueError("Bu alan adı kullanılamaz.")

    # Aynı adda not varsa Obsidian [[bağlantılar]] karışır, o yüzden engelle
    for yol in kok.rglob("*.md"):
        goreli = yol.relative_to(kok)
        if any(parca in ATLANAN_KLASORLER for parca in goreli.parts):
            continue
        if yol.stem.lower() == ad_temiz.lower():
            raise ValueError(f"'{ad_temiz}' adında bir not zaten var ({goreli.as_posix()}).")

    hedef = (kok / kat_temiz / f"{ad_temiz}.md") if kat_temiz else (kok / f"{ad_temiz}.md")
    hedef.parent.mkdir(parents=True, exist_ok=True)

    alan_metni = _tek_satir(alan) or kat_temiz
    satirlar = [
        "---",
        f"durum: {durum}",
        *( [f"tip: {tip_n}"] if tip_n else [] ),
        *( [f"trl: {trl_n}"] if trl_n else [] ),
        f"alan: {alan_metni}",
        f"etiketler: [{', '.join(etiketleri_duzenle(etiketler))}]",
        f"doğrulandı: {_tek_satir(dogrulandi) or 'hayır'}",
        "---",
        f"# {ad_temiz}",
        "",
    ]
    if tip_n != "geliştirme" or str(soru).strip():
        satirlar += ["## Araştırma sorusu", str(soru).strip() or "(henüz yazılmadı)", ""]
    for baslik, metin in (ekler or []):
        satirlar += [f"## {_tek_satir(baslik)}", str(metin).strip() or "(henüz yazılmadı)", ""]
    satirlar += [
        "## Notlar",
        "",
        "## Neyi yanlışladım?",
        "",
    ]
    hedef.write_text("\n".join(satirlar), encoding="utf-8")
    return hedef.relative_to(kok)


def _dosya_klasoru(kok, proje_yolu, tur):
    proje_yolu = Path(proje_yolu)
    return (kok / proje_yolu.parent / "_dosyalar" / proje_yolu.stem / tur).resolve()


def dosya_kaydet(kok, proje_yolu, tur, dosya_adi, icerik):
    """
    Yüklenen dosyayı <alan>/_dosyalar/<proje>/<tür>/ klasörüne kaydeder.
    Aynı adlı dosya varsa üzerine yazmaz (ad_2, ad_3 ...). Vault'a göre göreli yolu döner.
    """
    kok = Path(kok).resolve()
    if tur not in DOSYA_TURLERI:
        raise ValueError("Geçersiz dosya türü.")
    klasor = _dosya_klasoru(kok, proje_yolu, tur)
    if kok not in klasor.parents:
        raise ValueError("Geçersiz proje yolu.")

    ham = Path(str(dosya_adi).replace("\\", "/")).name      # yol kısmını at
    ad = re.sub(r'[\\/:*?"<>|]', "_", ham).strip(" .") or "dosya"

    klasor.mkdir(parents=True, exist_ok=True)
    hedef = klasor / ad
    sayac = 2
    while hedef.exists():
        hedef = klasor / f"{Path(ad).stem}_{sayac}{Path(ad).suffix}"
        sayac += 1
    hedef.write_bytes(icerik)
    return hedef.relative_to(kok)


def dosyalari_listele(kok, proje_yolu):
    """{tür: [Path, ...]} döner (yalnızca dosya bulunan türler, yeniden eskiye)."""
    kok = Path(kok).resolve()
    sonuc = {}
    for tur in DOSYA_TURLERI:
        klasor = _dosya_klasoru(kok, proje_yolu, tur)
        if kok in klasor.parents and klasor.is_dir():
            dosyalar = sorted((f for f in klasor.iterdir() if f.is_file()),
                              key=lambda f: f.stat().st_mtime, reverse=True)
            if dosyalar:
                sonuc[tur] = dosyalar
    return sonuc


def main():
    ap = argparse.ArgumentParser(description="AZURA proje indeksi üretici")
    ap.add_argument("klasor", nargs="?", default=".", help="taranacak klasör (varsayılan: .)")
    ap.add_argument("--out", default="INDEX.md", help="çıktı dosyası adı (varsayılan: INDEX.md)")
    args = ap.parse_args()

    kok = Path(args.klasor).expanduser().resolve()
    if not kok.is_dir():
        print(f"Hata: '{kok}' bir klasör değil.", file=sys.stderr)
        sys.exit(1)

    projeler, atlanan = projeleri_topla(kok, args.out)
    icerik = indeks_yaz(projeler, atlanan)
    (kok / args.out).write_text(icerik, encoding="utf-8")

    print(f"{len(projeler)} proje bulundu, {atlanan} not proje değil. Yazıldı: {kok / args.out}")


if __name__ == "__main__":
    main()


MAKS_NOT_BAYT = 200_000


class NotCakismasi(ValueError):
    """Not, düzenleme açıldığından beri başka yerde değişti."""


def not_ozeti(kok, yol):
    import hashlib
    hedef = (Path(kok).resolve() / yol)
    return hashlib.sha256(hedef.read_bytes()).hexdigest() if hedef.is_file() else ""


def not_govdesi_kaydet(kok, yol, yeni_govde, beklenen_ozet=None):
    """Notun frontmatter'ına dokunmadan gövdesini değiştirir. Vault dışına yazmaz."""
    kok = Path(kok).resolve()
    hedef = (kok / yol).resolve()
    if kok not in hedef.parents or hedef.suffix.lower() != ".md" or not hedef.is_file():
        raise ValueError("Geçersiz not yolu.")
    yeni_govde = str(yeni_govde).replace("\r\n", "\n")
    if len(yeni_govde.encode("utf-8")) > MAKS_NOT_BAYT:
        raise ValueError("Not çok uzun (en fazla 200 KB).")
    if beklenen_ozet is not None and not_ozeti(kok, yol) != beklenen_ozet:
        raise NotCakismasi("Bu not, sen düzenlerken başka bir yerde değişti. Kaydetmedim; "
                           "yazdığın metni kopyala, sayfayı yenile ve tekrar dene.")
    metin = hedef.read_text(encoding="utf-8")
    bas = ""
    if metin.startswith("---"):
        son = metin.find("\n---", 3)
        if son != -1:
            bas = metin[:son + 4].rstrip("\n") + "\n\n"
    gecici = hedef.with_suffix(".md.tmp")
    gecici.write_text(bas + yeni_govde.strip("\n") + "\n", encoding="utf-8")
    gecici.replace(hedef)
    return hedef


def yedek_zip(kok):
    """Vault'un (git klasörü hariç) zip yedeğini bayt olarak döner."""
    import io
    import zipfile
    kok = Path(kok).resolve()
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(kok.rglob("*")):
            if f.is_file() and ".git" not in f.relative_to(kok).parts and not f.is_symlink():
                z.write(f, f.relative_to(kok).as_posix())
    return tampon.getvalue()


IMPORT_UZANTILAR = {".md", ".txt", ".csv", ".pdf", ".png", ".jpg", ".jpeg", ".ipynb", ".py"}


def zip_ice_aktar(kok, bayt, en_cok_dosya=500, en_cok_mb=50):
    """Zip içindeki notları/dosyaları vault'a ekler. Var olanın üzerine YAZMAZ.
    Yol kaçışı, gizli/git klasörleri, bilinmeyen uzantılar ve zip bombası atlanır."""
    import io
    import zipfile
    kok = Path(kok).resolve()
    yazilan, atlanan, toplam = [], [], 0
    try:
        z = zipfile.ZipFile(io.BytesIO(bayt))
    except zipfile.BadZipFile:
        raise ValueError("Geçerli bir zip dosyası değil.") from None
    bilgiler = [i for i in z.infolist() if not i.is_dir()]
    if len(bilgiler) > en_cok_dosya:
        raise ValueError(f"Zip içinde en fazla {en_cok_dosya} dosya olabilir.")
    for i in bilgiler:
        parcalar = Path(i.filename.replace("\\", "/")).parts
        hedef = (kok.joinpath(*parcalar)).resolve() if parcalar else None
        if (not parcalar or i.filename.startswith(("/", "\\")) or ".." in parcalar
                or any(x.startswith(".") for x in parcalar)
                or Path(i.filename).suffix.lower() not in IMPORT_UZANTILAR
                or (i.external_attr >> 16) & 0o170000 == 0o120000
                or hedef is None or kok not in hedef.parents):
            atlanan.append((i.filename, "uygunsuz ad/tür"))
            continue
        if hedef.exists():
            atlanan.append((i.filename, "zaten var"))
            continue
        toplam += i.file_size
        if toplam > en_cok_mb * 1024 * 1024:
            raise ValueError(f"Toplam boyut {en_cok_mb} MB'ı aşıyor.")
        with z.open(i) as kaynak:
            veri = kaynak.read(i.file_size + 1)
        if len(veri) != i.file_size:
            atlanan.append((i.filename, "boyut tutarsız"))
            continue
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_bytes(veri)
        yazilan.append(i.filename)
    return {"yazilan": yazilan, "atlanan": atlanan}
