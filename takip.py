import json
import os
import re
import sys

import requests
from curl_cffi import requests as tarayici
from bs4 import BeautifulSoup

# Takip edilecek sayfalar. Yeni sayfa eklemek icin listeye bir satir daha ekle.
SAYFALAR = [
    "https://www.teknosa.com/preo-gaming-urunleri-bc-119005",
]

DOSYA = "fiyatlar.json"
TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9",
}

FIYAT = r"(\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?)\s*TL"
URUN_ID = re.compile(r"-p-(\d+)")


def telegram(mesaj):
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={
            "chat_id": CHAT_ID,
            "text": mesaj[:4000],
            "disable_web_page_preview": "true",
        },
        timeout=30,
    )
    r.raise_for_status()


def sayiya(s):
    # "1.299,99" -> 1299.99
    return float(s.replace(".", "").replace(",", "."))


def tl(x):
    s = f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s.replace(",00", "") + " TL"


def fiyat_bul(metin):
    # Taksit yazilarini at: "ayda 68,02 TL", "Pesin fiyatina 2 x 999,50 TL"
    metin = re.sub(r"(?:ayda|2\s*x)\s*" + FIYAT, " ", metin)
    fiyatlar = [sayiya(m) for m in re.findall(FIYAT, metin)]
    return min(fiyatlar) if fiyatlar else None


def urunleri_oku(html):
    soup = BeautifulSoup(html, "html.parser")
    bulunan = {}
    for a in soup.find_all("a", href=URUN_ID):
        pid = URUN_ID.search(a["href"]).group(1)
        if pid in bulunan:
            continue
        # Sadece bu urunu iceren en genis kutuyu bul
        kutu = a
        for ata in a.parents:
            idler = {
                URUN_ID.search(x["href"]).group(1)
                for x in ata.find_all("a", href=URUN_ID)
            }
            if len(idler) > 1:
                break
            kutu = ata
        ad = ""
        for x in kutu.find_all("a", href=URUN_ID):
            ad = (x.get("title") or x.get_text(strip=True) or "").strip()
            if ad:
                break
        fiyat = fiyat_bul(kutu.get_text(" "))
        if not ad or fiyat is None:
            continue
        link = a["href"]
        if link.startswith("/"):
            link = "https://www.teknosa.com" + link
        bulunan[pid] = {"ad": ad, "fiyat": fiyat, "link": link}
    return bulunan


def main():
    eski = {}
    if os.path.exists(DOSYA):
        with open(DOSYA, encoding="utf-8") as f:
            eski = json.load(f)

    yeni = {}
    for url in SAYFALAR:
        r = tarayici.get(url, impersonate="chrome", headers={"Accept-Language": "tr-TR,tr;q=0.9"}, timeout=30)
        print(url, "->", r.status_code)
        r.raise_for_status()
        yeni.update(urunleri_oku(r.text))

    print(f"{len(yeni)} urun bulundu")
    if not yeni:
        print("Hic urun okunamadi, sayfa yapisi degismis olabilir.")
        sys.exit(1)

    if not eski:
        satirlar = [f"{u['ad']}: {tl(u['fiyat'])}" for u in yeni.values()]
        telegram(
            f"Kurulum tamam, {len(yeni)} urun takipte:\n\n" + "\n".join(satirlar)
        )
    else:
        for pid, u in yeni.items():
            e = eski.get(pid)
            if e and u["fiyat"] < e["fiyat"]:
                yuzde = round((1 - u["fiyat"] / e["fiyat"]) * 100)
                telegram(
                    f"Fiyat dustu! (%{yuzde})\n{u['ad']}\n"
                    f"{tl(e['fiyat'])} -> {tl(u['fiyat'])}\n{u['link']}"
                )

    eski.update(yeni)
    with open(DOSYA, "w", encoding="utf-8") as f:
        json.dump(eski, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
