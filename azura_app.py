#!/usr/bin/env python3
"""
azura_app.py  (AZURA v0.8 - Ar-Ge laboratuvarı: yeni tasarım, proje tipi ve TRL)

Markdown proje notlarını bir web arayüzünde gösterir.
Sol menü: Yeni proje, Ara, Projeler, Dosyalar, ve bilim alanlarına göre proje ağacı.

Vault'a yalnızca senin bastığın düğmelerle yazar (not gövdesi, kayıt, dosya, yeni proje):
  - "Kaydet" (Notu düzenle) -> yalnızca not gövdesini değiştirir, frontmatter'a dokunmaz
  - "Projeyi oluştur"  -> <Alan>/<Proje adı>.md notu açar
  - "Yükle"            -> <Alan>/_dosyalar/<Proje adı>/<Tür>/ klasörüne dosya koyar
  - "INDEX.md dosyasını güncelle" -> INDEX.md yazar

Kurulum (bir kerelik):
    python -m pip install streamlit

Çalıştırma (vault klasöründe, azura_index.py ile aynı yerden):
    python -m streamlit run azura_app.py
"""

import sys
from datetime import datetime
from pathlib import Path

import streamlit as st

from azura_assistant import AsistanHatasi, api_hazir, ara, cevap_uret, indeks_olustur
from azura_brainstorm import (bolum_oku, bosluk_analizi, fikir_devam, fikir_uret,
                              ortak_kavramlar, soru_kontrol)
from azura_literature import LiteraturHatasi, arxiv_ara, kaynak_notu_olustur, kaynaklari_topla
from azura_eklenti import (EKLENTILER, GUVENLIK_SORULARI, guvenlik_kaydet, guvenlik_oku,
                            kayit_ekle, kayitlari_oku, yanlislama_sayisi)
from azura_senkron import (SenkronHatasi, VERI_KLASORU, ayar, bulut_modu, cek, giris_dene,
                           gonder as depoya_gonder)
from azura_ui import (alt_baslik, baslik, cip, dogrulama_cipi, durum_cipi, etiket_cipleri, html_yaz,
                      marka_blogu, satir, stil, tip_cipi, trl_cubugu)
from azura_index import (DOSYA_TURLERI, DURUM_SIRASI, TIPLER, TRL_ACIKLAMA, VARSAYILAN_KATEGORILER,
                         dosya_kaydet, dosyalari_listele, durum_anahtari,
                         indeks_yaz, NotCakismasi, not_govdesi_kaydet, not_ozeti, zip_ice_aktar, proje_olustur, projeleri_topla,
                         govde_oku, yedek_zip)

MAKS_INDIRME_MB = 20          # bundan büyük dosyalar için "İndir" düğmesi gösterilmez
YENI_ALAN = "Yeni alan oluştur…"
SA_TIPLER = {"Araştırma": "araştırma", "Geliştirme": "geliştirme", "Ar-Ge (ikisi birden)": "ar-ge"}
TRL_SECENEKLER = ["Bilmiyorum / henüz yok"] + [f"{n} · {TRL_ACIKLAMA[n]}" for n in range(1, 10)]
FO_MODLAR = {"Sorum hazır: birlikte geliştirelim": "gelistir",
             "Sorum yok: konumdan soru adayları çıkaralım": "soru_bul"}


def dogrulandi_mi(metin):
    """'hayır', '-' ya da boş değilse doğrulama bilgisi var sayılır."""
    m = str(metin).strip().lower().rstrip(".")
    return m not in {"", "-", "hayır", "hayir"}


def boyut_metni(bayt):
    if bayt < 1024:
        return f"{bayt} B"
    if bayt < 1024 ** 2:
        return f"{bayt / 1024:.0f} KB"
    return f"{bayt / 1024 ** 2:.1f} MB"


# ------------------------------------------------------------------ Sayfa ayarı
st.set_page_config(page_title="AZURA Ar-Ge Laboratuvarı", page_icon="🪐", layout="wide")
stil()

# ------------------------------------------------------------------ Bulut modu: giriş kapısı + senkron
BULUT = bulut_modu(st.secrets)
SIFRE = ayar("AZURA_SIFRE", st.secrets)
if BULUT and not SIFRE:
    st.error("Bulut modunda AZURA_SIFRE tanımlı olmalı; güvenlik için uygulama kapalı.")
    st.stop()
if SIFRE and not st.session_state.get("giris"):
    st.title("AZURA")
    with st.form("giris_formu"):
        girilen = st.text_input("Parola", type="password")
        if st.form_submit_button("Giriş"):
            sonuc = giris_dene(girilen, SIFRE)
            if sonuc == "ok":
                st.session_state["giris"] = True
                st.rerun()
            st.error("Çok fazla başarısız deneme; 10 dakika sonra tekrar dene." if sonuc == "kilitli"
                     else "Parola yanlış.")
    st.stop()
if BULUT and not st.session_state.get("veri_hazir"):
    try:
        with st.spinner("Veri deposu indiriliyor..."):
            cek(st.secrets)
        st.session_state["veri_hazir"] = True
    except SenkronHatasi as hata:
        st.error(f"Veri deposuna bağlanılamadı: {hata}")
        st.stop()


def yaz_sonrasi(mesaj):
    """Bulut modunda yazılan değişikliği depoya iter; yerelde hiçbir şey yapmaz."""
    if not BULUT:
        return
    try:
        depoya_gonder(mesaj, st.secrets)
    except SenkronHatasi as hata:
        st.error(f"Kaydedildi ama depoya gönderilemedi (sayfayı kapatmadan tekrar dene): {hata}")


st.session_state.setdefault("sayfa", "genel")      # genel | proje | yeni | dosyalar
st.session_state.setdefault("secili", None)


