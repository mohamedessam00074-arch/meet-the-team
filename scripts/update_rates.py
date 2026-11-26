"""Fetch today's Egyptian gold (sagha) prices and bank USD rate, write rates.json.

Runs from GitHub Actions. Standard library only. If anything fails, the old
rates.json is kept untouched and the script exits 0 so the page keeps working.
"""
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone, timedelta

GOLD_URL = "https://www.gold-price-today.com/egypt/"
FX_URL = "https://open.er-api.com/v6/latest/USD"
OUT = "rates.json"
UA = "Mozilla/5.0 (compatible; flousy-rates/1.0; +https://github.com)"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ar,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def num(s):
    return float(s.replace(",", ""))


def page_text(html):
    html = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"<[^>]+>", " ", html).replace("&nbsp;", " ")
    return re.sub(r"\s+", " ", text)


def main():
    text = page_text(get(GOLD_URL))
    gold = {}
    for k in ("24", "21", "18"):
        m = re.search(r"عيار " + k + r" ([\d,\.]+) جنيه ([\d,\.]+) جنيه", text)
        if not m:
            raise ValueError("karat %s not found" % k)
        sell, buy = num(m.group(1)), num(m.group(2))
        if not (1000 < buy <= sell < 100000):
            raise ValueError("karat %s looks wrong: %s / %s" % (k, sell, buy))
        gold["G" + k] = {"sell": sell, "buy": buy}

    m = re.search(r"دولار الصاغة ([\d\.]+) جنيه مقابل ([\d\.]+) جنيه في البنك", text)
    usd_bank = num(m.group(2)) if m else None
    usd_sagha = num(m.group(1)) if m else None

    fx = {}
    try:
        data = json.loads(get(FX_URL))
        if data.get("result") == "success":
            fx = data["rates"]
    except Exception as e:  # FX is optional; gold is the point
        print("fx failed:", e)

    usd = usd_bank or (fx.get("EGP") if fx else None)
    if not usd or not (10 < usd < 500):
        raise ValueError("usd rate missing")
    rates = {"USD": round(usd, 2)}
    for c in ("EUR", "SAR", "AED"):
        if fx.get(c):
            rates[c] = round(usd / fx[c], 2)
    if "SAR" not in rates:
        rates["SAR"] = round(usd / 3.75, 2)
    if "AED" not in rates:
        rates["AED"] = round(usd / 3.6725, 2)

    upd = re.search(r"تم تحديث أسعار الذهب في مصر،?\s*(.{0,40}?(?:صباحًا|مساءً))", text)
    cairo = datetime.now(timezone.utc) + timedelta(hours=2)
    out = {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "date": cairo.strftime("%Y-%m-%d"),
        "gold": gold,
        "rates": rates,
        "usd_sagha": usd_sagha,
        "source_note": upd.group(1).strip() if upd else "",
        "sources": {"gold": GOLD_URL, "fx": "https://www.exchangerate-api.com"},
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("::warning::rates not updated:", e)
        sys.exit(0)
