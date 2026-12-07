"""Build business cards from hand-extracted card lines.

Input:  scraper/out/candidates.jsonl and scraper/out/cards/*.txt
        (each line: gid|name|catcode|city|contacts|tags|description|address;
         contacts "*" = every contact key of the group, else tg:x,ig:x,ph:x,web:x,email:x)
Output: out_private/businesses.json, out_private/stats.txt
Geocoding: Nominatim, 1 request/second, cache in scraper/out/geocache.json.
"""
import collections, datetime, glob, json, os, re, time, unicodedata, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
OUT = os.path.join(HERE, "out")
PRIV = os.path.join(APP, "out_private")

CATS = {"K": "Краса", "J": "Їжа", "R": "Ремонт і будівництво", "A": "Авто", "P": "Перевезення",
        "N": "Нерухомість", "B": "Бухгалтерія та документи", "Y": "Юристи", "M": "Медицина",
        "O": "Освіта", "D": "Діти", "I": "IT і дизайн", "F": "Фото і відео", "C": "Прибирання",
        "T": "Тварини", "E": "Події", "X": "Інше"}
PREFIX = {"tg": "telegram", "ig": "instagram", "ph": "phone", "web": "domain", "email": "email"}
# Groups describing the same business that share no contact key.
MANUAL_MERGES = [("8835ec20fc", "5902d4ffed"), ("5c5a54bcf1", "c2562c1b06"), ("557099179b", "e1b81fa9de"),
                 ("c13f9ffcee", "f03037b0ce"),
                 ("5f651f412b", "0671d283af"), ("e914d2f5fa", "ad9b5c7016"), ("8aaddb2449", "0104111682")]