def git(sayfa, secili=None):
    st.session_state["sayfa"] = sayfa
    if secili is not None:
        st.session_state["secili"] = secili


def ac(yol_s):
    """Projeyi aç ve arama kutusunu temizle."""
    git("proje", yol_s)
    st.session_state["arama"] = ""


def lit_ara_git(sorgu):
    """Fikir ortağının önerdiği aramayı Literatür sayfasına taşır (aramayı sen başlatırsın)."""
    st.session_state["sayfa"] = "literatur"
    st.session_state["lit_sorgu_kutu"] = sorgu
    st.session_state["arama"] = ""


def yeni_icin(kategori):
    st.session_state["sayfa"] = "yeni"
    st.session_state["yeni_kat_sec"] = kategori
    st.session_state["arama"] = ""


# ------------------------------------------------------------------ Kenar çubuğu iskeleti
ust = st.sidebar.container()
agac = st.sidebar.container()
alt = st.sidebar.container()

varsayilan = sys.argv[1] if len(sys.argv) > 1 else str(Path.cwd())
with alt:
    st.divider()
    with st.expander("Ayarlar"):
        if BULUT:
            vault_metni = str(VERI_KLASORU)
            st.caption("Bulut modu: veri özel GitHub deposunda.")
            if st.button("Depodan yenile", key="yenile_btn"):
                try:
                    cek(st.secrets)
                    st.toast("Güncellendi.")
                    st.rerun()
                except SenkronHatasi as hata:
                    st.error(str(hata))
        else:
            vault_metni = st.text_input("Vault klasörü", value=varsayilan, key="vault_yolu")
        index_btn = st.button("INDEX.md dosyasını güncelle", key="index_btn")
        yedek_yer = st.container()
        ice_yer = st.container()

kok = Path(vault_metni).expanduser()
if not kok.is_dir():
    st.error(f"'{vault_metni}' bir klasör değil. Sol alttaki Ayarlar'dan doğru yolu yaz.")
    st.stop()
kok = kok.resolve()

with ice_yer:
    zipf = st.file_uploader("Eski notları içe aktar (zip)", type=["zip"], key="ice_zip")
    if zipf is not None and st.button("İçe aktar", key="ice_btn"):
        try:
            sonuc = zip_ice_aktar(kok, zipf.getvalue())
            if sonuc["yazilan"]:
                yaz_sonrasi(f"{len(sonuc['yazilan'])} dosya içe aktarıldı")
            st.success(f"Eklenen: {len(sonuc['yazilan'])} · Atlanan: {len(sonuc['atlanan'])} "
                       "(var olanın üzerine yazılmaz)")
        except ValueError as hata:
            st.error(str(hata))

with yedek_yer:
    if st.button("Yedek hazırla (zip)", key="yedek_btn"):
        st.session_state["yedek_bayt"] = yedek_zip(kok)
    if st.session_state.get("yedek_bayt"):
        st.download_button("Yedeği indir", data=st.session_state["yedek_bayt"],
                           file_name="azura_yedek.zip", mime="application/zip", key="yedek_dl")

projeler, atlanan = projeleri_topla(kok, "INDEX.md")
for p in projeler:
    p["yol_s"] = p["yol"].as_posix()
by_yol = {p["yol_s"]: p for p in projeler}

if index_btn:
    (kok / "INDEX.md").write_text(indeks_yaz(projeler, atlanan), encoding="utf-8")
    yaz_sonrasi("INDEX.md güncellendi")
    st.toast("INDEX.md güncellendi.")

# Alanlar (kategoriler): vault'taki ilk klasörler + öneri listesi
kategoriler = {}
for p in projeler:
    kategoriler.setdefault(p["kategori"], []).append(p)
dolu = sorted(kategoriler, key=lambda k: (k == "Kategorisiz", k.lower()))
dolu_kucuk = {k.lower() for k in dolu}
bos = [k for k in VARSAYILAN_KATEGORILER if k.lower() not in dolu_kucuk]

sayfa = st.session_state["sayfa"]
secili_p = by_yol.get(st.session_state.get("secili"))
if sayfa == "proje" and secili_p is None:
    sayfa = "genel"

# ------------------------------------------------------------------ Kenar çubuğu içeriği
with ust:
    html_yaz(marka_blogu())

    def nav(etiket, anahtar, hedef, ikon):
        st.button(etiket, key=anahtar, icon=ikon, on_click=git, args=(hedef,),
                  type="primary" if sayfa == hedef else "secondary")

    nav("Yeni proje", "nav_yeni", "yeni", ":material/add:")
    arama = st.text_input("Ara", placeholder="Ara: ad, etiket, not içeriği",
                          label_visibility="collapsed", key="arama")
    nav("Projeler", "nav_genel", "genel", ":material/space_dashboard:")
    nav("Dosyalar", "nav_dosyalar", "dosyalar", ":material/folder_open:")
    nav("Fikir atölyesi", "nav_fikir", "fikir", ":material/lightbulb:")
    nav("Literatür", "nav_literatur", "literatur", ":material/menu_book:")
    nav("Asistan", "nav_asistan", "asistan", ":material/forum:")

with agac:
    st.caption("ALANLAR")
    if not dolu:
        st.caption("Henüz proje yok.")
    for k in dolu:
        liste = sorted(kategoriler[k], key=durum_anahtari)
        acik = sayfa == "proje" and secili_p is not None and secili_p["kategori"] == k
        with st.expander(f"{k} ({len(liste)})", expanded=acik):
            for p in liste:
                st.button(p["ad"], key=f"p::{p['yol_s']}",
                          type="primary" if (sayfa == "proje" and p is secili_p) else "secondary",
                          on_click=git, args=("proje", p["yol_s"]))
    if bos:
        with st.expander("Diğer alanlar"):
            for k in bos:
                st.button(f"＋ {k}", key=f"bos::{k}", on_click=yeni_icin, args=(k,))


