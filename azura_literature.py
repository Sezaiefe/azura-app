#!/usr/bin/env python3
"""
azura_literature.py  (AZURA v0.6 - Literatür taraması)

arXiv'in resmi, ücretsiz arama arayüzünü kullanır (API anahtarı gerekmez).
Yapay zekâ KULLANMAZ: listelenen her makale arXiv veritabanından gelen gerçek bir
kayıttır ve bağlantısı vardır. Uydurma kaynak üretmek bu yapıda mümkün değildir.

Dikkat: arXiv'deki yazılar "ön baskı"dır; hakem değerlendirmesinden geçmemiş olabilir.
Kaydettiğin her kaynak notu `doğrulandı: hayır` ile başlar. Bunu sen, makaleyi okuyup
anahtar iddiayı kontrol edince elle `evet` yaparsın.

arXiv kullanım kuralı gereği istekler arasında en az 3 saniye beklenir.
"""

import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from azura_index import frontmatter_oku, govde_oku, guvenli_ad

ARXIV_API = "https://export.arxiv.org/api/query"
KULLANICI_AJANI = "AZURA-Research-Lab/0.6 (kisisel arastirma araci)"
MAKS_YANIT_BAYT = 2 * 1024 * 1024      # 2 MB'tan büyük yanıtı reddet
BEKLEME_SANIYE = 3.0
LITERATUR_KLASORU = "Literatür"

_NS = {"a": "http://www.w3.org/2005/Atom",
       "x": "http://arxiv.org/schemas/atom"}
# yeni (2301.01234v2) ve eski (hep-th/9901001) arXiv kimlikleri
_ARXIV_ID = re.compile(r"^(\d{4}\.\d{4,5}|[a-z\-]+(\.[A-Z]{2})?/\d{7})(v\d+)?$")

_son_istek = [0.0]


class LiteraturHatasi(Exception):
    """Kullanıcıya olduğu gibi gösterilebilecek anlaşılır hata."""


def _tek_satir(metin):
    return " ".join(str(metin or "").split())


# ---------------------------------------------------------------------------
# Arama
# ---------------------------------------------------------------------------
def sorgu_olustur(metin):
    """'dark energy  supernova' -> 'all:dark AND all:energy AND all:supernova'"""
    kelimeler = re.findall(r"[^\W_]+", str(metin), flags=re.UNICODE)[:12]
    if not kelimeler:
        raise LiteraturHatasi("Aramak için en az bir kelime yaz.")
    return " AND ".join(f"all:{k}" for k in kelimeler)


def atom_coz(xml_metni):
    """arXiv Atom yanıtını makale sözlüklerine çevirir. Kimliği geçersiz kayıtları atar."""
    try:
        kok = ET.fromstring(xml_metni)
    except ET.ParseError as hata:
        raise LiteraturHatasi(f"arXiv yanıtı okunamadı ({hata}).") from hata

    makaleler = []
    for e in kok.findall("a:entry", _NS):
        url = _tek_satir(e.findtext("a:id", "", _NS))
        m = re.match(r"^https?://arxiv\.org/abs/(.+)$", url)
        if not m or not _ARXIV_ID.match(m.group(1)):
            continue                                    # hata kaydı ya da beklenmeyen biçim
        arxiv_id = m.group(1)
        baslik = _tek_satir(e.findtext("a:title", "", _NS))
        if not baslik:
            continue
        pdf = ""
        for l in e.findall("a:link", _NS):
            if l.get("title") == "pdf" and str(l.get("href", "")).startswith(("http://arxiv.org/", "https://arxiv.org/")):
                pdf = l.get("href")
        yayin = _tek_satir(e.findtext("a:published", "", _NS))
        kategori = e.find("x:primary_category", _NS)
        makaleler.append({
            "arxiv": arxiv_id,
            "url": f"https://arxiv.org/abs/{arxiv_id}",
            "pdf": pdf or f"https://arxiv.org/pdf/{arxiv_id}",
            "baslik": baslik,
            "ozet": _tek_satir(e.findtext("a:summary", "", _NS)),
            "yazarlar": [_tek_satir(a.findtext("a:name", "", _NS)) for a in e.findall("a:author", _NS)
                         if _tek_satir(a.findtext("a:name", "", _NS))],
            "yil": yayin[:4] if re.match(r"^\d{4}", yayin) else "",
            "tarih": yayin[:10],
            "kategori": kategori.get("term") if kategori is not None else "",
            "doi": _tek_satir(e.findtext("x:doi", "", _NS)),
            "dergi": _tek_satir(e.findtext("x:journal_ref", "", _NS)),
        })
    return makaleler


def arxiv_ara(metin, adet=10, istek=None, bekle=True):
    """
    arXiv'de arar. `istek` test için sahte bir fonksiyon olabilir: istek(url) -> bytes.
    """
    sorgu = sorgu_olustur(metin)
    adet = max(1, min(int(adet), 25))
    url = ARXIV_API + "?" + urllib.parse.urlencode(
        {"search_query": sorgu, "start": 0, "max_results": adet,
         "sortBy": "relevance", "sortOrder": "descending"})

    if bekle:
        gecen = time.monotonic() - _son_istek[0]
        if gecen < BEKLEME_SANIYE:
            raise LiteraturHatasi(
                f"arXiv kuralı gereği istekler arası en az {BEKLEME_SANIYE:.0f} saniye bekle "
                f"({BEKLEME_SANIYE - gecen:.0f} sn kaldı).")
        _son_istek[0] = time.monotonic()

    try:
        ham = (istek or _http_al)(url)
    except LiteraturHatasi:
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as hata:
        raise LiteraturHatasi(
            "arXiv'e bağlanılamadı. İnternet bağlantını kontrol et ve biraz sonra tekrar dene "
            f"({type(hata).__name__}).") from hata
    return atom_coz(ham)


