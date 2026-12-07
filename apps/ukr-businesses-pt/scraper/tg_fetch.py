#!/usr/bin/env python3
"""Collect posts from Telegram channels/groups about Ukrainians in Portugal.

Runs locally on your machine with your own Telegram account (read-only).
Reuses the Dex vault Telegram setup (.env TELEGRAM_API_ID/HASH + TELEGRAM_SESSION_PATH) when present;
otherwise credentials live in ~/.config/ukr-businesses-pt.env (or scraper/.env) and the session in scraper/.tg/ (both gitignored).

  python tg_fetch.py list                 # log in, list all chats, mark Portugal-related ones
  python tg_fetch.py fetch                # download posts from chats in out/selected.txt
  python tg_fetch.py fetch --auto         # ...or from every chat that matched keywords
  python tg_fetch.py fetch --days 730     # how far back to go (default 365)

Output: out/dialogs.json, out/messages/<chat_id>.jsonl
"""
from __future__ import annotations

import argparse
import asyncio
import atexit
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from telethon import TelegramClient, errors
from telethon.tl.types import Channel, Chat

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
SESSION = HERE / ".tg" / "session"

KEYWORDS = [
    "portugal", "portugues", "португал", "лиссабон", "лісабон", "lisbon", "lisboa",
    "porto", "порту", "алгарв", "algarve", "faro", "фару", "braga", "брага", "coimbra",
    "коимбр", "коїмбр", "cascais", "кашкайш", "setubal", "setúbal", "сетубал", "madeira",
    "мадейр", "мадеір", "azores", "açores", "азор", "sintra", "синтр", "aveiro", "авейру",
    "leiria", "лейрі", "лейри", "albufeira", "альбуфейр", "portimão", "portimao",
]
KW_RE = re.compile("|".join(re.escape(k) for k in KEYWORDS), re.IGNORECASE)


