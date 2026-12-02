#!/usr/bin/env python3
"""Build LA Fit Studio business cards and flyers.

Outputs:
  pdf/*.pdf          print-ready files with 3 mm bleed (front = page 1, back = page 2)
  preview/index.html the comparison page (published as an artifact)

Run: python3 build.py   (needs segno + playwright with Chromium; fonts load from Google Fonts)
"""
import pathlib, shutil, html
import segno
from PIL import Image

ROOT = pathlib.Path(__file__).parent
IMG = ROOT / "img"
PDF = ROOT / "pdf"
PREV = ROOT / "preview"

# ── Verified contact data (lafit.studio, checked 2026-12-02) ─────────────
PHONE = "+351 964 193 789"
EMAIL = "support@lafit.studio"
IG = "@la_fit_studio"
WEB = "lafit.studio"
ADDR1 = "Praça João Martinho de Freitas 292b"
ADDR2 = "2750-388 Cascais, Portugal"
URL_SITE = "https://lafit.studio"
URL_BOOK = "https://gymcatch.com/app/provider/10473"
URL_WA = "https://wa.me/351964193789"
URL_WA_KIDS = "https://wa.me/351964193789?text=Kids%20cheer%20trial"

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,300;0,400;0,500;1,300;1,400'
         '&family=Inter:wght@300;400;500&family=Jost:wght@500;600&display=swap">')


def qr(url, dark="#1a0d2e"):
    q = segno.make(url, error="m")
    return q.svg_inline(dark=dark, light=None, border=0, omitsize=True)


def geo(extra=""):
    return f'<span class="geo {extra}"><span class="la">LA</span><span class="dot"></span><span>FIT</span></span>'


def ph(text):
    return f'<span class="ph">{html.escape(text)}</span>'


# ── Timetable (lafit.studio class pages, Nov 2026) ───────────────────────
TT = [
    ("Mon", [("09:30", "Body Sculpt"), ("10:30", "Stretching"), ("17:00", "Kids Junior 5–6", 1), ("18:00", "Kids Senior 7–13", 1), ("19:15", "Body Sculpt")]),
    ("Tue", [("17:00", "Kids Tiny 3–4", 1)]),
    ("Wed", [("10:00", "Aerial Yoga"), ("11:15", "Vinyasa Yoga"), ("18:00", "Kids Senior 7–13", 1), ("19:15", "Body Sculpt")]),
    ("Thu", [("17:00", "Kids Tiny 3–4", 1)]),
    ("Fri", [("09:30", "Body Sculpt"), ("10:30", "Stretching"), ("17:00", "Kids Junior 5–6", 1), ("18:00", "Kids Senior 7–13", 1), ("19:15", "Body Sculpt")]),
    ("Sat", [("08:00", "Cliffside Sculpt · outdoors"), ("10:00", "Vinyasa Yoga"), ("11:30", "Aerial Yoga")]),
]


def timetable():
    rows = []
    for d, slots in TT:
        s = "".join(
            f'<span class="{"kid" if len(x) > 2 else ""}"><em>{x[0]}</em>{x[1]}</span>' for x in slots)
        rows.append(f'<div class="day"><div class="d">{d}</div><div class="slots">{s}</div></div>')
    return "".join(rows)


FACES = {}

# ── Card A · Night ───────────────────────────────────────────────────────
FACES["card-a-front"] = ("card", f'''
<div class="face card ca-f"><div class="safe">
  <div class="logo"><span class="m">LA Fit Studio</span><span class="s">Cascais · Portugal</span></div>
</div></div>''')
FACES["card-a-back"] = ("card", f'''
<div class="face card ca-b"><div class="safe">
  <div class="kind">Yoga · Aerial yoga · Body sculpt · Stretching · Kids</div>
  <div class="lines">
    <div><b>WhatsApp</b>{PHONE}</div>
    <div><b>Email · Instagram</b>{EMAIL} · {IG}</div>
    <div><b>Studio</b>{ADDR1}<br>{ADDR2}</div>
  </div>
  <div class="qrcol"><div class="qr">{qr(URL_SITE)}</div><span>{WEB}</span></div>
</div></div>''')

# ── Card B · Light ────────────────────────────────────────────────────
FACES["card-b-front"] = ("card", '''
<div class="face card cb-f"><div class="safe">
  <div class="logo"><span class="m">LA Fit Studio</span><span class="s">Cascais · Portugal</span></div>
</div></div>''')
FACES["card-b-back"] = ("card", f'''
<div class="face card cb-b"><div class="safe">
  <div class="who"><span class="n ph">[Имя тренера]</span><br><span class="r ph">[Aerial yoga · Body sculpt]</span></div>
  <div class="lines">
    <div><span class="k">WA</span>{PHONE}</div>
    <div><span class="k">Mail</span>{EMAIL}</div>
    <div><span class="k">IG</span>{IG}</div>
    <div><span class="k">Addr</span>{ADDR1}, Cascais</div>
  </div>
  <div class="qr">{qr(URL_BOOK)}</div>
</div></div>''')