def _http_al(url):
    if not url.startswith("https://export.arxiv.org/"):
        raise LiteraturHatasi("Yalnızca arXiv adresine istek atılabilir.")
    istek = urllib.request.Request(url, headers={"User-Agent": KULLANICI_AJANI})
    with urllib.request.urlopen(istek, timeout=20) as yanit:
        veri = yanit.read(MAKS_YANIT_BAYT + 1)
    if len(veri) > MAKS_YANIT_BAYT:
        raise LiteraturHatasi("arXiv yanıtı beklenenden çok büyük, reddedildi.")
    return veri


# ---------------------------------------------------------------------------
# Kütüphane (vault içinde Literatür/ klasörü)
# ---------------------------------------------------------------------------
def kaynaklari_topla(kok):
    """Literatür/ klasöründeki `tür: makale` notlarını okur."""
    kok = Path(kok).resolve()
    klasor = kok / LITERATUR_KLASORU
    sonuc = []
    if not klasor.is_dir():
        return sonuc
    for yol in sorted(klasor.glob("*.md")):
        try:
            metin = yol.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        v = frontmatter_oku(metin)
        if str(v.get("tür", "")).lower() != "makale":
            continue
        sonuc.append({
            "ad": yol.stem,
            "yol": yol.relative_to(kok),
            "arxiv": str(v.get("arxiv", "")),
            "kaynak": str(v.get("kaynak", "")),
            "yil": str(v.get("yıl", "")),
            "yazarlar": str(v.get("yazarlar", "")),
            "proje": str(v.get("proje", "")),
            "dogrulandi": str(v.get("doğrulandı", "hayır")),
        })
    return sonuc


def _kaynak_adi(m):
    soyad = (m["yazarlar"][0].split()[-1] if m["yazarlar"] else "Yazarsiz")
    kelimeler = re.findall(r"[^\W_]+", m["baslik"])[:5]
    return guvenli_ad(f"{soyad} {m['yil']} {' '.join(kelimeler)}".strip())


def kaynak_notu_olustur(kok, makale, proje=""):
    """
    Literatür/<Soyad Yıl Başlık>.md notunu oluşturur. Aynı arXiv kimliği zaten kayıtlıysa
    yenisini yazmaz, ValueError fırlatır. Vault'a göre göreli yolu (Path) döner.
    """
    kok = Path(kok).resolve()
    arxiv_id = str(makale.get("arxiv", ""))
    if not _ARXIV_ID.match(arxiv_id):
        raise ValueError("Geçersiz arXiv kimliği, kaydedilmedi.")
    temel_id = re.sub(r"v\d+$", "", arxiv_id)
    for k in kaynaklari_topla(kok):
        if re.sub(r"v\d+$", "", k["arxiv"]) == temel_id:
            raise ValueError(f"Bu makale zaten kayıtlı: {k['yol'].as_posix()}")

    ad = _kaynak_adi(makale)
    if not ad:
        raise ValueError("Makale için geçerli bir dosya adı üretilemedi.")
    klasor = kok / LITERATUR_KLASORU
    klasor.mkdir(parents=True, exist_ok=True)
    hedef = klasor / f"{ad}.md"
    sayac = 2
    while hedef.exists():                       # farklı makale, aynı ad: üzerine yazma
        hedef = klasor / f"{ad} {sayac}.md"
        sayac += 1
    if klasor.resolve() not in hedef.resolve().parents:
        raise ValueError("Geçersiz dosya yolu.")

    proje = _tek_satir(proje)
    satirlar = [
        "---",
        "tür: makale",
        f"arxiv: {arxiv_id}",
        f"kaynak: {makale['url']}",
        f"başlık: {_tek_satir(makale['baslik'])}",
        f"yazarlar: {', '.join(makale['yazarlar'][:6]).replace('[', '').replace(']', '')}"
        + (" ve diğerleri" if len(makale["yazarlar"]) > 6 else ""),
        f"yıl: {makale['yil']}",
        f"alan: {makale['kategori']}",
        f"proje: {proje}",
        "yayın: arXiv ön baskı (hakem değerlendirmesinden geçmemiş olabilir)",
        "doğrulandı: hayır",
        "---",
        f"# {_tek_satir(makale['baslik'])}",
        "",
        f"- Bağlantı: {makale['url']}",
        f"- PDF: {makale['pdf']}",
    ]
    if makale.get("doi"):
        satirlar.append(f"- DOI: {makale['doi']}")
    if makale.get("dergi"):
        satirlar.append(f"- Dergi bilgisi (yazarlar bildirdi): {makale['dergi']}")
    satirlar += [
        "",
        "## Özet (arXiv'den, yazarların kendi metni)",
        makale["ozet"] or "(özet yok)",
        "",
        "## Kendi cümlelerimle özet",
        "",
        "## Anlamadığım yerler",
        "",
        "## Doğrulama",
        "- [ ] Anahtar iddiayı kendim türettim ya da kodla denedim",
        "- [ ] Başka bir kaynakta aynı sonucu gördüm",
        "",
    ]
    hedef.write_text("\n".join(satirlar), encoding="utf-8")
    return hedef.relative_to(kok)