def load_env(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and "=" in line and not line.startswith("#"):
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def find_dex_env() -> Path | None:
    """Walk up from this file to find a Dex vault .env with Telegram keys."""
    for p in [HERE, *HERE.parents]:
        f = p / ".env"
        if f.is_file() and "TELEGRAM_API_ID" in f.read_text():
            return f
    return None


def client() -> TelegramClient:
    # Order: scraper/.env, ~/.config/ukr-businesses-pt.env, then the Dex vault .env (existing Telegram setup).
    load_env(HERE / ".env")
    load_env(Path.home() / ".config" / "ukr-businesses-pt.env")
    dex_env = find_dex_env()
    if dex_env:
        load_env(dex_env)
    api_id = os.getenv("TG_API_ID") or os.getenv("TELEGRAM_API_ID")
    api_hash = os.getenv("TG_API_HASH") or os.getenv("TELEGRAM_API_HASH")
    if not api_id or not api_hash:
        sys.exit("Missing Telegram API keys (TG_API_ID/TG_API_HASH or Dex TELEGRAM_API_ID/TELEGRAM_API_HASH).")
    SESSION.parent.mkdir(exist_ok=True)
    session = str(SESSION)
    dex_session = os.getenv("TELEGRAM_SESSION_PATH")
    if not dex_session:
        # Default to the Dex vault's main Telegram session (<DEX root>/.claude/telegram/telegram) when unset.
        for root in [HERE, *HERE.parents]:
            default = root / ".claude" / "telegram" / "telegram"
            if Path(str(default) + ".session").is_file():
                dex_session = str(default)
                break
    if dex_session and Path(dex_session + ".session").is_file():
        # Work on a private copy of Dex's authorized session so we never lock the one telegram-mcp uses.
        tmp = Path(tempfile.mkdtemp(prefix="tgcat-"))
        shutil.copy2(dex_session + ".session", tmp / "s.session")
        atexit.register(shutil.rmtree, tmp, True)
        session = str(tmp / "s")
        print("Using existing Dex Telegram session.")
    return TelegramClient(session, int(api_id), api_hash)


async def login(c: TelegramClient) -> None:
    await c.connect()
    if await c.is_user_authorized():
        return
    print("Not logged in. Scan the QR code: Telegram on phone -> Settings -> Devices -> Link Desktop Device.")
    qr = await c.qr_login()
    while True:
        _show_qr(qr.url)
        try:
            await qr.wait(timeout=60)
            break
        except asyncio.TimeoutError:
            await qr.recreate()
        except errors.SessionPasswordNeededError:
            pw = os.getenv("TG_2FA_PASSWORD") or __import__("getpass").getpass("Telegram 2FA password: ")
            await c.sign_in(password=pw)
            break
    print("Logged in.")


def _show_qr(url: str) -> None:
    import qrcode
    img_path = OUT / "login_qr.png"
    OUT.mkdir(exist_ok=True)
    qrcode.make(url).save(img_path)
    q = qrcode.QRCode(border=1)
    q.add_data(url)
    q.print_ascii(invert=True)
    print(f"(also saved to {img_path}; valid ~60s, refreshes automatically)")
    if sys.platform == "darwin":
        os.system(f"open '{img_path}'")


def kind(entity) -> str:
    if isinstance(entity, Channel):
        if getattr(entity, "forum", False):
            return "forum"
        return "channel" if entity.broadcast else "supergroup"
    if isinstance(entity, Chat):
        return "group"
    return "user"


async def cmd_list(c: TelegramClient) -> None:
    rows = []
    async for d in c.iter_dialogs():
        k = kind(d.entity)
        if k == "user":
            continue
        uname = getattr(d.entity, "username", None)
        rows.append({
            "id": d.id, "title": d.name, "username": uname, "kind": k,
            "match": bool(KW_RE.search(f"{d.name} {uname or ''}")),
        })
    OUT.mkdir(exist_ok=True)
    (OUT / "dialogs.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    matched = [r for r in rows if r["match"]]
    sel = OUT / "selected.txt"
    if not sel.exists():
        sel.write_text("".join(f"{r['id']}\t{r['title']}\n" for r in matched))
    print(f"{len(rows)} chats total, {len(matched)} match Portugal keywords.")
    print(f"Saved out/dialogs.json and out/selected.txt (edit selected.txt to add/remove chats).")


def msg_link(entity, msg_id: int) -> str | None:
    uname = getattr(entity, "username", None)
    if uname:
        return f"https://t.me/{uname}/{msg_id}"
    if isinstance(entity, Channel):
        return f"https://t.me/c/{entity.id}/{msg_id}"
    return None


async def cmd_fetch(c: TelegramClient, days: int, auto: bool) -> None:
    dialogs = json.loads((OUT / "dialogs.json").read_text()) if (OUT / "dialogs.json").exists() else None
    if dialogs is None:
        sys.exit("Run `python tg_fetch.py list` first.")
    if auto:
        ids = [d["id"] for d in dialogs if d["match"]]
    else:
        ids = [int(l.split("\t")[0]) for l in (OUT / "selected.txt").read_text().splitlines() if l.strip() and not l.startswith("#")]
    since = datetime.now(timezone.utc) - timedelta(days=days)
    (OUT / "messages").mkdir(parents=True, exist_ok=True)
    for chat_id in ids:
        try:
            entity = await c.get_entity(chat_id)
        except Exception as e:  # left the chat, etc.
            print(f"skip {chat_id}: {e}")
            continue
        title = getattr(entity, "title", str(chat_id))
        path = OUT / "messages" / f"{chat_id}.jsonl"
        n = 0
        with path.open("w") as f:
            try:
                async for m in c.iter_messages(entity):
                    if m.date < since:
                        break
                    text = m.message or ""
                    if len(text) < 40:  # skip chatter / stickers
                        continue
                    sender = None
                    if m.sender is not None:
                        sender = getattr(m.sender, "username", None)
                    topic = None
                    if m.reply_to and getattr(m.reply_to, "forum_topic", False):
                        topic = m.reply_to.reply_to_top_id or m.reply_to.reply_to_msg_id
                    f.write(json.dumps({
                        "chat_id": chat_id, "chat": title, "id": m.id, "date": m.date.isoformat(),
                        "topic_id": topic, "sender": sender, "text": text,
                        "link": msg_link(entity, m.id), "views": m.views,
                    }, ensure_ascii=False) + "\n")
                    n += 1
            except errors.FloodWaitError as e:
                print(f"flood wait {e.seconds}s on {title}, sleeping")
                await asyncio.sleep(e.seconds + 1)
            except errors.ChannelPrivateError:
                print(f"skip {title}: private / no access")
            except Exception as e:  # undecodable message type etc.: keep what we have, move on
                print(f"partial {title}: stopped after {n} posts ({type(e).__name__})")
        print(f"{title}: {n} posts")
    print("Done. Messages in out/messages/.")


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list", "fetch"])
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--auto", action="store_true")
    a = ap.parse_args()
    c = client()
    await login(c)
    try:
        if a.cmd == "list":
            await cmd_list(c)
        else:
            await cmd_fetch(c, a.days, a.auto)
    finally:
        await c.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
