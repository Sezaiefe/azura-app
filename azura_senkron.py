"""AZURA bulut modu: vault'u özel bir GitHub deposundan çeker, yazmalardan sonra geri iter.
Yerelde (gizli anahtar yoksa) hiçbir şey yapmaz. Token komut satırına gömülmez ve çıktılardan silinir."""
import base64
import hmac
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

_KILIT = threading.Lock()
_DEPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}/[A-Za-z0-9._-]{1,100}$")
VERI_KLASORU = Path(tempfile.gettempdir()) / "azura_vault"


class SenkronHatasi(Exception):
    pass


def ayar(ad, secrets=None):
    """Önce ortam değişkeni, sonra Streamlit secrets. Yoksa ''."""
    d = os.environ.get(ad, "")
    if not d and secrets is not None:
        try:
            d = str(secrets.get(ad, "") or "")
        except Exception:
            d = ""
    return d.strip()


def bulut_modu(secrets=None):
    return bool(ayar("AZURA_VERI_DEPO", secrets) or ayar("AZURA_VERI_URL", secrets))


def sifre_dogru_mu(girilen, beklenen):
    if not beklenen:
        return False
    return hmac.compare_digest(str(girilen).encode("utf-8"), str(beklenen).encode("utf-8"))


def _git(args, token="", cwd=None, zaman=90):
    komut = ["git", "-c", "user.name=AZURA", "-c", "user.email=azura@localhost",
             "-c", "core.quotepath=false"]
    if token:
        b = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        komut += ["-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {b}"]
    komut += args
    try:
        s = subprocess.run(komut, cwd=cwd, capture_output=True, text=True, timeout=zaman,
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except (OSError, subprocess.TimeoutExpired) as e:
        raise SenkronHatasi(f"git çalışmadı: {type(e).__name__}") from None
    cikti = (s.stdout + s.stderr)
    if token:
        cikti = cikti.replace(token, "***")
    if s.returncode != 0:
        raise SenkronHatasi(cikti.strip()[-400:] or "git hatası")
    return cikti


def _url(secrets=None):
    ozel = ayar("AZURA_VERI_URL", secrets)   # test ve özel durumlar için
    if ozel:
        return ozel, ""
    depo = ayar("AZURA_VERI_DEPO", secrets)
    if not _DEPO_RE.match(depo):
        raise SenkronHatasi("AZURA_VERI_DEPO 'kullanici/depo' biçiminde olmalı.")
    token = ayar("AZURA_GITHUB_TOKEN", secrets)
    if not token:
        raise SenkronHatasi("AZURA_GITHUB_TOKEN eksik.")
    return f"https://github.com/{depo}.git", token


def cek(secrets=None, hedef=None):
    """Depoyu indirir ya da günceller. Vault klasörünü döner."""
    hedef = Path(hedef or VERI_KLASORU)
    url, token = _url(secrets)
    with _KILIT:
        if (hedef / ".git").is_dir():
            _git(["pull", "--rebase", "--autostash"], token, cwd=hedef)
        else:
            if hedef.exists() and any(hedef.iterdir()):
                raise SenkronHatasi("Hedef klasör dolu ama bir git deposu değil.")
            hedef.parent.mkdir(parents=True, exist_ok=True)
            _git(["clone", "--depth", "50", url, str(hedef)], token)
    return hedef


def gonder(mesaj, secrets=None, hedef=None):
    """Değişiklikleri commit'leyip iter. Değişiklik yoksa False döner."""
    hedef = Path(hedef or VERI_KLASORU)
    _, token = _url(secrets)
    mesaj = re.sub(r"\s+", " ", str(mesaj))[:120] or "AZURA güncellemesi"
    with _KILIT:
        _git(["add", "-A"], token, cwd=hedef)
        if not _git(["status", "--porcelain"], token, cwd=hedef).strip():
            return False
        _git(["commit", "-m", mesaj], token, cwd=hedef)
        for deneme in range(3):
            try:
                try:
                    _git(["pull", "--rebase", "--autostash", "-X", "theirs"], token, cwd=hedef)
                except SenkronHatasi as e:
                    if "no such ref" not in str(e) and "find remote ref" not in str(e):
                        raise          # uzak depo henüz boşsa çekmeyi atla
                _git(["push", "-u", "origin", "HEAD"], token, cwd=hedef)
                return True
            except SenkronHatasi:
                try:
                    _git(["rebase", "--abort"], token, cwd=hedef)
                except SenkronHatasi:
                    pass
                if deneme == 2:
                    raise
                time.sleep(1.5)
    return True


_BASARISIZ = []   # genel (oturumlar arası) başarısız giriş zamanları


def giris_dene(girilen, beklenen, simdi=None, sinir=8, pencere=600):
    """'ok' | 'yanlis' | 'kilitli'. 10 dakikada 8 başarısız denemeden sonra herkes için kilitlenir."""
    t = time.time() if simdi is None else simdi
    _BASARISIZ[:] = [x for x in _BASARISIZ if t - x < pencere]
    if len(_BASARISIZ) >= sinir:
        return "kilitli"
    if sifre_dogru_mu(girilen, beklenen):
        return "ok"
    _BASARISIZ.append(t)
    return "yanlis"