# ── Card C · Silk ────────────────────────────────────────────────────────
FACES["card-c-front"] = ("card", f'''
<div class="face card cc-f"><img class="bg" src="img/hero-bg.jpg" alt=""><div class="shade"></div><div class="safe">
  {geo()}<div class="wm-sub">Studio · Cascais</div>
</div></div>''')
FACES["card-c-back"] = ("card", f'''
<div class="face card cc-b"><div class="bar"></div><div class="safe">
  <div class="head">{geo()}<span class="t">Yoga · Aerial · Sculpt · Kids</span></div>
  <div class="col"><div><b>WhatsApp</b>{PHONE}</div><div><b>Email</b>{EMAIL}</div></div>
  <div class="col"><div><b>Instagram</b>{IG}</div><div><b>Studio</b>{ADDR1}, Cascais</div></div>
  <div class="qr">{qr(URL_SITE)}</div>
</div></div>''')

# ── Flyer 1 · A5 timetable (EN) ──────────────────────────────────────────
FACES["flyer-1-front"] = ("a5", f'''
<div class="face a5 f1-f"><div class="photo"><img class="bg" src="img/hero-bg.jpg" alt=""></div><div class="safe">
  <div class="top"><div class="logo"><span class="m">LA Fit Studio</span><span class="s">Cascais · Portugal</span></div></div>
  <div class="body">
    <h1>Yoga, aerial yoga<br><i>&amp; fitness</i> in Cascais</h1>
    <p class="lead">Small groups for every level. Classes in English, Russian and Ukrainian. Aerial yoga, vinyasa, body sculpt, stretching and kids cheerleading.</p>
    <div class="prices"><span>Single class <b>€20</b></span><span>Multipass <b>from €15</b></span><span>Online 1:1 <b>€45</b></span></div>
    <div class="cta"><div class="qr">{qr(URL_SITE)}</div>
      <div><div class="k">Live timetable &amp; booking</div><div class="v">{WEB}</div><div class="s">{ADDR1}, Cascais</div></div></div>
  </div>
</div></div>''')
FACES["flyer-1-back"] = ("a5", f'''
<div class="face a5 f1-b"><div class="safe">
  <div class="hd"><h2>Weekly timetable</h2><span class="valid ph">[valid from DD.MM.2026]</span></div>
  <div class="tt">{timetable()}</div>
  <div class="legend"><span class="kid">Purple</span> = kids cheerleading, taught in Russian and Ukrainian. Adult classes in EN · RU · UA.</div>
  <div class="grid2">
    <div><h3>Prices</h3><div class="pr">
      <div><span>Single class</span><b>€20</b></div>
      <div><span>Multipass, per class</span><b>from €15</b></div>
      <div><span>Kids, monthly pass</span><b>from €12.50</b></div>
      <div><span>Kids trial class</span><b>€15</b></div>
      <div><span>Online 1:1 session</span><b>€45</b></div>
    </div></div>
    <div><h3>How to book</h3><div class="book">
      <div class="q"><div class="qr">{qr(URL_BOOK)}</div><b>Studio classes</b>Book &amp; pay online</div>
      <div class="q"><div class="qr">{qr(URL_WA)}</div><b>Kids &amp; Cliffside</b>via WhatsApp</div>
    </div></div>
  </div>
  <div class="foot"><div class="logo foot"><span class="m">LA Fit Studio</span></div>
    <div class="c">{ADDR1}, {ADDR2}<br>WhatsApp {PHONE} · {IG} · {WEB}</div></div>
</div></div>''')

# ── Flyer 2 · A5 kids cheerleading (RU) ──────────────────────────────────
FACES["flyer-2-front"] = ("a5", f'''
<div class="face a5 f2-f"><div class="photo"><img class="bg" src="img/kids-cheer-hero.jpg" alt=""></div>
<div class="badge"><div>Пробное<b>€15</b>занятие</div></div>
<div class="safe">
  <div class="top"><div class="logo"><span class="m">LA Fit Studio</span><span class="s">Cascais · Portugal</span></div></div>
  <div class="body">
    <div class="eyebrow">Кашкайш · 3–13 лет</div>
    <h1>Детский черлидинг</h1>
    <p class="lead">Акробатика, прыжки, командный дух и радость. Спорт, который дарит уверенность. Занятия на русском и украинском.</p>
    <div class="tags"><span>Малыши 3–4</span><span>Младшие 5–6</span><span>Старшие 7–13</span></div>
  </div>
</div></div>''')
FACES["flyer-2-back"] = ("a5", f'''
<div class="face a5 f2-b"><div class="safe">
  <h2>Расписание групп</h2>
  <div class="sub">Тренер Лариса · студия LA Fit, {ADDR1}</div>
  <div class="groups">
    <div class="g"><div><div class="n">Малыши</div><div class="a">3–4 года</div></div><div class="s"><b>Вт и Чт</b> · 17:00</div></div>
    <div class="g"><div><div class="n">Младшие</div><div class="a">5–6 лет</div></div><div class="s"><b>Пн и Пт</b> · 17:00</div></div>
    <div class="g"><div><div class="n">Старшие</div><div class="a">7–13 лет</div></div><div class="s"><b>Пн, Ср и Пт</b> · 18:00</div></div>
  </div>
  <div class="meta">
    <div><h3>Стоимость</h3>Пробное занятие <b>€15</b><br>Абонемент на месяц <b>от €12,50</b> за занятие</div>
    <div><h3>Адрес</h3>{ADDR1}<br>{ADDR2}</div>
  </div>
  <div class="wa"><div class="qr">{qr(URL_WA_KIDS)}</div>
    <div><div class="k">Запись в WhatsApp</div><div class="v">{PHONE}</div>
    <div class="s">Наведите камеру на код, откроется чат для записи на пробное. Instagram {IG}</div></div></div>
</div></div>''')