# ------------------------------------------------------------------ Sayfa: arama
def not_metni(p):
    try:
        return (kok / p["yol"]).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


if arama.strip():
    terim = arama.strip().lower()
    sonuclar = []
    for p in projeler:
        alanlar = " ".join([p["ad"], p["alan"], p["kategori"], " ".join(p["etiketler"])]).lower()
        if terim in alanlar or terim in not_metni(p).lower():
            sonuclar.append(p)
    st.title(f"Arama: {arama.strip()}")
    st.caption(f"{len(sonuclar)} sonuç")
    for p in sorted(sonuclar, key=durum_anahtari):
        with st.container(border=True):
            st.markdown(f"**{p['ad']}** · {p['kategori']} · {p['durum']}")
            st.button("Aç", key=f"ara::{p['yol_s']}", on_click=ac, args=(p["yol_s"],))
    st.stop()

# ------------------------------------------------------------------ Sayfa: asistan
API_OTURUM_LIMITI = 25      # bir tarayıcı oturumunda en fazla bu kadar API çağrısı

if sayfa == "asistan":
    st.title("Asistan")
    st.caption("Yalnızca vault'undaki notlarda arar ve kaynağını gösterir. "
               "Notlarında yoksa bulamadım der, uydurmaz.")
    hazir, api_mesaji = api_hazir()
    st.session_state.setdefault("api_cagri", 0)

    with st.form("asistan_formu"):
        soru = st.text_area("Sorun", height=90,
                            placeholder="Örn: Leidenfrost projesinde neyi test ettim?")
        uret = st.checkbox(
            "Yapay zekâyla cevap üret (bulunan parçaları Claude API'ye gönderir, ücretlidir)",
            value=False, disabled=not hazir, help=api_mesaji)
        sor = st.form_submit_button("Sor")
    if not hazir:
        st.caption(f"Yapay zekâ cevabı kapalı: {api_mesaji} Arama ise API'siz çalışır.")

    if sor:
        if not soru.strip():
            st.warning("Önce bir soru yaz.")
            st.stop()
        parcalar = indeks_olustur(kok, projeler, kaynaklari_topla(kok))
        bulunan = ara(parcalar, soru)
        if not bulunan:
            st.warning("Notlarında bu soruyla eşleşen bir şey bulamadım.")
            st.stop()

        if uret and hazir:
            if st.session_state["api_cagri"] >= API_OTURUM_LIMITI:
                st.error(f"Bu oturumda {API_OTURUM_LIMITI} API çağrısına ulaştın. "
                         "Sayfayı yenileyerek sıfırlayabilirsin.")
            else:
                try:
                    st.session_state["api_cagri"] += 1
                    cevap = cevap_uret(soru, bulunan)
                    with st.container(border=True):
                        st.markdown(cevap["metin"])
                        if cevap["uyari"]:
                            st.warning(cevap["uyari"])
                        st.caption("Bu cevap yapay zekâdan geldi: kaynakları açıp kendin doğrula. "
                                   f"Bu oturumda API çağrısı: {st.session_state['api_cagri']}"
                                   f"/{API_OTURUM_LIMITI}")
                except AsistanHatasi as hata:
                    st.error(str(hata))
                except Exception as hata:       # ağ, anahtar, limit vb.
                    st.error(f"API hatası ({type(hata).__name__}): {str(hata)[:200]}")

        st.subheader(f"Kaynaklar ({len(bulunan)})")
        for i, s in enumerate(bulunan, 1):
            with st.container(border=True):
                st.markdown(f"**[{i}] {s['proje']}** · {s['baslik']}")
                st.caption(f"Eşleşen kelimeler: {', '.join(s['eslesen'])} · puan {s['skor']}")
                st.markdown(s["metin"][:600] + ("…" if len(s["metin"]) > 600 else ""))
                if s["yol"] in by_yol:
                    st.button("Projeyi aç", key=f"as::{i}::{s['yol']}", on_click=ac, args=(s["yol"],))
                elif s.get("tur") == "makale":
                    st.caption(f"Kaynak notu: {s['yol']}")
    st.stop()

