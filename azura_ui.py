#!/usr/bin/env python3
"""
azura_ui.py  (AZURA v0.8 - görünüm katmanı)

Marka renkleri, çipler (durum / tip / doğrulama / etiket), TRL çubuğu ve genel stil.
Yalnızca görünümle ilgilenir; veriye dokunmaz.

GÜVENLİK: Buradaki her işlev kullanıcı metnini html.escape ile kaçırır. Bir proje adında ya da
etiketinde `<script>` gibi bir şey olsa bile sayfaya HTML olarak girmez.

Renk paleti, Netlify'daki ilk AZURA simgesinden alındı: lacivert #0e1726, açık mavi #7fb3d5, krem #e9e2d0.
Koyu ve açık temada okunabilsin diye orta tonlar seçildi; en iyi görünüm için yanındaki
`.streamlit/config.toml` (koyu tema) kullanılır.
"""

import html

import streamlit as st

# (yazı, yarı saydam arka plan, kenarlık) - orta tonlar: koyu ve açık zeminde okunur
TONLAR = {
    "mavi":     ("#6aa9dd", "rgba(106,169,221,0.15)", "rgba(106,169,221,0.40)"),
    "yesil":    ("#4fb883", "rgba(79,184,131,0.15)",  "rgba(79,184,131,0.40)"),
    "kehribar": ("#d9a441", "rgba(217,164,65,0.15)",  "rgba(217,164,65,0.40)"),
    "kirmizi":  ("#e06666", "rgba(224,102,102,0.15)", "rgba(224,102,102,0.40)"),
    "mor":      ("#a78bda", "rgba(167,139,218,0.15)", "rgba(167,139,218,0.40)"),
    "krem":     ("#cdbf9b", "rgba(205,191,155,0.14)", "rgba(205,191,155,0.38)"),
    "gri":      ("#8a94a6", "rgba(138,148,166,0.14)", "rgba(138,148,166,0.35)"),
}
DURUM_TON = {"fikir": "kehribar", "araştırılıyor": "mavi", "bitti": "yesil"}
TIP_TON = {"araştırma": "mor", "geliştirme": "krem", "ar-ge": "mavi"}

_CSS = """
<style>
.block-container { padding-top: 2.2rem; max-width: 1180px; }
h1 { letter-spacing: -0.015em; font-weight: 700; }
h2, h3 { letter-spacing: -0.01em; }

/* ---- çipler ---- */
.az-chip { display:inline-block; padding:0.12rem 0.6rem; border-radius:999px; font-size:0.74rem;
           font-weight:600; border:1px solid; margin:0 0.35rem 0.35rem 0; white-space:nowrap; line-height:1.5; }
.az-tag  { display:inline-block; padding:0.08rem 0.5rem; border-radius:6px; font-size:0.74rem;
           margin:0 0.3rem 0.3rem 0; color:#8a9ab3; background:rgba(127,179,213,0.08); }
.az-sub  { font-size:0.82rem; opacity:0.68; margin:0.1rem 0 0.55rem 0; }
.az-title { font-size:1.12rem; font-weight:650; letter-spacing:-0.01em; margin:0.1rem 0 0.15rem 0; }
.az-row  { margin: 0.25rem 0 0.2rem 0; }

/* ---- TRL çubuğu ---- */
.az-trl { display:inline-flex; align-items:center; gap:0.5rem; margin:0 0.5rem 0.35rem 0; }
.az-trl-seg { display:inline-flex; gap:2px; }
.az-trl-seg i { display:inline-block; width:7px; height:12px; border-radius:2px; background:rgba(138,148,166,0.28); }
.az-trl-seg i.on { background:#7fb3d5; }
.az-trl-label { font-size:0.74rem; font-weight:600; opacity:0.85; }

/* ---- marka bloğu (kenar çubuğu) ---- */
.az-brand { display:flex; align-items:center; gap:0.65rem; padding:0.2rem 0 0.6rem 0; }
.az-brand-name { font-weight:700; letter-spacing:0.01em; line-height:1.15; }
.az-brand-sub  { font-size:0.72rem; opacity:0.6; letter-spacing:0.08em; text-transform:uppercase; }

/* ---- metrik kartları ---- */
[data-testid="stMetric"] { background: rgba(127,179,213,0.07); border:1px solid rgba(127,179,213,0.20);
                           border-radius:14px; padding:0.85rem 1rem; }
[data-testid="stMetricLabel"] p { font-size:0.8rem; opacity:0.75; }
[data-testid="stMetricValue"] { font-weight:700; }

/* ---- kartlar (kenarlıklı kapsayıcılar) ---- */
[data-testid="stVerticalBlockBorderWrapper"] { border-radius:14px; }
[data-testid="stVerticalBlockBorderWrapper"]:has(.az-title) { border-color: rgba(127,179,213,0.22);
                           background: rgba(127,179,213,0.035); transition: border-color .15s, background .15s; }
[data-testid="stVerticalBlockBorderWrapper"]:has(.az-title):hover { border-color: rgba(127,179,213,0.5);
                           background: rgba(127,179,213,0.07); }

/* ---- düğmeler, girişler ---- */
.stButton > button, .stFormSubmitButton > button, .stDownloadButton > button { border-radius: 10px; }
[data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea { border-radius: 10px; }
[data-testid="stTabs"] button[role="tab"] { font-weight: 600; }

/* ---- kenar çubuğu ---- */
[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] { gap: 0.3rem; }
[data-testid="stAppDeployButton"], .stAppDeployButton { display: none !important; }
[data-testid="stSidebar"] .stButton, [data-testid="stSidebar"] .stButton > button { width: 100%; }
[data-testid="stSidebar"] .stButton > button { justify-content:flex-start; border:none; box-shadow:none;
                           background:transparent; padding:0.35rem 0.6rem; }
[data-testid="stSidebar"] .stButton > button p { text-align:left; width:100%; }
[data-testid="stSidebar"] .stButton > button:hover { background: rgba(127,179,213,0.14); }
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"],
[data-testid="stSidebar"] .stButton > button[kind="primary"] { background: rgba(127,179,213,0.22); color: inherit; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { letter-spacing:0.12em; font-weight:600; }
@media (max-width: 640px) {
  .block-container { padding: 1.2rem 0.9rem 3rem; }
  h1 { font-size: 1.7rem !important; }
  /* sayaçlar 2x2 */
  [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) { flex-wrap: wrap; gap: 0.5rem; }
  [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) > [data-testid="stColumn"] {
    flex: 1 1 calc(50% - 0.5rem) !important; min-width: calc(50% - 0.5rem) !important; }
  [data-testid="stMetric"] { padding: 0.5rem 0.7rem; }
  [data-testid="stMetricValue"] { font-size: 1.5rem; }
}
</style>
"""


