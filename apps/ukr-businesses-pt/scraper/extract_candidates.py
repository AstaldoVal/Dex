#!/usr/bin/env python3
"""Prefilter collected Telegram posts down to business/service offers and group them by contact.

  python extract_candidates.py            # reads out/messages/*.jsonl, writes out/candidates.jsonl

A post is kept when it has a contact signal (PT phone, @handle, t.me link, instagram, web link, email)
AND offer language, or when it comes from a directory-type channel. Recommendation posts
("рекомендую/раджу/советую" + contact) are kept as mentions. Candidates are then grouped by
normalized contact (telegram handle, phone digits, instagram, web domain, email).
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
MSG_DIR = HERE / "out" / "messages"
OUT = HERE / "out" / "candidates.jsonl"

DIRECTORY_CHANNELS = [
    "справочник", "профессионалы", "профи portugal", "каталог специалистов", "справочная португалии",
    "майстер лісабон", "food market portugal", "lépta", "борщ в лиссабоне", "ola estate",
]

# --- contact signals -------------------------------------------------------
PHONE_RE = re.compile(r"(?<![\d+])(?:(?:\+|00)\s?351[\s.-]?)?(9[1236]\d(?:[\s.-]?\d){6}|2\d(?:[\s.-]?\d){7})(?!\d)")
INTL_PHONE_RE = re.compile(r"(?<![\d])\+(?!351)(?:380|44|48|49|33|34|373|375)[\d\s().-]{8,16}\d")
HANDLE_RE = re.compile(r"(?<![\w.@/])@([A-Za-z][A-Za-z0-9_]{3,31})\b")
TME_RE = re.compile(r"(?:https?://)?(?:t\.me|telegram\.me)/(?!c/|\+|joinchat|addlist|share|s/)([A-Za-z][A-Za-z0-9_]{3,31})", re.I)
INSTA_RE = re.compile(r"(?:https?://)?(?:www\.)?instagram\.com/([A-Za-z0-9_.]{2,30})", re.I)
INSTA_WORD_RE = re.compile(r"(?:instagram|инстаграм|інстаграм|insta|инста|інста)\s*[:\-–]?\s*@?([A-Za-z0-9_.]{3,30})", re.I)
URL_RE = re.compile(r"https?://([A-Za-z0-9.-]+\.[A-Za-z]{2,})(/[^\s)\]]*)?", re.I)
BARE_DOMAIN_RE = re.compile(r"(?<![@\w./])((?:[a-z0-9-]+\.)+(?:pt|com|eu|net|org|store|shop|online|site|studio|io|me|ua))\b", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

# domains and handles that are never a business contact
NON_BUSINESS_DOMAINS = {
    "t.me", "telegram.me", "telegram.org", "instagram.com", "facebook.com", "fb.com", "youtube.com", "youtu.be",
    "google.com", "goo.gl", "maps.app.goo.gl", "maps.google.com", "forms.gle", "docs.google.com", "drive.google.com",
    "bit.ly", "tinyurl.com", "wa.me", "api.whatsapp.com", "chat.whatsapp.com", "whatsapp.com", "linktr.ee",
    "gov.pt", "portaldasfinancas.gov.pt", "aima.gov.pt", "sef.pt", "seg-social.pt", "sns.gov.pt", "eportugal.gov.pt",
    "wikipedia.org", "booking.com", "airbnb.com", "idealista.pt", "olx.pt", "imovirtual.com", "linkedin.com",
    "x.com", "twitter.com", "tiktok.com", "vk.com", "zoom.us", "meet.google.com", "apple.com", "apps.apple.com",
    "play.google.com", "amazon.com", "gmail.com", "travelask.ru", "travelask.com", "publico.pt", "rtp.pt",
    "observador.pt", "dn.pt", "jn.pt", "sapo.pt", "expresso.pt", "cmjornal.pt", "uol.com.br", "eventbrite.com",
    "eventbrite.pt", "ticketline.sapo.pt", "bol.pt", "github.com", "medium.com", "notion.so", "notion.site",
    "teletype.in", "telegra.ph", "pinterest.com", "threads.net", "reddit.com", "spotify.com", "boosty.to",
    "patreon.com", "calendly.com", "canva.com", "mail.ru", "yandex.ru", "ya.ru", "dzen.ru",
    "ctt.pt", "manuaisescolares.pt", "wayforpay.com", "monobank.ua", "privatbank.ua", "paypal.com", "paypal.me",
    "revolut.me", "revolut.com", "gofundme.com", "lisboa.pt", "sns24.gov.pt", "dre.pt", "diariodarepublica.pt",
    "vercel.app", "netlify.app", "zoom.com", "mbway.pt", "gov.ua", "diia.gov.ua", "mfa.gov.ua", "ukrpost.ua",
    "novaposhta.ua", "novapost.com", "seg-social.gov.pt", "iefp.pt", "dges.gov.pt", "portaldascomunidades.mne.gov.pt",
    "acm.gov.pt", "justica.gov.pt", "irn.justica.gov.pt", "ine.pt", "imt-ip.pt", "cp.pt", "carris.pt", "metrolisboa.pt",
    "flixbus.com", "flixbus.pt", "ryanair.com", "tap.pt", "flytap.com", "wizzair.com", "chatgpt.com", "openai.com",
}
NON_BUSINESS_HANDLES = {"admin", "username", "gmail", "mail", "icloud", "outlook", "hotmail", "yahoo", "travelask"}

# --- language signals ------------------------------------------------------
OFFER_RE = re.compile(
    r"пропону|предлага|послуг|услуг|запис|записат|записа|ціна|цін[иі]|цена|стоимост|вартіст|€|евро|євро|eur\b|"
    r"доставк|майстер|мастер|студі|студи|салон|магазин|ремонт|перевоз|переїзд|бухгалт|юрист|адвокат|"
    r"консультац|маникюр|манікюр|педикюр|брови|ресниц|вій|стрижк|окрашив|фарбуван|массаж|масаж|косметолог|"
    r"торт|выпечк|випічк|пельмен|вареник|заказ|замовл|фотограф|фотосесі|фотосесс|видеосъ|відеозй|"
    r"репетитор|урок|занят|занятт|курс|школ|кружок|гурток|сантехн|электрик|електрик|клининг|прибиран|уборк|"
    r"грумінг|груминг|ветеринар|дизайн|сайт|разработ|розроб|психолог|стоматолог|лікар|врач|переклад|перевод|"
    r"нотаріус|нотариус|оформлен|оформлю|ВНЖ|NIF|NISS|страхов|рієлтор|риелтор|недвиж|нерухом|"
    r"оренда авто|аренда авто|трансфер|такси|таксі|делаю|роблю|виготов|изготов|шью|шию|пошив|ательє|ателье|"
    r"прайс|price|скидк|знижк|акці|акци|бронир|бронюв|пишіть|пишите|звоніть|звоните|обращайтесь|звертайтесь",
    re.I,
)
RECOMMEND_RE = re.compile(r"рекоменду|раджу|советую|рекомендую|раді рекомендувати|очень доволь|дуже задовол|золоті руки|золотые руки", re.I)
QUESTION_RE = re.compile(
    r"посоветуйте|подскажите|порекомендуйте|порадьте|підкажіть|посоветуете|кто знает|хто знає|"
    r"может кто|може хтось|есть ли|чи є |где можно|де можна|ищу|шукаю|нужен|нужна|потрібен|потрібна", re.I)
JOB_SEEKER_RE = re.compile(r"открыт к вакансиям|відкритий до вакансій|ищу подработку|ищу работу|шукаю роботу|ищу подработ|шукаю підробіт|резюме|cv\b|в поиске работы|в пошуку роботи|рассмотрю вакансии|розгляну вакансії", re.I)
VACANCY_RE = re.compile(r"ваканси|вакансі|требуется|потрібен працівник|ищем сотрудник|шукаємо працівник|hiring|we are hiring|зарплата|з/п|зп от", re.I)
PERSONAL_SALE_RE = re.compile(r"продам|продаю|отдам|віддам|віддаю|отдаю|б/у|б\.у\.|почти новый|майже новий|в хорошем состоянии|в гарному стані|самовывоз|самовивіз", re.I)
RENTAL_RE = re.compile(r"сдаю|сдам|здаю|здам|сниму|зніму|аренда комнат|оренда кімнат|сдается|здається|квартир[ау] в аренду|кімнат[ау] в оренду|субаренд|суборенд|ищу квартиру|шукаю квартиру|ищу комнату|шукаю кімнату", re.I)
EVENT_RE = re.compile(r"приглашаем|запрошуємо|афиша|афіша|концерт|вечеринк|вечірк|фестивал|встреча состоится|зустріч відбудеться|meetup|митап|ивент|івент|квиз|квіз|спектакл|выставк|виставк|экскурси|екскурсі", re.I)
BUSINESS_SELF_RE = re.compile(r"\bмы\b|\bми\b|наш[аеиу]?\b|наша|наші|мене звати|меня зовут|я [—-] |я майстер|я мастер|я фотограф|я юрист|я бухгалтер|я психолог|я репетитор|я косметолог|предлагаю|пропоную|принимаю|приймаю|работаю|працюю", re.I)


def is_directory(chat: str) -> bool:
    c = chat.lower()
    return any(d in c for d in DIRECTORY_CHANNELS)


def norm_phone(raw: str) -> str:
    d = re.sub(r"\D", "", raw)
    if d.startswith("00"):
        d = d[2:]
    if len(d) == 9 and d[0] in "29":
        d = "351" + d
    return d


def extract_contacts(text: str, sender: str | None) -> dict:
    keys: dict[str, set] = defaultdict(set)
    for m in PHONE_RE.finditer(text):
        keys["phone"].add(norm_phone(m.group(0)))
    for m in INTL_PHONE_RE.finditer(text):
        d = re.sub(r"\D", "", m.group(0))
        if 10 <= len(d) <= 14:
            keys["phone"].add(d)
    for m in EMAIL_RE.finditer(text):
        keys["email"].add(m.group(0).lower().rstrip("."))
    emails_txt = " ".join(keys["email"])
    for m in INSTA_RE.finditer(text):
        h = m.group(1).lower().strip(".")
        if h not in {"p", "reel", "reels", "stories", "explore", "tv"}:
            keys["instagram"].add(h)
    for m in INSTA_WORD_RE.finditer(text):
        h = m.group(1).lower().strip(".")
        if not h.isdigit() and not h.endswith((".com", ".pt", ".ua", ".net", ".org")) and h not in {"com", "www"}:
            keys["instagram"].add(h)
    for m in TME_RE.finditer(text):
        h = m.group(1).lower()
        if h not in NON_BUSINESS_HANDLES:
            keys["telegram"].add(h)
    for m in HANDLE_RE.finditer(text):
        h = m.group(1).lower()
        if h in NON_BUSINESS_HANDLES or h in emails_txt or h.endswith("bot"):
            continue
        # "@handle" right after instagram wording was already captured as instagram
        before = text[max(0, m.start() - 25):m.start()].lower()
        if re.search(r"insta|инста|інста", before):
            keys["instagram"].add(h)
        else:
            keys["telegram"].add(h)
    for m in URL_RE.finditer(text):
        dom = m.group(1).lower().removeprefix("www.")
        if any(dom == d or dom.endswith("." + d) for d in NON_BUSINESS_DOMAINS):
            continue
        keys["domain"].add(dom)
    for m in BARE_DOMAIN_RE.finditer(text):
        dom = m.group(1).lower().removeprefix("www.")
        if dom in emails_txt or any(dom == d or dom.endswith("." + d) for d in NON_BUSINESS_DOMAINS):
            continue
        if re.fullmatch(r"[a-z0-9-]+\.(pt|com|eu|net|org|store|shop|online|site|studio|io|me|ua)", dom) or dom.count(".") >= 1:
            keys["domain"].add(dom)
    return {k: sorted(v) for k, v in keys.items() if v}


def has_contact(c: dict) -> bool:
    return any(c.get(k) for k in ("phone", "telegram", "instagram", "domain", "email"))


def classify(post: dict, directory: bool) -> str | None:
    """Return 'offer', 'mention', or None (drop)."""
    text = post.get("text") or ""
    if len(text) < 40:
        return None
    contacts = post["_contacts"]
    contact = has_contact(contacts)
    offer = bool(OFFER_RE.search(text))
    recommend = bool(RECOMMEND_RE.search(text))
    head = text[:300]
    if JOB_SEEKER_RE.search(head) or VACANCY_RE.search(head) or re.search(r"^\W*(#\w+\s*)*-?\s*(ищем|ищу|шукаємо|шукаю|требуется|потрібен|потрібна|нужен|нужна)\b", text, re.I):
        return None
    if RENTAL_RE.search(head) and not re.search(r"агентств|агенці|рієлтор|риелтор|недвижимост|нерухомост|imobili", text, re.I):
        return None
    if PERSONAL_SALE_RE.search(head) and not BUSINESS_SELF_RE.search(text) and not directory:
        return None
    if recommend and contact:
        return "mention"
    is_question = bool(QUESTION_RE.search(head)) or (head.strip().endswith("?") and len(text) < 300)
    if is_question and not (offer and BUSINESS_SELF_RE.search(text)):
        return None
    if EVENT_RE.search(head) and not directory and not BUSINESS_SELF_RE.search(text):
        return None
    if directory and (contact or offer):
        return "offer"
    if contact and offer:
        return "offer"
    return None


def load_chat_meta() -> dict:
    f = HERE / "out" / "dialogs.json"
    if not f.is_file():
        return {}
    return {d["id"]: d for d in json.loads(f.read_text(encoding="utf-8"))}


def load_posts():
    for f in sorted(MSG_DIR.glob("*.jsonl")):
        for line in f.open(encoding="utf-8"):
            try:
                p = json.loads(line)
            except json.JSONDecodeError:
                continue
            if p.get("text"):
                yield p


def main() -> None:
    total = 0
    kept: list[dict] = []
    seen_text: dict[str, dict] = {}
    meta = load_chat_meta()
    for p in load_posts():
        total += 1
        directory = is_directory(p.get("chat") or "")
        m = meta.get(p.get("chat_id"), {})
        sender = str(p.get("sender") or "").lower()
        # posts written by a broadcast channel itself: the sender is the channel, not a business
        p["_channel_post"] = m.get("kind") == "channel" or (m.get("username") or "").lower() == sender
        if sender.endswith("bot"):
            # moderator-bot replies start with "@asker": that handle is the person asking, not a business
            p["text"] = re.sub(r"^\s*@\w+[\s,!]*", "", p["text"])
        # review posts in directories name the reviewer ("Заказчик @x", "Автор: @x"): not a business contact
        p["text"] = re.sub(r"(Заказчик|Замовник|Автор|Author)\s*:?\s*@\w+", r"\1", p["text"])
        p["_contacts"] = extract_contacts(p["text"], p.get("sender"))
        own = (m.get("username") or "").lower()
        if own and own in p["_contacts"].get("telegram", []):
            p["_contacts"]["telegram"].remove(own)
            if not p["_contacts"]["telegram"]:
                del p["_contacts"]["telegram"]
        kind = classify(p, directory)
        if kind and not has_contact(p["_contacts"]) and (p["_channel_post"] or not BUSINESS_SELF_RE.search(p["text"])):
            kind = None
        if not kind:
            continue
        p["_kind"] = kind
        p["_directory"] = directory
        # identical reposts (same text) collapse into one, but count as extra mentions
        h = hashlib.sha1(re.sub(r"\s+", " ", p["text"].lower())[:600].encode()).hexdigest()
        if h in seen_text:
            seen_text[h]["_dups"] = seen_text[h].get("_dups", 0) + 1
            seen_text[h].setdefault("_dup_sources", []).append({"chat": p["chat"], "link": p.get("link"), "date": p.get("date")})
            continue
        seen_text[h] = p
        kept.append(p)

    # --- grouping by normalized contacts (union-find) -------------------------
    def post_keys(p):
        c = p["_contacts"]
        ks = [f"{k}:{v}" for k in ("telegram", "phone", "instagram", "domain", "email") for v in c.get(k, [])]
        # an offer in a group chat with no contact in text: the sender is the contact
        if not ks and p.get("sender") and p["_kind"] == "offer" and not p["_channel_post"] and not str(p["sender"]).isdigit():
            ks = [f"telegram:{str(p['sender']).lower()}"]
        return ks

    # Hub keys (channel signatures, admin handles) co-occur with many unrelated contacts. Don't merge through them.
    cooc: dict[str, set] = defaultdict(set)
    for p in kept:
        ks = post_keys(p)
        p["_keys"] = ks
        for k in ks:
            cooc[k].update(x for x in ks if x != k)
    hub = {k for k, v in cooc.items() if len(v) > 8}

    parent: dict[str, str] = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for p in kept:
        ks = [k for k in p["_keys"] if k not in hub]
        p["_gkeys"] = ks
        for k in ks:
            find(k)
        for a, b in zip(ks, ks[1:]):
            union(a, b)

    groups: dict[str, list] = defaultdict(list)
    dropped_hub_only = 0
    for p in kept:
        if p["_gkeys"]:
            groups[find(p["_gkeys"][0])].append(p)
        else:
            dropped_hub_only += 1

    out_rows = []
    for root, posts in groups.items():
        all_keys = sorted({k for p in posts for k in p["_gkeys"]} or {root})
        mentions = sum(1 + p.get("_dups", 0) for p in posts)
        chats = sorted({p["chat"] for p in posts} | {s["chat"] for p in posts for s in p.get("_dup_sources", [])})
        top = sorted(posts, key=lambda p: (p.get("date") or "", len(p["text"])), reverse=True)
        pick = top[:2]
        longest = max(posts, key=lambda p: len(p["text"]))
        if longest not in pick:
            pick.append(longest)
        else:
            pick = top[:3]
        sources = [{"channel": p["chat"], "link": p.get("link"), "date": (p.get("date") or "")[:10]} for p in posts]
        sources += [{"channel": s["chat"], "link": s.get("link"), "date": (s.get("date") or "")[:10]} for p in posts for s in p.get("_dup_sources", [])]
        sources.sort(key=lambda s: s["date"] or "", reverse=True)
        out_rows.append({
            "group_id": hashlib.sha1(root.encode()).hexdigest()[:10],
            "keys": all_keys,
            "mentions": mentions,
            "offers": sum(1 for p in posts if p["_kind"] == "offer"),
            "recommendations": sum(1 for p in posts if p["_kind"] == "mention"),
            "directory": any(p["_directory"] for p in posts),
            "chats": chats,
            "last_date": max((p.get("date") or "") for p in posts)[:10],
            "posts": [{"chat": p["chat"], "date": (p.get("date") or "")[:10], "sender": p.get("sender"),
                       "link": p.get("link"), "kind": p["_kind"], "text": p["text"][:2500]} for p in pick],
            "sources": sources[:15],
        })
    out_rows.sort(key=lambda r: (not r["directory"], -r["mentions"], r["last_date"]), reverse=False)
    with OUT.open("w", encoding="utf-8") as f:
        for r in out_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    kinds = Counter(p["_kind"] for p in kept)
    print(f"posts read: {total}")
    print(f"candidate posts (unique text): {len(kept)}  offers={kinds['offer']} mentions={kinds['mention']}")
    print(f"hub keys ignored for merging: {len(hub)}  posts with only hub keys dropped: {dropped_hub_only}")
    print(f"groups: {len(out_rows)}  (directory groups: {sum(r['directory'] for r in out_rows)}, "
          f"2+ mentions: {sum(r['mentions'] >= 2 for r in out_rows)})")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