# ------------------------------------------------------------------ Sayfa: literatür
if sayfa == "literatur":
    st.title("Literatür")
    st.caption("arXiv'de arar. Çıkan her kayıt gerçek bir makaledir ve bağlantısı vardır; yapay zekâ "
               "kullanılmaz. arXiv ön baskıdır: hakem değerlendirmesinden geçmemiş olabilir. "
               "İngilizce anahtar kelimelerle ara (örn: dark energy supernova).")

    with st.form("literatur_formu"):
        sorgu = st.text_input("Arama", placeholder="Örn: Hopfield network capacity", key="lit_sorgu_kutu")
        adet = st.slider("Sonuç sayısı", 3, 20, 8)
        ara_btn = st.form_submit_button("Ara")

    if ara_btn:
        try:
            st.session_state["lit_sonuc"] = arxiv_ara(sorgu, adet)
            st.session_state["lit_sorgu"] = sorgu
        except LiteraturHatasi as hata:
            st.session_state["lit_sonuc"] = []
            st.error(str(hata))

    sonuclar = st.session_state.get("lit_sonuc", [])
    if st.session_state.get("lit_sorgu") and not sonuclar and not ara_btn:
        st.info("Bu aramada sonuç yok.")
    proje_adlari = [""] + sorted(p["ad"] for p in projeler)
    for i, m in enumerate(sonuclar):
        with st.container(border=True):
            st.markdown(f"**{m['baslik']}**")
            st.caption(f"{', '.join(m['yazarlar'][:4])}{' ve diğerleri' if len(m['yazarlar']) > 4 else ''} · "
                       f"{m['yil']} · {m['kategori']} · arXiv:{m['arxiv']}")
            with st.expander("Özet (yazarların kendi metni)"):
                st.write(m["ozet"] or "(özet yok)")
            c1, c2, c3 = st.columns([1, 1, 3])
            c1.link_button("arXiv", m["url"])
            c2.link_button("PDF", m["pdf"])
            with c3.form(f"kaydet::{i}"):
                proje_sec = st.selectbox("Bağlı proje (isteğe bağlı)", proje_adlari, key=f"lps::{i}")
                kaydet = st.form_submit_button("Kütüphaneye ekle")
            if kaydet:
                try:
                    yol = kaynak_notu_olustur(kok, m, proje_sec)
                    yaz_sonrasi("Literatür notu eklendi")
                    st.success(f"Kaydedildi: {yol.as_posix()}  (doğrulandı: hayır)")
                except (ValueError, OSError) as hata:
                    st.warning(str(hata))

    st.divider()
    kayitli = kaynaklari_topla(kok)
    st.subheader(f"Kütüphanem ({len(kayitli)})")
    if not kayitli:
        st.caption("Henüz kayıtlı kaynak yok.")
    for k in kayitli:
        dog = k["dogrulandi"].strip().lower().rstrip(".")
        durum_m = ":green[doğrulandı]" if dog not in {"", "-", "hayır", "hayir"} else ":red[doğrulanmadı]"
        st.markdown(f"- **{k['ad']}** · {durum_m}" + (f" · proje: {k['proje']}" if k["proje"] else "")
                    + (f" · [arXiv]({k['kaynak']})" if k["kaynak"].startswith("https://arxiv.org/") else ""))
    st.stop()

