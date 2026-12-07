#!/usr/bin/env python3
"""Find street addresses for cards that only have a city-level pin.

  python find_addresses.py

Reads out_private/businesses.json, out/candidates.jsonl and every post in out/messages/*.jsonl.
For each card it collects all posts that share one of its contacts (telegram handle, phone,
instagram, web domain, email) or its exact name, then looks for an address in three places:

  1. Google Maps links in those posts: the redirect is followed and the coordinates read from
     the final URL (source "maps_link").
  2. The card's website: home page plus an obvious contact page; embedded Google Maps
     coordinates or a street address / postal code (source "website").
  3. Street addresses, postal codes, "адреса:/address:/morada:" lines and shopping centres in
     the post text (source "post_text").

Addresses are geocoded with Nominatim (countrycodes=pt, 1 request/second, cache in
out/geocache.json) and accepted only within MAX_KM of the card's city centroid.
Results go to out/found_addresses.json (keyed by the card's first group id, so build_cards.py can
re-apply them after a rebuild) and are written into out_private/businesses.json directly.
Read-only: nothing is sent to Telegram.
"""
from __future__ import annotations

import collections, html as htmlmod, json, math, os, re, subprocess, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
OUT = os.path.join(HERE, "out")
sys.path.insert(0, HERE)
from extract_candidates import extract_contacts, norm_phone  # noqa: E402

MAX_KM = 30
UA = "Mozilla/5.0 (compatible; catalog-address-lookup/0.1)"
NOMINATIM_UA = "ukr-pt-catalog/0.1"

STREET_WORDS = (r"Rua|R\.|Avenida|Av\.|Avda\.?|Praça|Praca|Pç\.|Pc\.|Largo|Lgo\.?|Travessa|Tv\.|Trav\.|Estrada|Estr\.|"
                r"Alameda|Al\.|Calçada|Calcada|Rotunda|Beco|Caminho|Urbanização|Urbanizacao|Urb\.")
STREET_RE = re.compile(
    rf"(?<![\w])(?:{STREET_WORDS})\s*(?:(?:d[aeo]s?|de|e|del)\s+|[A-ZÀ-Ý0-9][\wÀ-ÿ'’.ºª-]*\s*){{1,7}}?"
    rf",?\s*(?:n\.?º|nº|n\.|no\.?|№|numero|número)?\s*\d{{1,4}}(?:\s?[A-Za-z](?![a-z]))?(?:\s*[-/]\s*\d{{1,4}}[A-Za-z]?)?(?![\d])")
POSTAL_RE = re.compile(r"(?<!\d)(\d{4})\s?-\s?(\d{3})(?!\d)(?:\s+([A-ZÀ-Ý][A-Za-zÀ-ÿ\s.]{2,30}?))?(?=[\n,;.)]|\s{2}|$|\s[^A-Za-zÀ-ÿ])")
LABEL_RE = re.compile(r"(?:адрес[аи]?|адресa|address|morada|endereço|endereco|локація|локация|где нас найти|де нас знайти)\s*[:\-–—]\s*([^\n]{6,120})", re.I)
MALLS = ["Centro Comercial Colombo", "Colombo", "Amoreiras", "Centro Vasco da Gama", "CascaiShopping",
         "Cascais Shopping", "NorteShopping", "Norte Shopping", "Oeiras Parque", "Almada Forum", "Fórum Almada",
         "Alegro Alfragide", "Alegro Setúbal", "UBBO", "Dolce Vita Tejo", "Arrábida Shopping", "ArrábidaShopping",
         "Alameda Shop", "Mar Shopping", "MAR Shopping", "Strada Outlet", "Spacio Shopping", "Saldanha Residence",
         "Atrium Saldanha", "El Corte Inglés", "Centro Comercial"]
MALL_RE = re.compile(r"(?<![\w])(" + "|".join(re.escape(m) for m in MALLS) + r")(?![\w])[^\n,;]{0,40}", re.I)
MAPS_RE = re.compile(r"https?://(?:maps\.app\.goo\.gl|goo\.gl/maps|(?:www\.)?google\.[a-z.]{2,6}/maps|maps\.google\.[a-z.]{2,6})[^\s\"'<>)\]]*", re.I)
COORD_PATTERNS = [re.compile(r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)"), re.compile(r"@(-?\d+\.\d+),(-?\d+\.\d+)"),
                  re.compile(r"[?&](?:q|ll|query|center|destination)=(-?\d+\.\d+)(?:,|%2C)\s*(-?\d+\.\d+)", re.I),
                  re.compile(r"!2d(-?\d+\.\d+)!3d(-?\d+\.\d+)")]  # embed iframes: !2d<lng>!3d<lat>
