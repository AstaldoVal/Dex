"""Build data/businesses.json (the file the site serves) from out_private/businesses.json.

Default (decision 2026-12-08): publish every card. data/ is gitignored and deployed only from the Mac,
so the business list never lands in the public GitHub repo.
PUBLIC_ONLY=1 restores the old rule: a card is published only if the business has a public presence: a website, an Instagram
account, or a Telegram handle that resolves to a public channel, group or bot.
Personal Telegram accounts do not count. Handles are resolved read-only through the
Telethon session (see tg_fetch.client); results are cached in scraper/out/tg_resolve.json.
"""
import asyncio, datetime, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, HERE)

# Ticket shops, venues, franchises and booking tools: not the business's own site.
GENERIC_DOMAINS = {"concert.com", "buytickets.at", "billetto.pt", "serralves.pt", "worldsmarathons.com",
                   "fabricabracodeprata.com", "remax.pt", "cal.com", "maps.app.goo.gl", "linktr.ee",
                   "forms.gle", "docs.google.com", "wa.me"}
CACHE = os.path.join(HERE, "out", "tg_resolve.json")


async def resolve_all(handles):
    from telethon import errors
    from telethon.tl.types import Channel, User, Chat
    import tg_fetch
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    # Usernames of chats the account is already in are known public channels/groups.
    dlg = os.path.join(HERE, "out", "dialogs.json")
    if os.path.exists(dlg):
        for d in json.load(open(dlg)):
            if d.get("username"):
                cache.setdefault(d["username"].lower(), "channel" if d.get("kind") == "channel" else "group")
    todo = [h for h in handles if h not in cache]
    print(f"handles: {len(handles)}, cached: {len(handles) - len(todo)}, to resolve: {len(todo)}")
    if todo and os.getenv("TG_WEB_ONLY"):
        resolve_web(todo, cache)
        todo = []
    if todo:
        c = tg_fetch.client()
        await c.connect()
        if not await c.is_user_authorized():
            sys.exit("Telegram session is not authorized.")
        for i, h in enumerate(todo):
            try:
                e = await c.get_entity(h)
                if isinstance(e, Channel):
                    kind = "channel" if e.broadcast else "group"
                elif isinstance(e, Chat):
                    kind = "group"
                elif isinstance(e, User):
                    kind = "bot" if e.bot else "person"
                else:
                    kind = "other"
            except errors.FloodWaitError as fw:
                if fw.seconds > 120:
                    print(f"flood wait {fw.seconds}s at {i}/{len(todo)}; switching to public t.me pages")
                    break
                await asyncio.sleep(fw.seconds + 1)
                continue
            except (ValueError, errors.UsernameInvalidError, errors.UsernameNotOccupiedError):
                kind = "missing"
            except Exception as ex:  # keep going on odd errors
                kind = "error:" + type(ex).__name__
            cache[h] = kind
            if i % 20 == 0:
                json.dump(cache, open(CACHE, "w"), indent=0)
                print(f"  {i}/{len(todo)}")
            await asyncio.sleep(1.5)
        json.dump(cache, open(CACHE, "w"), indent=0)
        await c.disconnect()
    rest = [h for h in handles if h not in cache]
    if rest:
        resolve_web(rest, cache)
    return cache


def resolve_web(handles, cache):
    """Fallback when Telegram rate-limits username lookups: read the public t.me/<handle> preview page."""
    import time, urllib.request
    print(f"resolving {len(handles)} handles via t.me pages")
    for i, h in enumerate(handles):
        try:
            req = urllib.request.Request(f"https://t.me/{h}", headers={"User-Agent": "ukr-pt-catalog/0.1"})
            html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
        except Exception as ex:
            cache[h] = "error:" + type(ex).__name__
            continue
        extra = re.search(r'tgme_page_extra">([^<]*)', html)
        extra = extra.group(1) if extra else ""
        if "tgme_page_title" not in html:
            kind = "missing"
        elif "subscriber" in extra:
            kind = "channel"
        elif "member" in extra:
            kind = "group"
        elif h.lower().endswith("bot"):
            kind = "bot"
        else:
            kind = "person"
        cache[h] = kind
        if i % 25 == 0:
            json.dump(cache, open(CACHE, "w"), indent=0)
            print(f"  web {i}/{len(handles)}")
        time.sleep(1.0)
    json.dump(cache, open(CACHE, "w"), indent=0)


def domain(url):
    return re.sub(r"^https?://", "", url).split("/")[0].lower()


def main():
    priv = json.load(open(os.path.join(APP, "out_private", "businesses.json"), encoding="utf-8"))["businesses"]
    for b in priv:
        w = b["contacts"].get("website")
        if w and domain(w) in GENERIC_DOMAINS:
            del b["contacts"]["website"]
    all_cards = not os.getenv("PUBLIC_ONLY")
    need = [] if all_cards else sorted({h.lower() for b in priv if not b["contacts"].get("website") and not b["contacts"].get("instagram")
                   for h in b.get("_telegram_all", [])})
    kinds = asyncio.run(resolve_all(need))
    public, unresolved = [], 0
    for b in priv:
        tg_public = [h for h in b.get("_telegram_all", []) if kinds.get(h.lower()) in ("channel", "group", "bot")]
        if not all_cards and not (b["contacts"].get("website") or b["contacts"].get("instagram") or tg_public):
            if any(h.lower() not in kinds for h in b.get("_telegram_all", [])):
                unresolved += 1
            continue
        contacts = dict(b["contacts"])
        if tg_public:
            contacts["telegram"] = tg_public[0]
        sources = [{"channel": s["channel"],
                    "link": None if (s.get("link") or "").startswith("https://t.me/c/") else s.get("link"),
                    "date": s.get("date")} for s in b["sources"]]
        out = {k: b[k] for k in ("id", "name", "category", "tags", "city", "address", "coordinates", "coordinates_precision", "description")}
        out["contacts"] = contacts
        out["sources"] = sources
        public.append(out)
    # Hand-added or owner-supplied cards (out_private/manual_cards.json, never committed):
    # a card with an existing id replaces that card's fields, a new id is added.
    man_path = os.path.join(APP, "out_private", "manual_cards.json")
    if os.path.exists(man_path):
        by_id = {b["id"]: b for b in public}
        for m in json.load(open(man_path, encoding="utf-8")):
            if m["id"] in by_id:
                cur = by_id[m["id"]]
                for k, v in m.items():
                    cur[k] = {**cur.get(k, {}), **v} if k == "contacts" else v
            else:
                m.setdefault("sources", [])
                public.append(m)
        print(f"manual cards applied: {len(json.load(open(man_path)))}")
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    json.dump({"generated_at": now, "businesses": public},
              open(os.path.join(APP, "data", "businesses.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"private cards: {len(priv)}; published: {len(public)}; skipped with unresolved handles: {unresolved}")


if __name__ == "__main__":
    main()