# ------------------------------------------------------------------ Sayfa: fikir atölyesi
if sayfa == "fikir":
    st.title("Fikir atölyesi")
    st.caption("Ne araştıracağını ya da geliştireceğini bulmana yardım eder. Soruyu ya da problemi sen seçersin "
               "ve kendi cümlelerinle yazarsın; buradaki her öneri doğrulanmamış bir fikirdir.")
    sek_bosluk, sek_soru, sek_ortak = st.tabs(["Boşluklar", "Soru atölyesi", "Fikir ortağı"])

    # ---- 1) Boşluklar
    with sek_bosluk:
        bulgular = bosluk_analizi(kok, projeler, kaynaklari_topla(kok))
        if not bulgular:
            st.success("Belirgin bir boşluk bulunamadı.")
        else:
            st.caption(f"{len(bulgular)} bulgu · öncelik 1 en acil. Kural tabanlı bir kontrol; yanılabilir.")
        for i, b in enumerate(bulgular):
            with st.container(border=True):
                st.markdown(f"**{b['proje'] or 'Genel'}** · {b['tur']} · öncelik {b['oncelik']}")
                st.write(b["mesaj"])
                st.caption(b["oneri"])
                if b["yol"] in by_yol:
                    st.button("Projeyi aç", key=f"bo::{i}::{b['yol']}", on_click=ac, args=(b["yol"],))
        baglar = ortak_kavramlar(kok, projeler)
        st.subheader("Olası bağlantılar")
        if not baglar:
            st.caption("Farklı alanlarda ortak kavram taşıyan proje çifti bulunamadı.")
        else:
            st.caption("Otomatik eşleşme, anlamsız olabilir. Bir fikir kıvılcımı olarak bak.")
        for b in baglar:
            st.markdown(f"- **{b['a']}** ({b['alan_a']}) ↔ **{b['b']}** ({b['alan_b']}): "
                        + ", ".join(b["kavramlar"]))

    # ---- 2) Soru atölyesi
    with sek_soru:
        sa_tip_etiket = st.radio("Ne tür bir proje?", list(SA_TIPLER), horizontal=True, key="sa_tip")
        sa_tip = SA_TIPLER[sa_tip_etiket]
        arastirma = sa_tip in ("araştırma", "ar-ge")
        gelistirme = sa_tip in ("geliştirme", "ar-ge")
        st.caption("Kutuları kendi cümlelerinle doldur. Zorunlu olanlar boş kalamaz: "
                   + ("soru, çürütme ölçütü, ilk küçük test" if arastirma else "")
                   + (" · " if arastirma and gelistirme else "")
                   + ("problem, başarı ölçütü, ilk prototip" if gelistirme else "") + ".")
        sa_soru = sa_hipotez = sa_curut = sa_test = sa_onbilgi = ""
        sa_problem = sa_olcut = sa_prototip = sa_risk = ""
        sa_trl_sec = TRL_SECENEKLER[0]
        with st.form("soru_atolyesi"):
            sa_ad = st.text_input("Proje adı", key="sa_ad")
            sa_kat = st.selectbox("Alan (klasör)", dolu + bos + [YENI_ALAN], key="sa_kat")
            sa_yeni = st.text_input("Yeni alan adı (yukarıda 'Yeni alan oluştur…' seçtiysen)", key="sa_yeni")
            if arastirma:
                sa_soru = st.text_area("1. Araştırma sorum (tek soru)", height=80, key="sa_soru")
                sa_hipotez = st.text_area("2. Hipotezim (sorunun olası cevabı)", height=80, key="sa_hipotez")
                sa_curut = st.text_area("3. Hangi sonuç hipotezimi çürütür?", height=80, key="sa_curut")
                sa_test = st.text_area("4. İlk küçük test (en fazla 2 hafta, ücretsiz araçlarla)", height=80, key="sa_test")
                sa_onbilgi = st.text_area("5. Bunun için öğrenmem gerekenler (isteğe bağlı)", height=60, key="sa_onbilgi")
            if gelistirme:
                sa_problem = st.text_area("Problem: kimin hangi sorununu çözüyorsun?", height=80, key="sa_problem")
                sa_olcut = st.text_area("Başarı ölçütü: 'bitti' neye göre karar verilecek? (ölçülebilir)",
                                        height=80, key="sa_olcut")
                sa_prototip = st.text_area("İlk prototip: en küçük çalışan sürüm (en fazla 2 hafta)",
                                           height=80, key="sa_prototip")
                sa_risk = st.text_area("En büyük risk ya da bilinmeyen (isteğe bağlı)", height=60, key="sa_risk")
                sa_trl_sec = st.selectbox("Hazırlık seviyesi (TRL)", TRL_SECENEKLER, key="sa_trl")
            sa_etiket = st.text_input("Etiketler (virgülle ayır)", key="sa_etiket")
            b1, b2 = st.columns(2)
            kontrol_btn = b1.form_submit_button("Soruyu kontrol et" if arastirma else "Formu kontrol et")
            olustur_btn = b2.form_submit_button("Projeyi oluştur")

        if kontrol_btn or olustur_btn:
            uyarilar = soru_kontrol(sa_soru) if arastirma else []
            for u in uyarilar:
                st.warning(u)
            if kontrol_btn and not uyarilar and (not arastirma or sa_soru.strip()):
                st.success("Soru kontrol listesinden geçti. Bu bir ölçüt listesi: sorunun iyi olduğunu garanti etmez."
                           if arastirma else "Form kontrol listesinden geçti.")
        if olustur_btn:
            kategori = sa_yeni.strip() if sa_kat == YENI_ALAN else sa_kat
            if arastirma and not (sa_soru.strip() and sa_curut.strip() and sa_test.strip()):
                st.error("Soru, çürütme ölçütü ve ilk küçük test boş bırakılamaz.")
            elif gelistirme and not (sa_problem.strip() and sa_olcut.strip() and sa_prototip.strip()):
                st.error("Problem, başarı ölçütü ve ilk prototip boş bırakılamaz.")
            elif not kategori:
                st.error("Yeni alanın adını yazmalısın.")
            else:
                ekler = []
                if arastirma:
                    ekler += [("Hipotez", sa_hipotez),
                              ("Hangi sonuç hipotezimi çürütür?", sa_curut),
                              ("İlk küçük test (en fazla 2 hafta)", sa_test),
                              ("Gereken önbilgi", sa_onbilgi)]
                if gelistirme:
                    ekler += [("Problem", sa_problem), ("Başarı ölçütü", sa_olcut),
                              ("İlk prototip (en fazla 2 hafta)", sa_prototip),
                              ("Riskler ve bilinmeyenler", sa_risk)]
                trl = int(sa_trl_sec.split()[0]) if gelistirme and sa_trl_sec[0].isdigit() else None
                try:
                    yol = proje_olustur(
                        kok, kategori, sa_ad, "fikir", "", sa_etiket, "hayır", sa_soru if arastirma else "",
                        ekler=ekler, tip=sa_tip, trl=trl)
                except (ValueError, OSError) as hata:
                    st.error(str(hata))
                else:
                    yaz_sonrasi("Yeni proje (Soru atölyesi)")
                    git("proje", yol.as_posix())
                    st.rerun()

    # ---- 3) Fikir ortağı (API)
    with sek_ortak:
        hazir_f, mesaj_f = api_hazir()
        st.caption("Soruyu sen koyarsın; yapay zekâ onu birlikte geliştirmene yardım eder: varsayımlar, yaklaşım "
                   "yolları, hipotez seçenekleri, en güçlü itiraz. Kaynak yazmaz, 'yeni bir fikir' iddiası yapmaz; "
                   "önerdiği İngilizce aramaları Literatür sayfasında sen çalıştırırsın.")
        if not hazir_f:
            st.info(f"Yapay zekâ kapalı: {mesaj_f} Boşluklar ve Soru atölyesi API'siz çalışır.")
        st.session_state.setdefault("api_cagri", 0)
        st.session_state.setdefault("fikir_gecmis", [])
        st.session_state.setdefault("fikir_mod", "gelistir")

        def sohbeti_sifirla():
            st.session_state["fikir_gecmis"] = []

        with st.form("fikir_ortagi"):
            fo_mod = st.radio("Ne yapalım?", list(FO_MODLAR), key="fo_mod")
            fo_konu = st.text_area("Araştırma sorum (ya da aklındaki konu)", height=100, key="fo_konu")
            fo_seviye = st.text_input(
                "Seviyem", key="fo_seviye",
                value="Lise öğrencisi; matematiği seviyorum, ileri konularda eksiğim var")
            fo_projeler = st.multiselect(
                "Bağlam olarak gönderilecek projeler (isteğe bağlı; yalnızca adı, etiketi ve sorusu gider)",
                sorted(p["ad"] for p in projeler), key="fo_proje")
            fo_iste = st.form_submit_button("Fikir iste (API'ye gönderir, ücretlidir)", disabled=not hazir_f)

        def limit_asildi():
            return st.session_state["api_cagri"] >= API_OTURUM_LIMITI

        if fo_iste:
            if limit_asildi():
                st.error(f"Bu oturumda {API_OTURUM_LIMITI} API çağrısına ulaştın. Sayfayı yenileyerek sıfırlayabilirsin.")
            elif not fo_konu.strip():
                st.warning("Önce bir soru ya da konu yaz.")
            else:
                baglam = []
                for p in projeler:
                    if p["ad"] in fo_projeler:
                        s_ = bolum_oku(govde_oku(not_metni(p)), "Araştırma sorusu")
                        baglam.append({"ad": p["ad"], "kategori": p["kategori"], "durum": p["durum"],
                                       "etiketler": p["etiketler"], "soru": s_})
                mod = FO_MODLAR[fo_mod]
                try:
                    st.session_state["api_cagri"] += 1
                    r = fikir_uret(fo_konu, fo_seviye, baglam, mod=mod)
                    st.session_state["fikir_mod"] = mod
                    st.session_state["fikir_gecmis"] = [
                        {"role": "user", "content": r["istek"], "goster": fo_konu},
                        {"role": "assistant", "content": r["metin"], "uyarilar": r["uyarilar"],
                         "aramalar": r["aramalar"]}]
                except AsistanHatasi as hata:
                    st.error(str(hata))
                except Exception as hata:
                    st.error(f"API hatası ({type(hata).__name__}): {str(hata)[:200]}")

        gecmis = st.session_state["fikir_gecmis"]
        if gecmis:
            st.divider()
            for m in gecmis:
                with st.chat_message(m["role"]):
                    if m["role"] == "user":
                        st.markdown(m.get("goster", m["content"]))
                    else:
                        for u in m.get("uyarilar", []):
                            st.warning(u)
                        st.markdown(m["content"])
            st.caption("Bunlar yapay zekânın önerdiği doğrulanmamış fikirlerdir. Soruyu ve hipotezi kendi "
                       f"cümlelerinle, Soru atölyesinde yaz. Bu oturumda API çağrısı: "
                       f"{st.session_state['api_cagri']}/{API_OTURUM_LIMITI}")
            for i, q in enumerate(gecmis[-1].get("aramalar", [])):
                st.button(f"Literatürde ara: {q}", key=f"fo_ara::{i}", on_click=lit_ara_git, args=(q,))

            with st.form("fikir_devam", clear_on_submit=True):
                fo_mesaj = st.text_area("Devam et: itirazın, sorun ya da yeni fikrin", height=80, key="fo_mesaj")
                fo_gonder = st.form_submit_button("Gönder (API'ye gönderir)", disabled=not hazir_f)
            st.button("Yeni sohbet", key="fo_yeni", on_click=sohbeti_sifirla)

            if fo_gonder:
                if limit_asildi():
                    st.error(f"Bu oturumda {API_OTURUM_LIMITI} API çağrısına ulaştın. Sayfayı yenileyerek sıfırlayabilirsin.")
                elif not fo_mesaj.strip():
                    st.warning("Önce bir mesaj yaz.")
                else:
                    denenecek = gecmis + [{"role": "user", "content": fo_mesaj.strip()}]
                    basarili = False
                    try:
                        st.session_state["api_cagri"] += 1
                        r = fikir_devam(denenecek, mod=st.session_state["fikir_mod"])
                        st.session_state["fikir_gecmis"] = denenecek + [
                            {"role": "assistant", "content": r["metin"], "uyarilar": r["uyarilar"],
                             "aramalar": r["aramalar"]}]
                        basarili = True
                    except AsistanHatasi as hata:
                        st.error(str(hata))
                    except Exception as hata:
                        st.error(f"API hatası ({type(hata).__name__}): {str(hata)[:200]}")
                    if basarili:
                        st.rerun()
    st.stop()