CONTACT_PATHS = ["", "/contact", "/contacts", "/contactos", "/contacto", "/kontakty", "/contact-us", "/contactos/"]
SKIP_WEB = {"concert.com", "buytickets.at", "billetto.pt", "serralves.pt", "worldsmarathons.com", "remax.pt", "cal.com",
            "linktr.ee", "forms.gle", "docs.google.com", "wa.me", "taplink.cc", "taplink.at", "beacons.ai", "fresha.com",
            "booksy.com", "facebook.com", "instagram.com", "youtube.com", "airbnb.com", "booking.com", "uber.com"}
# Checked by hand: the found place is a meeting point, a shop the business only mentions, or a town.
REJECT_NAMES = {"Okno Agency", "Оренда BMW X5", "Wine Escape — жіночі вечори", "Left4Portugal"}
MOBILE_CATS = {"Нерухомість", "Ремонт і будівництво", "Перевезення", "Прибирання"}
BAD_WORDS = re.compile(r"\b(online|онлайн|zoom|доставк|delivery|на дому|выезд|виїзд)\b", re.I)


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lng"], b["lat"], b["lng"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def in_pt(c):
    return c and (36.8 < c["lat"] < 42.2 and -9.6 < c["lng"] < -6.1 or 32.3 < c["lat"] < 33.2 and -17.4 < c["lng"] < -16.2
                  or 36.9 < c["lat"] < 39.8 and -31.4 < c["lng"] < -24.9)


class Geo:
    def __init__(self):
        self.path = os.path.join(OUT, "geocache.json")
        self.cache = json.load(open(self.path)) if os.path.exists(self.path) else {}
        self.last = 0.0

    def get(self, q=None, **structured):
        key = q if q else "struct:" + json.dumps(structured, sort_keys=True, ensure_ascii=False)
        if key in self.cache:
            return self.cache[key]
        wait = 1.1 - (time.time() - self.last)
        if wait > 0:
            time.sleep(wait)
        params = {"format": "json", "limit": 1, "countrycodes": "pt"}
        params.update({"q": q} if q else structured)
        req = urllib.request.Request("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(params),
                                     headers={"User-Agent": NOMINATIM_UA})
        res = None
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = json.load(r)
                res = {"lat": float(data[0]["lat"]), "lng": float(data[0]["lon"])} if data else None
                break
            except Exception:
                time.sleep(3 * (attempt + 1))
        self.last = time.time()
        self.cache[key] = res
        json.dump(self.cache, open(self.path, "w"), ensure_ascii=False, indent=0)
        return res


class JsonCache:
    def __init__(self, name):
        self.path = os.path.join(OUT, name)
        self.data = json.load(open(self.path)) if os.path.exists(self.path) else {}

    def save(self):
        json.dump(self.data, open(self.path, "w"), ensure_ascii=False, indent=0)


def coords_from_url(url):
    u = urllib.parse.unquote(url)
    for i, p in enumerate(COORD_PATTERNS):
        m = p.search(u)
        if m:
            a, b = float(m.group(1)), float(m.group(2))
            c = {"lat": b, "lng": a} if i == 3 else {"lat": a, "lng": b}
            if in_pt(c):
                return c
    return None


def resolve_maps_link(url, cache):
    if url in cache.data:
        return cache.data[url]
    res = {"final": None, "coords": coords_from_url(url), "place": None}
    if not res["coords"]:
        try:
            out = subprocess.run(["curl", "-sIL", "--max-time", "15", "-A", UA, url], capture_output=True, text=True, timeout=25).stdout
            locs = re.findall(r"(?im)^location:\s*(\S+)", out)
            final = locs[-1] if locs else url
            res["final"] = final
            for loc in locs:
                if "/place/" in loc or "!3d" in loc or re.search(r"[?&](q|ll)=-?\d", loc):
                    res["coords"] = res["coords"] or coords_from_url(loc)
            m = re.search(r"/maps/place/([^/@?]+)", urllib.parse.unquote(final))
            if m:
                res["place"] = m.group(1).replace("+", " ")
            if not res["coords"]:
                q = urllib.parse.parse_qs(urllib.parse.urlparse(final).query).get("q")
                if q and not res["place"]:
                    res["place"] = q[0]
        except Exception:
            pass
        time.sleep(0.5)
    cache.data[url] = res
    cache.save()
    return res