# ── Flyer 3 · DL rack card (EN) ──────────────────────────────────────────
FACES["flyer-3-front"] = ("dl", f'''
<div class="face dl f3-f"><img class="bg" src="img/aerial-yoga-hero.jpg" alt=""><div class="shade"></div><div class="safe">
  {geo()}
  <div class="body">
    <h1>Aerial yoga<br><i>in Cascais</i></h1>
    <p class="lead">Silk hammocks take your weight from the first class. All levels, age 12+, small groups.</p>
    <div class="ft"><span>Studio classes</span><span>{WEB}</span></div>
  </div>
</div></div>''')
FACES["flyer-3-back"] = ("dl", f'''
<div class="face dl f3-b"><div class="safe">
  {geo()}
  <h2>Classes</h2>
  <div class="cls">
    <div class="c"><div class="n">Aerial Yoga<span>Wed 10:00 · Sat 11:30</span></div><div class="t">Float · Flex · Fly</div></div>
    <div class="c"><div class="n">Vinyasa Yoga<span>Wed 11:15 · Sat 10:00</span></div><div class="t">Breath · Balance · Flow</div></div>
    <div class="c"><div class="n">Body Sculpt<span>Mon · Wed · Fri</span></div><div class="t">Shape · Strengthen · Endure</div></div>
    <div class="c"><div class="n">Cliffside Sculpt<span>Sat 08:00</span></div><div class="t">Outdoors, Atlantic views</div></div>
    <div class="c"><div class="n">Stretching<span>Mon · Fri 10:30</span></div><div class="t">Flexibility · Mobility</div></div>
    <div class="c"><div class="n">Kids Cheerleading<span>Ages 3–13</span></div><div class="t">Energy · Confidence</div></div>
  </div>
  <div class="pr">Single class <b>€20</b> · Multipass <b>from €15</b><br>Online 1:1 training <b>€45</b></div>
  <div class="bot"><div class="qr">{qr(URL_BOOK)}</div>
    <div class="c2"><b>Scan to book a class</b>{ADDR1}<br>2750-388 Cascais<br>WhatsApp {PHONE}<br>{IG}</div></div>
</div></div>''')

PRODUCTS = [
    ("lafit-card-A-night", "card-a", "91mm 61mm"),
    ("lafit-card-B-light", "card-b", "91mm 61mm"),
    ("lafit-card-C-silk", "card-c", "91mm 61mm"),
    ("lafit-flyer-1-A5-timetable-EN", "flyer-1", "154mm 216mm"),
    ("lafit-flyer-2-A5-kids-RU", "flyer-2", "154mm 216mm"),
    ("lafit-flyer-3-DL-aerial-EN", "flyer-3", "105mm 216mm"),
]


def build_pdfs():
    import subprocess
    PDF.mkdir(exist_ok=True)
    css = (ROOT / "faces.css").read_text()
    srcs = []
    for name, key, size in PRODUCTS:
        body = FACES[key + "-front"][1] + '<div style="break-after:page"></div>' + FACES[key + "-back"][1]
        doc = (f'<!doctype html><html><head><meta charset="utf-8">{FONTS}<style>{css}'
               f'@page{{size:{size};margin:0}}html,body{{margin:0;padding:0}}'
               f'.ph{{outline:none}}</style></head><body>{body}</body></html>')
        src = ROOT / f"_{name}.html"
        src.write_text(doc)
        srcs.append(str(src))
    subprocess.run(["node", str(ROOT / "render.cjs"), str(PDF), *srcs], check=True)
    for s in srcs:
        pathlib.Path(s).unlink()


def preview_images():
    out = PREV / "img"
    out.mkdir(parents=True, exist_ok=True)
    for f in ["hero-bg.jpg", "kids-cheer-hero.jpg", "aerial-yoga-hero.jpg"]:
        im = Image.open(IMG / f)
        im.thumbnail((1100, 1100))
        im.save(out / f, quality=78, optimize=True)


if __name__ == "__main__":
    build_pdfs()
    preview_images()
    import json
    (PREV / "faces.json").write_text(json.dumps({k: v[1] for k, v in FACES.items()}, ensure_ascii=False))
    print("ok")