# ------------------------------------------------------------------ Sayfa: yeni proje
if sayfa == "yeni":
    st.title("Yeni proje")
    secenekler = dolu + bos + [YENI_ALAN]
    with st.form("yeni_proje"):
        ad = st.text_input("Proje adı")
        kat_sec = st.selectbox("Alan (klasör)", secenekler, key="yeni_kat_sec")
        yeni_kat = st.text_input("Yeni alan adı", help=f"Yukarıda '{YENI_ALAN}' seçtiysen buraya yaz.")
        durum = st.selectbox("Durum", DURUM_SIRASI, index=DURUM_SIRASI.index("fikir"))
        tip_sec = st.selectbox("Proje tipi (isteğe bağlı)", ["(belirtilmemiş)"] + TIPLER, key="yeni_tip")
        alan = st.text_input("Konu / bilim dalı (isteğe bağlı)",
                             help="Boş bırakırsan alanın adı yazılır.")
        etiketler = st.text_input("Etiketler (virgülle ayır)")
        soru = st.text_area("Araştırma sorusu", height=110,
                            help="Tek, net bir soru. Sonradan notun içinde değiştirebilirsin.")
        gonder = st.form_submit_button("Projeyi oluştur")
    if gonder:
        kategori = kat_sec
        if kat_sec == YENI_ALAN:
            kategori = yeni_kat.strip()
        if not kategori:
            st.error("Yeni alanın adını yazmalısın.")
        else:
            try:
                yol = proje_olustur(kok, kategori, ad, durum, alan, etiketler, "hayır", soru,
                                    tip="" if tip_sec.startswith("(") else tip_sec)
            except (ValueError, OSError) as hata:
                st.error(str(hata))
            else:
                yaz_sonrasi("Yeni proje")
                git("proje", yol.as_posix())
                st.rerun()
    st.stop()

# ------------------------------------------------------------------ Sayfa: dosyalar (hepsi)
if sayfa == "dosyalar":
    st.title("Dosyalar")
    toplam = 0
    for p in sorted(projeler, key=lambda x: (x["kategori"].lower(), x["ad"].lower())):
        d = dosyalari_listele(kok, p["yol"])
        if not d:
            continue
        sayi = sum(len(v) for v in d.values())
        toplam += sayi
        with st.expander(f"{p['kategori']} / {p['ad']} ({sayi})"):
            for tur, liste in d.items():
                for f in liste:
                    st.markdown(f"- **{tur}** · {f.name}")
            st.button("Projeyi aç", key=f"dac::{p['yol_s']}", on_click=ac, args=(p["yol_s"],))
    if toplam == 0:
        st.info("Henüz yüklenmiş dosya yok. Bir projeyi açıp 'Dosyalar' sekmesinden yükleyebilirsin.")
    st.stop()