def fetch(url, cache):
    if url in cache.data:
        return cache.data[url]
    text = None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pt,en;q=0.8"})
        with urllib.request.urlopen(req, timeout=10) as r:
            if "html" in (r.headers.get("Content-Type") or ""):
                text = r.read(1_500_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
    except Exception:
        text = None
    cache.data[url] = text
    return text


def html_to_text(h):
    h = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h\d|span|td|address)>", "\n", h)
    h = re.sub(r"<[^>]+>", " ", h)
    h = htmlmod.unescape(h)
    return re.sub(r"[ \t\xa0]+", " ", h)


def clean(s):
    return re.sub(r"\s+", " ", s).strip(" ,.;:-–—|")


def address_candidates(text):
    """Return a list of address strings found in free text, most specific first."""
    out = []
    for m in LABEL_RE.finditer(text):
        v = clean(m.group(1))
        if not BAD_WORDS.search(v) and (STREET_RE.search(v) or POSTAL_RE.search(v) or MALL_RE.search(v)):
            out.append(v)
    for m in STREET_RE.finditer(text):
        street = clean(m.group(0))
        if len(street) < 9 or not re.search(r"[A-Za-zÀ-ÿ]{3,}.*\d", street):
            continue
        tail = text[m.end():m.end() + 60]
        pm = POSTAL_RE.search(tail)
        out.append(street + (", " + clean(pm.group(0)) if pm and pm.start() < 25 else ""))
    for m in POSTAL_RE.finditer(text):
        out.append(clean(m.group(0)))
    for m in MALL_RE.finditer(text):
        out.append(clean(m.group(0)))
    seen, res = set(), []
    for a in out:
        k = a.lower()
        if k not in seen:
            seen.add(k)
            res.append(a)
    return res


def geocode_address(addr, city, geo):
    """Try a few query shapes; return (coords, query) or (None, None)."""
    tries = []
    pm = POSTAL_RE.search(addr)
    street = POSTAL_RE.sub("", addr).strip(" ,")
    city_part = city if city and city not in ("Онлайн", "Algarve", "Madeira") else ""
    if street and STREET_RE.search(street):
        tries.append(f"{street}, {pm.group(1)}-{pm.group(2)}, Portugal" if pm else None)
        tries.append(f"{street}, {city_part}, Portugal" if city_part else f"{street}, Portugal")
    elif MALL_RE.search(addr):
        tries.append(f"{addr}, {city_part}, Portugal" if city_part else f"{addr}, Portugal")
    if pm:
        tries.append(("postal", f"{pm.group(1)}-{pm.group(2)}"))
    for t in tries:
        if not t:
            continue
        c = geo.get(postalcode=t[1], country="Portugal") if isinstance(t, tuple) else geo.get(t)
        if c and in_pt(c):
            return c, (t[1] if isinstance(t, tuple) else t)
    return None, None


