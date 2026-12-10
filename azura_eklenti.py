"""AZURA eklentileri: deney günlüğü, doğrulama kaydı, risk tablosu, başarı ölçütleri,
güvenlik/etik kontrol listesi. Hepsi düz Markdown; vault'ta `_eklentiler/<proje>/` altında durur."""
import re
import secrets
from datetime import datetime
from pathlib import Path

# Her eklenti: başlık, açıklama, alanlar [(anahtar, etiket, tür, seçenekler)]
EKLENTILER = {
    "deney-gunlugu": {
        "baslik": "Deney günlüğü",
        "aciklama": "Ne denedin, ne çıktı? Yanlış çıkanı da yaz: anayasanın 3. maddesi.",
        "alanlar": [("ne", "Ne denedin?", "metin", None),
                    ("sonuc_metni", "Ne çıktı?", "metin", None),
                    ("sonuc", "Sonuç", "sec", ["işe yaradı", "yanlışlandı", "belirsiz"]),
                    ("sonraki", "Sonraki adım", "metin", None)],
    },
    "dogrulama": {
        "baslik": "Doğrulama kaydı",
        "aciklama": "İddia → yöntem → durum. Doğrulanmamış iddia sonuç sayılmaz.",
        "alanlar": [("iddia", "İddia", "metin", None),
                    ("yontem", "Nasıl doğrulayacaksın / doğruladın?", "metin", None),
                    ("kaynak", "Kaynak (link, makale, ölçüm)", "metin", None),
                    ("durum", "Durum", "sec", ["bekliyor", "doğrulandı", "yanlışlandı", "belirsiz"])],
    },
    "risk": {
        "baslik": "Varsayım ve risk",
        "aciklama": "Neye güveniyorsun, yanılırsan ne olur?",
        "alanlar": [("varsayim", "Varsayım / risk", "metin", None),
                    ("etki", "Yanılırsan etkisi", "sec", ["düşük", "orta", "yüksek"]),
                    ("olasilik", "Olasılık", "sec", ["düşük", "orta", "yüksek"]),
                    ("onlem", "Önlem / nasıl kontrol edeceksin", "metin", None)],
    },
    "basari-olcutleri": {
        "baslik": "Başarı ölçütleri",
        "aciklama": "'Bitti' neye göre? Sayıyla yaz.",
        "alanlar": [("olcut", "Ölçüt", "metin", None),
                    ("hedef", "Hedef değer (birimiyle)", "metin", None),
                    ("durum", "Durum", "sec", ["bekliyor", "sağlandı", "sağlanmadı"])],
    },
}

GUVENLIK_SORULARI = [
    "Bu çalışma kendime, başkalarına ya da çevreye zarar verebilir mi? (kimyasal, biyolojik, elektrik, ısı, keskin parça)",
    "Gerekli koruyucu ekipman var mı? (gözlük, eldiven, havalandırma)",
    "Yetişkin / uzman gözetimi gerekiyor mu, ayarladım mı?",
    "Okul, laboratuvar ya da yasa kuralları bu çalışmayı sınırlıyor mu, kontrol ettim mi?",
    "Kullandığım kod, veri, görsel ya da kitaplığın lisansı kullanımıma uygun mu?",
    "Başkasından alınan fikir/içerik için kaynak gösterdim mi?",
    "Canlı, kişisel veri ya da başkasının verisi var mı? İzin ve gizlilik düşünüldü mü?",
]


def _temiz(deger, sinir=2000):
    """Tek satır, başlık/maddeyi bozmayan düz metin."""
    s = re.sub(r"\s+", " ", str(deger)).strip()
    s = re.sub(r"^[#>\-*]+\s*", "", s)
    return s[:sinir]


def eklenti_yolu(kok, proje_yolu, eklenti):
    if eklenti != "guvenlik":
        raise ValueError("Bilinmeyen eklenti.")
    return Path(kok) / Path(proje_yolu).parent / "_eklentiler" / Path(proje_yolu).stem / f"{eklenti}.md"


def kayit_klasoru(kok, proje_yolu, eklenti):
    if eklenti not in EKLENTILER:
        raise ValueError("Bilinmeyen eklenti.")
    return Path(kok) / Path(proje_yolu).parent / "_eklentiler" / Path(proje_yolu).stem / eklenti