def stil():
    """Genel stili sayfaya bir kez ekler."""
    st.markdown(_CSS, unsafe_allow_html=True)


def _e(metin):
    return html.escape(str(metin), quote=True)


def cip(metin, ton="gri"):
    yazi, arka, kenar = TONLAR.get(ton, TONLAR["gri"])
    return (f'<span class="az-chip" style="color:{yazi};background:{arka};border-color:{kenar}">'
            f'{_e(metin)}</span>')


def durum_cipi(durum):
    return cip(durum or "durum yok", DURUM_TON.get(str(durum).lower(), "gri"))


def tip_cipi(tip):
    return cip(tip, TIP_TON.get(tip, "gri")) if tip else ""


def dogrulama_cipi(dogrulandi):
    return cip("doğrulandı", "yesil") if dogrulandi else cip("doğrulanmadı", "kirmizi")


def etiket_cipleri(etiketler):
    return "".join(f'<span class="az-tag">#{_e(e)}</span>' for e in etiketler)


def trl_cubugu(trl):
    """9 parçalı küçük çubuk + 'TRL n/9'. trl yoksa boş metin."""
    if not trl:
        return ""
    n = max(1, min(9, int(trl)))
    parcalar = "".join(f'<i class="{"on" if i < n else ""}"></i>' for i in range(9))
    return (f'<span class="az-trl" title="Teknoloji Hazırlık Seviyesi"><span class="az-trl-seg">{parcalar}</span>'
            f'<span class="az-trl-label">TRL {n}/9</span></span>')


def logo_svg(boyut=34):
    """Gezegen/yörünge simgesi (Netlify sitesindeki ilk AZURA simgesinin aynısı)."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{boyut}" height="{boyut}" viewBox="0 0 32 32">'
            '<rect width="32" height="32" rx="7" fill="#0e1726"/>'
            '<circle cx="16" cy="16" r="8.5" fill="none" stroke="#7fb3d5" stroke-width="2"/>'
            '<ellipse cx="16" cy="16" rx="13" ry="4.2" fill="none" stroke="#e9e2d0" stroke-width="1.4" '
            'transform="rotate(-24 16 16)"/><circle cx="16" cy="16" r="2.6" fill="#7fb3d5"/></svg>')


def marka_blogu():
    return (f'<div class="az-brand">{logo_svg(36)}<div><div class="az-brand-name">AZURA</div>'
            '<div class="az-brand-sub">Ar-Ge Laboratuvarı</div></div></div>')


def satir(*parcalar):
    """Çip/etiket HTML parçalarını tek satırda birleştirir (boş olanları atar)."""
    govde = "".join(p for p in parcalar if p)
    return f'<div class="az-row">{govde}</div>' if govde else ""


def baslik(metin):
    return f'<div class="az-title">{_e(metin)}</div>'


def alt_baslik(metin):
    return f'<div class="az-sub">{_e(metin)}</div>'


def html_yaz(parca):
    if parca:
        st.markdown(parca, unsafe_allow_html=True)
