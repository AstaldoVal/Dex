# Ukrainian businesses in Portugal

Static catalog page (list + map, search, filters by category and city) built from posts in Telegram channels and chats.

## Structure

- `index.html` - the page. Leaflet + OpenStreetMap, no build step.
- `data/businesses.json` - the catalog. Schema: `data/schema.json`.
- `scraper/tg_fetch.py` - reads Telegram with your own account (Telethon, read-only) and dumps posts to `scraper/out/`.

## Run the page locally

- `cd apps/ukr-businesses-pt && python3 -m http.server 8080`, then open http://localhost:8080 (add `#map` to open the map).

## Collect Telegram posts

0. In a Dex vault with Telegram already set up (`TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `TELEGRAM_SESSION_PATH` in the vault `.env`), place this folder inside the vault and skip steps 1-2: the script finds the vault `.env` and uses a temporary copy of the existing session.
1. Otherwise get `api_id` and `api_hash` at https://my.telegram.org (API development tools).
2. Put both values in `~/.config/ukr-businesses-pt.env` (format as in `scraper/.env.example`), or in `scraper/.env`. `.env`, the session (`.tg/`) and `out/` are gitignored. Never commit them.
3. `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
4. `.venv/bin/python tg_fetch.py list` - log in by QR (Telegram on phone: Settings, Devices, Link Desktop Device). Writes `out/dialogs.json` and `out/selected.txt` with chats that match Portugal keywords.
5. Edit `out/selected.txt` if needed, then `.venv/bin/python tg_fetch.py fetch --days 365`.

## Pipeline after collection

- Extract businesses from `out/messages/*.jsonl` (LLM pass), dedupe by name + contacts, merge sources.
- Geocode addresses (Nominatim, 1 req/s), city-level fallback when there is no street address.
- Write `data/businesses.json`. Posts are not stored in the repo, only the extracted business cards with links back to the source post.

## Categories

- Краса, Їжа, Ремонт і будівництво, Авто, Перевезення, Нерухомість, Бухгалтерія та документи, Юристи, Медицина, Освіта, Діти, IT і дизайн, Фото і відео, Прибирання, Тварини, Події, Інше.