def kayit_ekle(kok, proje_yolu, eklenti, degerler, simdi=None):
    """Her kayıt ayrı küçük bir dosya: iki cihaz aynı anda yazsa bile çakışma olmaz."""
    tanim = EKLENTILER[eklenti]
    ilk = tanim["alanlar"][0][0]
    if not _temiz(degerler.get(ilk, "")):
        raise ValueError(f"'{tanim['alanlar'][0][1]}' boş olamaz.")
    klasor = kayit_klasoru(kok, proje_yolu, eklenti)
    klasor.mkdir(parents=True, exist_ok=True)
    an = simdi or datetime.now()
    satirlar = [f"### {an:%Y-%m-%d %H:%M}"]
    for anahtar, etiket, tur, sec in tanim["alanlar"]:
        d = _temiz(degerler.get(anahtar, ""))
        if tur == "sec" and d not in sec:
            d = sec[0]
        satirlar.append(f"- **{etiket}:** {d or '-'}")
    yol = klasor / f"{an:%Y%m%d-%H%M%S}-{secrets.token_hex(2)}.md"
    yol.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    return yol


def _kayit_coz(metin, etiketten):
    kayitlar, simdiki = [], None
    for satir in metin.splitlines():
        if satir.startswith("### "):
            simdiki = {"zaman": satir[4:].strip(), "alanlar": {}}
            kayitlar.append(simdiki)
        elif simdiki is not None:
            m = re.match(r"^- \*\*(.+?):\*\*\s?(.*)$", satir)
            if m and m.group(1) in etiketten:
                simdiki["alanlar"][etiketten[m.group(1)]] = m.group(2)
    return kayitlar


def kayitlari_oku(kok, proje_yolu, eklenti):
    """[{'zaman':..., 'alanlar': {anahtar: değer}}] — yeniden eskiye."""
    klasor = kayit_klasoru(kok, proje_yolu, eklenti)
    etiketten = {e: a for a, e, _, _ in EKLENTILER[eklenti]["alanlar"]}
    kayitlar = []
    eski = klasor.parent / f"{eklenti}.md"          # v0.9'daki tek dosya biçimi
    if eski.is_file():
        kayitlar += _kayit_coz(eski.read_text(encoding="utf-8"), etiketten)
    if klasor.is_dir():
        for f in sorted(klasor.glob("*.md")):
            kayitlar += _kayit_coz(f.read_text(encoding="utf-8"), etiketten)
    return kayitlar[::-1]


def yanlislama_sayisi(kok, proje_yolu):
    """Deney günlüğü ve doğrulama kayıtlarındaki 'yanlışlandı' sayısı."""
    n = 0
    for e, anahtar in (("deney-gunlugu", "sonuc"), ("dogrulama", "durum")):
        n += sum(1 for k in kayitlari_oku(kok, proje_yolu, e)
                 if k["alanlar"].get(anahtar) == "yanlışlandı")
    return n


def guvenlik_kaydet(kok, proje_yolu, isaretler, not_metni=""):
    """isaretler: soru sırasına göre bool listesi. Dosyanın üzerine yazar (güncel durum)."""
    if len(isaretler) != len(GUVENLIK_SORULARI):
        raise ValueError("Liste uzunluğu soru sayısıyla aynı olmalı.")
    yol = eklenti_yolu(kok, proje_yolu, "guvenlik")
    yol.parent.mkdir(parents=True, exist_ok=True)
    satirlar = ["# Güvenlik, etik ve lisans kontrolü", "",
                f"Son güncelleme: {datetime.now():%Y-%m-%d %H:%M}", ""]
    for soru, ok in zip(GUVENLIK_SORULARI, isaretler):
        satirlar.append(f"- [{'x' if ok else ' '}] {soru}")
    if _temiz(not_metni):
        satirlar += ["", f"Not: {_temiz(not_metni)}"]
    yol.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    return yol


def guvenlik_oku(kok, proje_yolu):
    yol = eklenti_yolu(kok, proje_yolu, "guvenlik")
    if not yol.exists():
        return [False] * len(GUVENLIK_SORULARI), ""
    metin = yol.read_text(encoding="utf-8")
    isaret = re.findall(r"^- \[( |x)\]", metin, flags=re.M)
    isaret = [i == "x" for i in isaret][:len(GUVENLIK_SORULARI)]
    isaret += [False] * (len(GUVENLIK_SORULARI) - len(isaret))
    m = re.search(r"^Not: (.*)$", metin, flags=re.M)
    return isaret, (m.group(1) if m else "")