def load_candidates():
    rows = {}
    for line in open(os.path.join(OUT, "candidates.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        rows[r["group_id"]] = r
    return rows


def parse_cards(cands):
    cards, unknown = [], []
    for path in sorted(glob.glob(os.path.join(OUT, "cards", "c*.txt")), key=lambda p: int(re.sub(r"\D", "", os.path.basename(p)))):
        for line in open(path, encoding="utf-8"):
            line = line.rstrip("\n")
            if not line.strip() or "|" not in line:
                continue
            parts = line.split("|")
            parts += [""] * (8 - len(parts))
            gid, name, cat, city, contacts, tags, desc, addr = [p.strip() for p in parts[:8]]
            if gid not in cands:
                unknown.append(gid)
                continue
            if contacts == "*":
                keys = list(cands[gid]["keys"])
            else:
                keys = []
                for c in contacts.split(","):
                    c = c.strip()
                    if ":" in c:
                        p, v = c.split(":", 1)
                        keys.append(f"{PREFIX.get(p, p)}:{v.strip().lower() if p != 'ph' else v.strip()}")
            cards.append({"gids": [gid], "name": name, "cat": CATS[cat], "city": city or None,
                          "keys": keys, "tags": [t.strip() for t in tags.split(",") if t.strip()],
                          "desc": desc or None, "addr": addr or None})
    return cards, unknown


def merge(cards):
    parent = list(range(len(cards)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    def union(a, b):
        a, b = find(a), find(b)
        if a != b:
            parent[max(a, b)] = min(a, b)
    by_key, by_gid = {}, {}
    for i, c in enumerate(cards):
        by_gid.setdefault(c["gids"][0], i)
        for k in c["keys"]:
            if k in by_key:
                union(i, by_key[k])
            else:
                by_key[k] = i
        n = norm(c["name"])
        if n in by_key:
            union(i, by_key[n])
        else:
            by_key[n] = i
    for a, b in MANUAL_MERGES:
        if a in by_gid and b in by_gid:
            union(by_gid[a], by_gid[b])
    groups = collections.OrderedDict()
    for i in range(len(cards)):
        groups.setdefault(find(i), []).append(cards[i])
    out = []
    for members in groups.values():
        base = dict(members[0])
        for m in members[1:]:
            base["gids"] = base["gids"] + m["gids"]
            base["keys"] = base["keys"] + [k for k in m["keys"] if k not in base["keys"]]
            base["tags"] = base["tags"] + [t for t in m["tags"] if t not in base["tags"]]
            for f in ("city", "desc", "addr"):
                base[f] = base[f] or m[f]
        out.append(base)
    return out


def norm(s):
    s = unicodedata.normalize("NFKD", s.lower())
    return "name:" + re.sub(r"[^\w]+", " ", s).strip()


TRANSLIT = dict(zip("абвгґдеєжзиіїйклмнопрстуфхцчшщьюяыэёъ",
                    ["a","b","v","h","g","d","e","ie","zh","z","y","i","i","i","k","l","m","n","o","p","r","s","t","u","f","kh","ts","ch","sh","shch","","iu","ia","y","e","e",""]))


def slug(s):
    s = "".join(TRANSLIT.get(ch, ch) for ch in s.lower())
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60] or "biz"


def contacts_of(keys):
    out = {}
    for k in keys:
        t, v = k.split(":", 1)
        if t == "phone" and "phone" not in out:
            out["phone"] = "+" + v
        elif t == "telegram" and "telegram" not in out:
            out["telegram"] = v
        elif t == "instagram" and "instagram" not in out:
            out["instagram"] = v
        elif t == "domain" and "website" not in out:
            out["website"] = "https://" + v
        elif t == "email" and "email" not in out:
            out["email"] = v
    return out


class Geocoder:
    def __init__(self):
        self.path = os.path.join(OUT, "geocache.json")
        self.cache = json.load(open(self.path)) if os.path.exists(self.path) else {}
        self.last = 0.0

    def get(self, q):
        if q in self.cache:
            return self.cache[q]
        wait = 1.05 - (time.time() - self.last)
        if wait > 0:
            time.sleep(wait)
        url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
            {"q": q, "format": "json", "limit": 1, "countrycodes": "pt"})
        req = urllib.request.Request(url, headers={"User-Agent": "ukr-pt-catalog/0.1"})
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
        self.cache[q] = res
        json.dump(self.cache, open(self.path, "w"), ensure_ascii=False, indent=0)
        return res


def main():
    cands = load_candidates()
    cards, unknown = parse_cards(cands)
    merged = merge(cards)
    geo = Geocoder()
    used, result = set(), []
    fpath = os.path.join(OUT, "found_addresses.json")  # written by find_addresses.py
    found = json.load(open(fpath, encoding="utf-8")) if os.path.exists(fpath) else {}
    for c in merged:
        srcs, seen = [], set()
        for g in c["gids"]:
            for s in cands[g]["sources"]:
                if s["link"] not in seen:
                    seen.add(s["link"]); srcs.append(s)
        srcs.sort(key=lambda s: s.get("date") or "", reverse=True)
        city = c["city"]
        coords, precision = None, None
        if city and city != "Онлайн":
            if c["addr"]:
                coords = geo.get(f"{c['addr']}, {city}, Portugal"); precision = "address"
            if not coords:
                coords = geo.get(f"{city}, Portugal"); precision = "city" if coords else None
        hit = found.get(c["gids"][0])
        if hit and precision != "address":
            coords, precision = hit["coordinates"], "address"
            c["addr"] = hit.get("address") or c["addr"]
        base = slug(c["name"] + ("-" + city if city else ""))
        sid, n = base, 2
        while sid in used:
            sid = f"{base}-{n}"; n += 1
        used.add(sid)
        result.append({"id": sid, "name": c["name"], "category": c["cat"], "tags": c["tags"],
                       "city": city, "address": c["addr"], "coordinates": coords,
                       "coordinates_precision": precision, "description": c["desc"],
                       "contacts": contacts_of(c["keys"]), "sources": srcs[:15],
                       "_groups": c["gids"],
                       "_telegram_all": [k.split(":", 1)[1] for k in c["keys"] if k.startswith("telegram:")]})
    os.makedirs(PRIV, exist_ok=True)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    json.dump({"generated_at": now, "businesses": result},
              open(os.path.join(PRIV, "businesses.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    cat = collections.Counter(b["category"] for b in result)
    city = collections.Counter(b["city"] or "(немає)" for b in result)
    prec = collections.Counter(b["coordinates_precision"] or "none" for b in result)
    lines = [f"generated_at: {now}", f"card lines: {len(cards)}; unknown group ids: {len(unknown)} {unknown[:10]}",
             f"businesses after merge: {len(result)}", "",
             f"with coordinates: {len(result) - prec['none']} (address {prec['address']}, city {prec['city']})",
             f"without coordinates: {prec['none']}", "", "By category:"]
    lines += [f"  {k}: {v}" for k, v in cat.most_common()]
    lines += ["", "By city:"] + [f"  {k}: {v}" for k, v in city.most_common()]
    open(os.path.join(PRIV, "stats.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines[:8]))


if __name__ == "__main__":
    main()