# ------------------------------------------------------------------ Sayfa: proje
if sayfa == "proje":
    p = secili_p
    st.caption(f"{p['kategori']}")
    st.title(p["ad"])
    html_yaz(satir(durum_cipi(p["durum"]), tip_cipi(p["tip"]), trl_cubugu(p["trl"]),
                   dogrulama_cipi(dogrulandi_mi(p["dogrulandi"]))))
    if p["trl"]:
        st.caption(f"TRL {p['trl']}: {TRL_ACIKLAMA[p['trl']]}")
    if dogrulandi_mi(p["dogrulandi"]):
        st.markdown(f"**Doğrulama notu:** {p['dogrulandi']}")
    html_yaz(alt_baslik(f"Konu: {p['alan']}"))
    html_yaz(satir(etiket_cipleri(p["etiketler"])))
    if p["eksikler"]:
        st.caption("Eksik alanlar: " + ", ".join(p["eksikler"]))

    sek_not, sek_kayit, sek_dosya = st.tabs(["Not", "Kayıtlar", "Dosyalar"])

    with sek_not:
        govde = govde_oku(not_metni(p))
        duzenle_k = f"duzenle::{p['yol_s']}"
        if st.session_state.get(duzenle_k):
            with st.form(f"notf::{p['yol_s']}"):
                yeni_govde = st.text_area("Not (Markdown)", value=govde, height=420)
                k1, k2 = st.columns(2)
                kaydet = k1.form_submit_button("Kaydet", type="primary")
                vazgec = k2.form_submit_button("Vazgeç")
            if kaydet:
                try:
                    if BULUT:
                        try:
                            cek(st.secrets)      # başka cihazdaki son hali al, sonra karşılaştır
                        except SenkronHatasi:
                            pass
                    not_govdesi_kaydet(kok, p["yol"], yeni_govde,
                                       st.session_state.get(duzenle_k + "::ozet"))
                    yaz_sonrasi(f"Not düzenlendi: {p['ad']}")
                    st.session_state[duzenle_k] = False
                    st.rerun()
                except NotCakismasi as hata:
                    st.error(str(hata))
                except (ValueError, OSError) as hata:
                    st.error(str(hata))
            if vazgec:
                st.session_state[duzenle_k] = False
                st.rerun()
        else:
            st.markdown(govde if govde else "_Bu notun içeriği boş._")
            if st.button("Notu düzenle", key=f"duzbtn::{p['yol_s']}", icon=":material/edit:"):
                st.session_state[duzenle_k] = True
                st.session_state[duzenle_k + "::ozet"] = not_ozeti(kok, p["yol"])
                st.rerun()
        bagli = [k for k in kaynaklari_topla(kok) if k["proje"].strip().lower() == p["ad"].lower()]
        if bagli:
            st.markdown("**Bağlı kaynaklar**")
            for k in bagli:
                st.markdown(f"- {k['ad']} · doğrulandı: {k['dogrulandi']}"
                            + (f" · [arXiv]({k['kaynak']})" if k["kaynak"].startswith("https://arxiv.org/") else ""))

    with sek_kayit:
        st.caption("Kayıtlar düz Markdown olarak vault'ta `_eklentiler` klasöründe durur. "
                   f"Yanlışlanan kayıt sayısı: {yanlislama_sayisi(kok, p['yol'])}")
        eknames = list(EKLENTILER) + ["guvenlik"]
        ek_sec = st.radio("Kayıt türü", eknames, horizontal=True, key=f"ek::{p['yol_s']}",
                          format_func=lambda k: EKLENTILER[k]["baslik"] if k in EKLENTILER
                          else "Güvenlik / etik")
        if ek_sec == "guvenlik":
            st.caption("Prototip, deney ya da kod başlamadan önce işaretle. İşaretsiz madde = henüz kontrol etmedim.")
            kayitli, kayitli_not = guvenlik_oku(kok, p["yol"])
            with st.form(f"gv::{p['yol_s']}"):
                isar = [st.checkbox(q, value=v, key=f"gv{i}::{p['yol_s']}")
                        for i, (q, v) in enumerate(zip(GUVENLIK_SORULARI, kayitli))]
                gnot = st.text_input("Not", value=kayitli_not)
                if st.form_submit_button("Kaydet"):
                    guvenlik_kaydet(kok, p["yol"], isar, gnot)
                    yaz_sonrasi("Güvenlik kontrolü güncellendi")
                    st.success("Kaydedildi.")
            if not all(kayitli):
                st.caption("Bu araç güvenliği garanti etmez; riskli işlerde yetişkin gözetimi ve resmi kurallar önce gelir.")
        else:
            tanim = EKLENTILER[ek_sec]
            st.caption(tanim["aciklama"])
            with st.form(f"ekf::{ek_sec}::{p['yol_s']}", clear_on_submit=True):
                degerler = {}
                for anahtar, etiket, tur, sec in tanim["alanlar"]:
                    degerler[anahtar] = (st.selectbox(etiket, sec) if tur == "sec"
                                         else st.text_area(etiket, height=70))
                if st.form_submit_button("Kaydı ekle"):
                    try:
                        kayit_ekle(kok, p["yol"], ek_sec, degerler)
                        yaz_sonrasi(f"Kayıt: {ek_sec}")
                        st.success("Kayıt eklendi.")
                    except (ValueError, OSError) as hata:
                        st.error(str(hata))
            for k in kayitlari_oku(kok, p["yol"], ek_sec)[:30]:
                with st.container(border=True):
                    st.markdown(f"**{k['zaman']}**")
                    for a, d in k["alanlar"].items():
                        st.text(f"{a}: {d}")

    with sek_dosya:
        with st.form(f"yukle::{p['yol_s']}", clear_on_submit=True):
            tur = st.selectbox("Tür", DOSYA_TURLERI,
                               help="Yazılar: makale, rapor, taslak · Veri · Görseller · Diğer")
            yuklenen = st.file_uploader("Dosya seç (birden fazla olabilir)", accept_multiple_files=True)
            gonder = st.form_submit_button("Yükle")
        if gonder:
            if not yuklenen:
                st.warning("Önce bir dosya seç.")
            for f in yuklenen or []:
                try:
                    hedef = dosya_kaydet(kok, p["yol"], tur, f.name, f.getvalue())
                    yaz_sonrasi("Dosya yüklendi")
                    st.success(f"Kaydedildi: {hedef.as_posix()}")
                except (OSError, ValueError) as hata:
                    st.error(f"{f.name}: {hata}")

        dosyalar = dosyalari_listele(kok, p["yol"])
        if not dosyalar:
            st.caption("Bu projeye henüz dosya yüklenmedi.")
        for tur_adi, liste in dosyalar.items():
            st.markdown(f"**{tur_adi}** ({len(liste)})")
            for f in liste:
                bilgi = f.stat()
                a, b = st.columns([4, 1])
                a.markdown(f"{f.name}  \n:gray[{boyut_metni(bilgi.st_size)} · "
                           f"{datetime.fromtimestamp(bilgi.st_mtime):%d.%m.%Y %H:%M}]")
                if bilgi.st_size <= MAKS_INDIRME_MB * 1024 * 1024:
                    b.download_button("İndir", data=f.read_bytes(), file_name=f.name,
                                      key=f"dl::{p['yol_s']}::{tur_adi}::{f.name}")
                else:
                    b.caption("büyük dosya")
        if dosyalar:
            st.caption("Dosyalar şu klasörde: "
                       f"{(p['yol'].parent / '_dosyalar' / p['yol'].stem).as_posix()}")
    st.stop()

