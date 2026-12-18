[Deutsch](#deutsch) | [English](#english)

## Deutsch

### Shop-Bot für digitale Produkte
Telegram-Bot in Python für den automatischen Verkauf von Spielwährung, Geschenkkarten, Spielschlüsseln, Steam-Guthaben sowie Telegram Stars und Premium. Entwickelt mit KI-Unterstützung. Sprachen: Deutsch, Englisch, Russisch (nach Telegram-Einstellung).

**Funktionen:** Katalog mit Suche, Prüfung der Spiel-ID, Zahlung per Telegram Stars und USDT (OxaPay), automatische Lieferung, Wiederholung bei Fehlern, Erstattung von Stars, Bestellverlauf, Admin-Befehle (`/admin`, `/manual_check`, `/resend`, `/refund`).

**Technik:** Python, asyncio, aiogram 3, aiohttp, SQLite (aiosqlite), Zahlungs- und Lieferanten-API

**Start:** `pip install -r requirements.txt`, `.env.example` nach `.env` kopieren, eigene Werte eintragen, dann `python bot.py`.

**Hinweis:** Die Zugangsdaten stehen nicht im Repository. Für einen echten Betrieb in Deutschland ist in der Regel ein Gewerbe erforderlich.

## English

### Digital goods shop bot
A Telegram bot written in Python for automatic sales of game currency, gift cards, game keys, Steam top-ups and Telegram Stars/Premium. Built with AI assistance. Languages: German, English, Russian (based on your Telegram settings).

**Features:** searchable catalog, game ID validation, payment with Telegram Stars and USDT (OxaPay), automatic delivery, retries on failures, Stars refunds, order history, admin commands (`/admin`, `/manual_check`, `/resend`, `/refund`).

**Tech stack:** Python, asyncio, aiogram 3, aiohttp, SQLite (aiosqlite), payment and supplier APIs

**Run:** `pip install -r requirements.txt`, copy `.env.example` to `.env`, fill in your own values, then `python bot.py`.

**Note:** No credentials are stored in the repository. Running a real shop in Germany usually requires a business registration (Gewerbe).