def main():
    priv_path = os.path.join(APP, "out_private", "businesses.json")
    priv = json.load(open(priv_path, encoding="utf-8"))
    cards = priv["businesses"]
    cands = {}
    for line in open(os.path.join(OUT, "candidates.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        cands[r["group_id"]] = r["keys"]

    geo = Geo()
    targets = [b for b in cards if b.get("city") != "Онлайн" and b.get("coordinates_precision") != "address"
               and b["name"] not in REJECT_NAMES]
    print(f"cards: {len(cards)}; city-level or no pin (not online): {len(targets)}")

    # index: contact key -> card indices
    key_to_cards = collections.defaultdict(set)
    name_to_card = {}
    card_keys = {}
    for i, b in enumerate(targets):
        ks = set()
        for g in b.get("_groups", []):
            ks.update(cands.get(g, []))
        for t, v in b["contacts"].items():
            if t == "website":
                ks.add("domain:" + re.sub(r"^https?://", "", v).split("/")[0].lower().removeprefix("www."))
            elif t == "phone":
                ks.add("phone:" + v.lstrip("+"))
            else:
                ks.add(f"{t}:{v.lower()}")
        for h in b.get("_telegram_all", []):
            ks.add("telegram:" + h.lower())
        card_keys[i] = ks
        for k in ks:
            key_to_cards[k].add(i)
        if len(b["name"]) >= 8:
            name_to_card.setdefault(b["name"].lower(), set()).add(i)
    hub = {k for k, v in key_to_cards.items() if len(v) > 3}

    # collect posts per card
    posts_for = collections.defaultdict(list)
    n_posts = 0
    for fn in sorted(os.listdir(os.path.join(OUT, "messages"))):
        for line in open(os.path.join(OUT, "messages", fn), encoding="utf-8"):
            try:
                p = json.loads(line)
            except json.JSONDecodeError:
                continue
            text = p.get("text") or ""
            if len(text) < 15:
                continue
            n_posts += 1
            c = extract_contacts(text, p.get("sender"))
            keys = {f"{t}:{v}" for t, vs in c.items() for v in vs}
            if p.get("sender"):
                keys.add("telegram:" + p["sender"].lower())
            hits = set()
            for k in keys - hub:
                hits |= key_to_cards.get(k, set())
            low = text.lower()
            for nm, idx in name_to_card.items():
                if nm in low:
                    hits |= idx
            if not hits:
                continue
            for i in hits:
                if len(hits) == 1:
                    snippet = text
                else:  # a list of several businesses: keep only the paragraph around this card's contact
                    spans = []
                    for k in card_keys[i]:
                        v = k.split(":", 1)[1]
                        for m in re.finditer(re.escape(v[-9:] if k.startswith("phone:") else v), low):
                            spans.append(m.start())
                    nm = targets[i]["name"].lower()
                    if nm in low:
                        spans.append(low.index(nm))
                    if not spans:
                        continue
                    paras = [(m.start(), m.end()) for m in re.finditer(r"(?s).+?(?:\n\s*\n|$)", text)]
                    snippet = "\n".join(text[a:b] for a, b in paras if any(a <= s < b for s in spans))
                posts_for[i].append({"text": snippet, "link": p.get("link")})
    print(f"posts scanned: {n_posts}; cards with at least one post: {len(posts_for)}")

    maps_cache = JsonCache("maps_links.json")
    web_cache = JsonCache("web_pages.json")
    found, stats = {}, collections.Counter()
    for i, b in enumerate(targets):
        city = b.get("city")
        centroid = b.get("coordinates") if b.get("coordinates_precision") == "city" else None

        def ok(c):
            return c and in_pt(c) and (centroid is None or km(c, centroid) <= MAX_KM)

        result = None
        posts = [] if b.get("category") in MOBILE_CATS else posts_for.get(i, [])
        # 1. Google Maps links in posts
        for p in posts:
            for url in MAPS_RE.findall(p["text"]):
                r = resolve_maps_link(url.rstrip(".,"), maps_cache)
                c = r["coords"]
                addr = r.get("place")
                if addr and re.fullmatch(r"-?\d+\.\d+,\s*-?\d+\.\d+", addr.strip()):
                    addr = None
                if addr and not re.search(r"\d", addr) and addr.count(",") <= 1 and not c:
                    continue  # just a town or area name
                if not c and addr:
                    c, _ = geocode_address(addr, city, geo) if (STREET_RE.search(addr) or POSTAL_RE.search(addr)) else (None, None)
                if ok(c):
                    result = {"coordinates": c, "address": clean(addr) if addr else None, "source": "maps_link", "evidence": p["link"]}
                    break
            if result:
                break
        # 2. website
        site = b["contacts"].get("website")
        dom = re.sub(r"^https?://", "", site).split("/")[0].lower().removeprefix("www.") if site else None
        if not result and dom and dom not in SKIP_WEB:
            for path in CONTACT_PATHS:
                h = fetch(f"https://{dom}{path}", web_cache)
                if not h:
                    continue
                for url in re.findall(r"https?://[^\s\"'<>]*google\.[a-z.]+/maps[^\s\"'<>]*", htmlmod.unescape(h)):
                    c = coords_from_url(url)
                    if ok(c):
                        result = {"coordinates": c, "address": None, "source": "website", "evidence": f"https://{dom}{path}"}
                        break
                if result:
                    break
                for addr in address_candidates(html_to_text(h))[:8]:
                    c, q = geocode_address(addr, city, geo)
                    if ok(c):
                        result = {"coordinates": c, "address": addr, "source": "website", "evidence": f"https://{dom}{path}"}
                        break
                if result:
                    break
            web_cache.save()
        # 3. addresses in post text
        if not result:
            for p in posts:
                for addr in address_candidates(p["text"])[:6]:
                    c, q = geocode_address(addr, city, geo)
                    if ok(c):
                        result = {"coordinates": c, "address": addr, "source": "post_text", "evidence": p["link"]}
                        break
                if result:
                    break
        if result:
            if result["address"] is None:
                result["address"] = b.get("address")
            found[b["_groups"][0]] = result
            stats[result["source"]] += 1
            b["coordinates"] = result["coordinates"]
            b["coordinates_precision"] = "address"
            if result["address"]:
                b["address"] = result["address"]
        if i % 50 == 0:
            print(f"  {i}/{len(targets)} found so far: {sum(stats.values())}")

    json.dump(found, open(os.path.join(OUT, "found_addresses.json"), "w"), ensure_ascii=False, indent=1)
    json.dump(priv, open(priv_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"moved to address precision: {sum(stats.values())} of {len(targets)}; by source: {dict(stats)}")


if __name__ == "__main__":
    main()