# ------------------------------------------------------------------ Sayfa: genel bakış
st.title("Genel bakış")
st.caption("Araştırma ve geliştirme projelerin tek yerde.")
toplam = len(projeler)
aktif = sum(1 for p in projeler if p["durum"] == "araştırılıyor")
dogrulanmamis = sum(1 for p in projeler if not dogrulandi_mi(p["dogrulandi"]))
gelistirmede = sum(1 for p in projeler if p["tip"] in ("geliştirme", "ar-ge"))

c1, c2, c3, c4 = st.columns(4)
c1.metric("Toplam proje", toplam)
c2.metric("Aktif (araştırılıyor)", aktif)
c3.metric("Doğrulanmamış", dogrulanmamis)
c4.metric("Geliştirme / Ar-Ge", gelistirmede)

if not projeler:
    st.info("Henüz proje yok. Soldan 'Yeni proje' ile ilk projeni ekle, "
            "ya da mevcut notlarının başına `durum:` alanı olan bir blok yaz.")
    st.stop()

if aktif == 0:
    st.warning("Şu an aktif araştırma projesi yok. Yeni bir proje oluştur ya da "
               "birinin durumunu `araştırılıyor` yap.")

tum_durumlar = sorted({p["durum"] for p in projeler},
                      key=lambda d: DURUM_SIRASI.index(d) if d in DURUM_SIRASI else 99)
tum_alanlar = sorted({a.strip() for p in projeler for a in p["alan"].split(",")
                      if a.strip() and a.strip() != "-"})
tum_etiketler = sorted({e for p in projeler for e in p["etiketler"]})
tum_tipler = sorted({p["tip"] or "belirtilmemiş" for p in projeler})

with st.expander("Filtreler"):
    f1, f2, f3, f4 = st.columns(4)
    sec_durum = f1.multiselect("Durum", tum_durumlar, default=tum_durumlar)
    sec_alan = f2.multiselect("Alan", tum_alanlar)
    sec_etiket = f3.multiselect("Etiket", tum_etiketler)
    sec_tip = f4.multiselect("Tip", tum_tipler)
    sadece_dogrulanmamis = st.checkbox("Sadece doğrulanmamış olanlar")


def filtreden_gecer(p):
    if p["durum"] not in sec_durum:
        return False
    if sec_alan and not any(a.strip() in sec_alan for a in p["alan"].split(",")):
        return False
    if sec_etiket and not any(e in sec_etiket for e in p["etiketler"]):
        return False
    if sec_tip and (p["tip"] or "belirtilmemiş") not in sec_tip:
        return False
    if sadece_dogrulanmamis and dogrulandi_mi(p["dogrulandi"]):
        return False
    return True


gorunen = sorted((p for p in projeler if filtreden_gecer(p)), key=durum_anahtari)
st.subheader(f"Projeler ({len(gorunen)})")
if not gorunen:
    st.info("Bu filtrelerle eşleşen proje yok.")

kolonlar = st.columns(2)
for i, p in enumerate(gorunen):
    with kolonlar[i % 2]:
        with st.container(border=True):
            konu = p["alan"] if p["alan"] not in ("", "-") else ""
            html_yaz(baslik(p["ad"]) + alt_baslik(" · ".join(x for x in (p["kategori"], konu) if x)))
            html_yaz(satir(durum_cipi(p["durum"]), tip_cipi(p["tip"]), trl_cubugu(p["trl"]),
                           dogrulama_cipi(dogrulandi_mi(p["dogrulandi"]))))
            if dogrulandi_mi(p["dogrulandi"]):
                html_yaz(alt_baslik("Doğrulama: " + p["dogrulandi"].strip()[:110]))
            html_yaz(satir(etiket_cipleri(p["etiketler"])))
            if p["eksikler"]:
                st.caption("Eksik alanlar: " + ", ".join(p["eksikler"]))
            st.button("Projeyi aç", key=f"ac::{p['yol_s']}", on_click=ac, args=(p["yol_s"],))
