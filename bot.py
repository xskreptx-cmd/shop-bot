# -*- coding: utf-8 -*-
"""Telegram shop bot: gift cards, game top-ups, game keys, Steam, Telegram Stars/Premium.
Supplier API: FazerCards. Payments: Telegram Stars and OxaPay (USDT).
Secrets are read from environment variables or from a .env file next to bot.py.
"""
import asyncio, logging, uuid, aiohttp, aiosqlite, os, html, json, sys, time, shutil, re
from decimal import Decimal, ROUND_CEILING
from datetime import datetime, timedelta, timezone

from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import (Message, CallbackQuery, PreCheckoutQuery, LabeledPrice, InlineKeyboardButton,
                           InputMediaPhoto, BufferedInputFile, ErrorEvent, ReplyKeyboardMarkup, KeyboardButton)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart, Command
from aiogram.exceptions import TelegramBadRequest
from i18n import _, variants, use_user, lang_mw

# ====================== КОНФИГ ======================
def _load_env(path):
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except FileNotFoundError:
        pass

_load_env(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
FAZER_API_KEY = os.getenv("FAZER_API_KEY", "")
OXAPAY_MERCHANT_KEY = os.getenv("OXAPAY_MERCHANT_KEY", "")
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "").lstrip("@")
REVIEWS_URL = os.getenv("REVIEWS_URL", "")   # необязательно: ссылка на канал с отзывами
CHAT_URL = os.getenv("CHAT_URL", "")         # необязательно: ссылка на чат
try:
    ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
except ValueError:
    ADMIN_ID = 0
DB_NAME = os.getenv("DB_NAME", "users.db")
LOW_BALANCE_USD = Decimal(os.getenv("LOW_BALANCE_USD", "10"))

# Наценки и курс Stars
CRYPTO_MARKUP = Decimal("1.35")
STARS_MARKUP = Decimal("2.0")
STARS_USD = Decimal("0.013")
UNDERPAID_COVERAGE = Decimal("2.5")   # % недоплаты, который принимаем (должен совпадать с under_paid_coverage в счёте)
TG_MARKUP = Decimal(os.getenv("TG_MARKUP", "1.20"))          # наценка на Telegram Stars / Premium
STEAM_MARKUP = Decimal(os.getenv("STEAM_MARKUP", "1.15"))    # наценка на пополнение Steam
SPECIAL_TYPES = ("tg_stars", "tg_premium", "steam_topup")    # товары вне каталога, оплата только USDT
NO_IDEMPOTENCY = ("tg_stars", "tg_premium")                  # у этих методов FZ идемпотентность не описана -> без автоповтора

BASE_URL = "https://api.fzr.cards/api/v2"
MEDIA_ROOT = "https://api.fzr.cards"
HEADERS = {"X-API-Key": FAZER_API_KEY, "Content-Type": "application/json", "Accept": "application/json"}

MAX_DELIVERY_ATTEMPTS = 5
PER_PAGE = 10

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
router = Router()
for _observer in (router.message, router.callback_query, router.pre_checkout_query):
    _observer.outer_middleware(lang_mw)
esc = html.escape


def check_config():
    errs = []
    if not BOT_TOKEN: errs.append("BOT_TOKEN")
    if not FAZER_API_KEY: errs.append("FAZER_API_KEY")
    if not OXAPAY_MERCHANT_KEY: errs.append("OXAPAY_MERCHANT_KEY")
    if not ADMIN_ID: errs.append("ADMIN_ID")
    if not SUPPORT_USERNAME: errs.append("SUPPORT_USERNAME")
    if errs:
        print("❌ ОШИБКА КОНФИГУРАЦИИ. Не заданы (см. файл .env):", *errs, sep="\n - ")
        sys.exit(1)


# ====================== УТИЛИТЫ ======================
def now_utc():
    return datetime.now(timezone.utc)

def _utc_str(dt):
    return dt.strftime('%Y-%m-%d %H:%M:%S')

def in_minutes(m):
    return _utc_str(now_utc() + timedelta(minutes=m))

def _age_minutes(p):
    try:
        dt = datetime.strptime(p['created_at'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
        return (now_utc() - dt).total_seconds() / 60
    except Exception:
        return 0

def _int(v, default=0):
    try:
        return int(v)
    except Exception:
        return default

def calc_usdt(price_usd: Decimal) -> Decimal:
    return (price_usd * CRYPTO_MARKUP).quantize(Decimal("0.01"), rounding=ROUND_CEILING)

def calc_stars(price_usd: Decimal) -> int:
    return int(((price_usd * STARS_MARKUP) / STARS_USD).to_integral_value(rounding=ROUND_CEILING))

def usdt_price(cost: Decimal, markup: Decimal) -> Decimal:
    return (cost * markup).quantize(Decimal("0.01"), rounding=ROUND_CEILING)

def like_escape(s):
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

def base_name(n):
    return n.split('(')[0].strip()

_session = None
def http():
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession()
    return _session

def tmo(sec):
    return aiohttp.ClientTimeout(total=sec)

async def _read_json(r):
    try:
        return await r.json(content_type=None)
    except Exception:
        return None

_notify_last = {}
async def notify_admin(bot, text, key=None, cooldown=3600):
    if key:
        if time.time() - _notify_last.get(key, 0) < cooldown:
            return
        _notify_last[key] = time.time()
    try:
        await bot.send_message(ADMIN_ID, f"⚠️ <b>АДМИН!</b>\n\n<pre>{esc(str(text))[:3800]}</pre>")
    except Exception as e:
        logging.error(f"admin notify err: {e}")

async def safe_edit(msg, text, kb=None):
    try:
        await msg.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        await msg.answer(text, reply_markup=kb)


# ====================== БАЗА ======================
def connect():
    return aiosqlite.connect(DB_NAME, timeout=30)

async def fetch_all(sql, params=()):
    async with connect() as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(sql, params) as c:
            return await c.fetchall()

async def fetch_one(sql, params=()):
    rows = await fetch_all(sql, params)
    return rows[0] if rows else None

async def execute(sql, params=()):
    async with connect() as db:
        cur = await db.execute(sql, params)
        await db.commit()
        return cur.rowcount

async def init_db():
    async with connect() as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA synchronous=NORMAL")
        await db.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, pubg_id TEXT)")
        await db.execute("CREATE TABLE IF NOT EXISTS saved_fields (user_id INTEGER, category_id TEXT, fields_json TEXT, PRIMARY KEY (user_id, category_id))")
        await db.execute("CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, item_name TEXT, price REAL, currency TEXT, status TEXT, telegram_charge_id TEXT UNIQUE, fazer_order_id TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
        try: await db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_charge ON orders(telegram_charge_id)")
        except aiosqlite.IntegrityError: pass
        await db.execute("CREATE TABLE IF NOT EXISTS games (category_id TEXT, name TEXT, type TEXT, image_url TEXT, PRIMARY KEY (category_id, type))")
        await db.execute("CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY AUTOINCREMENT, type_id TEXT, cat_id TEXT, offer_id TEXT, price_usd REAL, name TEXT, fields_json TEXT)")
        await db.execute("""CREATE TABLE IF NOT EXISTS pending_orders (
            invoice_id TEXT PRIMARY KEY, idempotency_key TEXT UNIQUE, fazer_order_id TEXT, provider_order_id TEXT,
            telegram_charge_id TEXT UNIQUE, user_id INTEGER, chat_id INTEGER, type_id TEXT, cat_id TEXT, offer_id TEXT,
            player_id TEXT, item_name TEXT, price_usd REAL, price_usdt REAL, paid_amount REAL, paid_currency TEXT,
            status TEXT, fields_json TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            retry_count INTEGER DEFAULT 0, next_retry_at TIMESTAMP, last_notified TEXT,
            refund_status TEXT DEFAULT 'none', delivery_attempts INTEGER DEFAULT 0, codes_json TEXT
        )""")
        for col, ctype in [
            ("idempotency_key", "TEXT"), ("fazer_order_id", "TEXT"), ("provider_order_id", "TEXT"),
            ("telegram_charge_id", "TEXT"), ("chat_id", "INTEGER"), ("status", "TEXT"),
            ("fields_json", "TEXT"), ("paid_amount", "REAL"), ("paid_currency", "TEXT"),
            ("retry_count", "INTEGER DEFAULT 0"), ("next_retry_at", "TIMESTAMP"),
            ("last_notified", "TEXT"), ("refund_status", "TEXT DEFAULT 'none'"),
            ("delivery_attempts", "INTEGER DEFAULT 0"), ("codes_json", "TEXT")
        ]:
            try: await db.execute(f"ALTER TABLE pending_orders ADD COLUMN {col} {ctype}")
            except aiosqlite.OperationalError: pass
        try: await db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_pending_charge ON pending_orders(telegram_charge_id) WHERE telegram_charge_id IS NOT NULL")
        except aiosqlite.IntegrityError: pass
        try: await db.execute("ALTER TABLE orders ADD COLUMN fazer_order_id TEXT")
        except aiosqlite.OperationalError: pass
        try: await db.execute("ALTER TABLE items ADD COLUMN fields_json TEXT")
        except aiosqlite.OperationalError: pass

        await db.execute("UPDATE pending_orders SET status='pending_payment' WHERE status IS NULL")
        await db.execute("UPDATE pending_orders SET chat_id=user_id WHERE chat_id IS NULL")
        await db.execute("UPDATE pending_orders SET refund_status='none' WHERE refund_status IS NULL")
        # после падения процесса: зависшие выдачи -> ручная проверка, незавершённые возвраты -> повтор
        await db.execute("UPDATE pending_orders SET status='manual_check' WHERE status='delivering'")
        await db.execute("UPDATE pending_orders SET refund_status='failed' WHERE refund_status='pending'")
        await db.commit()

async def save_fields(uid, cid, fields):
    await execute("INSERT INTO saved_fields (user_id,category_id,fields_json) VALUES (?,?,?) "
                  "ON CONFLICT(user_id,category_id) DO UPDATE SET fields_json=excluded.fields_json",
                  (uid, cid, json.dumps(fields)))

async def load_fields(uid, cid):
    row = await fetch_one("SELECT fields_json FROM saved_fields WHERE user_id=? AND category_id=?", (uid, cid))
    if not row: return None
    try: return json.loads(row['fields_json'])
    except Exception: return None

async def add_order_log(uid, name, price, curr, status, charge_id=None, fazer_order_id=None):
    async with connect() as db:
        try:
            await db.execute("INSERT INTO orders (user_id,item_name,price,currency,status,telegram_charge_id,fazer_order_id) VALUES (?,?,?,?,?,?,?)",
                             (uid, name, price, curr, status, charge_id, fazer_order_id))
            await db.commit(); return True
        except aiosqlite.IntegrityError:
            if charge_id:
                async with db.execute("SELECT 1 FROM orders WHERE telegram_charge_id=?", (charge_id,)) as c:
                    if await c.fetchone(): return True
            logging.error(f"IntegrityError, но запись не найдена: {charge_id}")
            return False
        except Exception as e:
            logging.error(f"Ошибка записи истории: {e}")
            return False

async def is_charge_processed(cid):
    return (await fetch_one("SELECT 1 FROM orders WHERE telegram_charge_id=?", (cid,))) is not None

async def is_charge_in_pending(cid):
    return (await fetch_one("SELECT 1 FROM pending_orders WHERE telegram_charge_id=?", (cid,))) is not None

async def save_item(tid, cid, oid, price, name, fjson=None):
    async with connect() as db:
        async with db.execute("SELECT id FROM items WHERE type_id=? AND cat_id=? AND offer_id=?", (tid, cid, oid)) as c:
            row = await c.fetchone()
        if row:
            await db.execute("UPDATE items SET price_usd=?, name=?, fields_json=? WHERE id=?", (price, name, fjson, row[0]))
            await db.commit(); return row[0]
        cur = await db.execute("INSERT INTO items (type_id,cat_id,offer_id,price_usd,name,fields_json) VALUES (?,?,?,?,?,?)",
                               (tid, cid, oid, price, name, fjson))
        await db.commit(); return cur.lastrowid

async def get_item(iid):
    return await fetch_one("SELECT * FROM items WHERE id=?", (iid,))

async def save_pending_order(invoice_id, user_id, chat_id, type_id, cat_id, offer_id, player_id, item_name, price_usd,
                             price_usdt, status='pending_payment', fazer_order_id=None, provider_order_id=None,
                             telegram_charge_id=None, paid_amount=0, paid_currency="USDT", fields_json=None, idempotency_key=None):
    async with connect() as db:
        try:
            await db.execute("""INSERT INTO pending_orders (invoice_id,user_id,chat_id,type_id,cat_id,offer_id,player_id,item_name,price_usd,price_usdt,status,fazer_order_id,provider_order_id,telegram_charge_id,paid_amount,paid_currency,fields_json,idempotency_key) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(invoice_id) DO UPDATE SET status=excluded.status,
                fazer_order_id=COALESCE(excluded.fazer_order_id,pending_orders.fazer_order_id),
                provider_order_id=COALESCE(excluded.provider_order_id,pending_orders.provider_order_id),
                telegram_charge_id=COALESCE(excluded.telegram_charge_id,pending_orders.telegram_charge_id),
                idempotency_key=COALESCE(excluded.idempotency_key,pending_orders.idempotency_key)""",
                (invoice_id, user_id, chat_id, type_id, cat_id, offer_id, player_id, item_name, price_usd, price_usdt, status,
                 fazer_order_id, provider_order_id, telegram_charge_id, paid_amount, paid_currency, fields_json, idempotency_key))
            await db.commit()
        except aiosqlite.IntegrityError as e:
            logging.warning(f"save_pending_order conflict ({invoice_id}, charge={telegram_charge_id}): {e}")

async def get_pending_order(iid):
    return await fetch_one("SELECT * FROM pending_orders WHERE invoice_id=?", (iid,))

async def update_pending_status(iid, status, fo_id=None, retry_count=None, next_retry_at=None, last_notified=None,
                                refund_status=None, delivery_attempts=None):
    q = "UPDATE pending_orders SET status=?"; p = [status]
    if fo_id is not None: q += ", fazer_order_id=?"; p.append(fo_id)
    if retry_count is not None: q += ", retry_count=?"; p.append(retry_count)
    if next_retry_at is not None: q += ", next_retry_at=?"; p.append(next_retry_at)
    if last_notified is not None: q += ", last_notified=?"; p.append(last_notified)
    if refund_status is not None: q += ", refund_status=?"; p.append(refund_status)
    if delivery_attempts is not None: q += ", delivery_attempts=?"; p.append(delivery_attempts)
    q += " WHERE invoice_id=?"; p.append(iid)
    await execute(q, tuple(p))

async def claim_pending_order(iid, fr, to):
    return (await execute("UPDATE pending_orders SET status=? WHERE invoice_id=? AND status=?", (to, iid, fr))) > 0

async def atomic_claim_for_delivery(iid):
    return (await execute(
        "UPDATE pending_orders SET status='delivering', delivery_attempts=COALESCE(delivery_attempts,0)+1 "
        "WHERE invoice_id=? AND status IN ('processing','pending_fazer','waiting_for_codes','fz_uncertain')", (iid,))) > 0

async def delete_pending_order(iid):
    await execute("DELETE FROM pending_orders WHERE invoice_id=?", (iid,))

async def register_charge_if_absent(pid, cid):
    try:
        return (await execute("UPDATE pending_orders SET telegram_charge_id=? WHERE invoice_id=? AND telegram_charge_id IS NULL", (cid, pid))) > 0
    except aiosqlite.IntegrityError:
        return False


# ====================== FAZERCARDS ======================
VALIDATE_SUPPORT = {}     # category_id -> fields (игры, где работает validate-id)
VALIDATE_STRICT = False   # True, если id из списка validate-id совпали с каталогом
VALIDATE_LAST = {}

async def sync_catalog():
    for gt, path in (("topups", "/topups"), ("giftcards", "/giftcards"), ("gamekeys", "/gamekeys")):
        nd = []; cursor = None; ok = True
        try:
            while True:
                p = {"limit": 250, "include_ui": "1"}
                if cursor: p["cursor"] = cursor
                async with http().get(BASE_URL + path, headers=HEADERS, params=p, timeout=tmo(30)) as r:
                    d = await _read_json(r)
                    if r.status != 200 or not isinstance(d, dict) or not d.get("ok"):
                        logging.error(f"sync {gt}: HTTP {r.status} {str(d)[:200]}"); ok = False; break
                    for it in d.get("items", []):
                        n = it.get("name"); cid = it.get("category_id") or it.get("game_id")
                        if not n or not cid: continue
                        nd.append((str(cid), n, gt, it.get("imageurl")))
                    m = d.get("meta", {})
                    if m.get("has_more") and m.get("next_cursor"): cursor = m["next_cursor"]
                    else: break
        except Exception as e:
            logging.error(f"sync {gt} err: {e}"); ok = False
        if ok and nd:
            async with connect() as db:
                # upsert, чтобы rowid не менялись (на них завязаны кнопки)
                await db.executemany(
                    "INSERT INTO games (category_id,name,type,image_url) VALUES (?,?,?,?) "
                    "ON CONFLICT(category_id,type) DO UPDATE SET name=excluded.name, image_url=excluded.image_url", nd)
                async with db.execute("SELECT category_id FROM games WHERE type=?", (gt,)) as cur:
                    old = {r[0] for r in await cur.fetchall()}
                gone = old - {x[0] for x in nd}
                if gone:
                    await db.executemany("DELETE FROM games WHERE category_id=? AND type=?", [(g, gt) for g in gone])
                await db.commit()
            print(f"✅ {gt}: {len(nd)}")
        elif ok:
            print(f"⚠️ {gt}: 0 items, старый каталог сохранён")
        else:
            print(f"⚠️ {gt}: сбой, старый каталог сохранён")

async def sync_validate_list():
    global VALIDATE_STRICT
    try:
        async with http().get(f"{BASE_URL}/topups/validate-id", headers=HEADERS, timeout=tmo(20)) as r:
            d = await _read_json(r)
            if r.status == 200 and isinstance(d, dict) and d.get("ok"):
                new = {str(it.get("category_id")): it.get("fields", []) for it in d.get("items", []) if it.get("category_id")}
                VALIDATE_SUPPORT.clear(); VALIDATE_SUPPORT.update(new)
                rows = await fetch_all("SELECT category_id FROM games WHERE type='topups'")
                matched = len({r_['category_id'] for r_ in rows} & set(new))
                VALIDATE_STRICT = matched > 0
                print(f"✅ validate-id: игр {len(new)}, совпало с каталогом {matched}"
                      + ("" if VALIDATE_STRICT else " (⚠️ id не совпадают с каталогом — проверка пробуется для всех)"))
                return True
    except Exception as e:
        logging.warning(f"validate list err: {e}")
    return False

async def validate_player_id(cid, fields):
    """status: ok / invalid / unsupported / unconfirmed / unavailable"""
    cid = str(cid)
    if VALIDATE_STRICT and cid not in VALIDATE_SUPPORT:
        return {"status": "unsupported"}
    try:
        async with http().post(f"{BASE_URL}/topups/validate-id", json={"category_id": cid, "fields": fields},
                               headers=HEADERS, timeout=tmo(15)) as r:
            d = await _read_json(r)
            err = d.get("error") if isinstance(d, dict) else None
            if r.status == 200 and isinstance(d, dict) and d.get("ok"):
                if d.get("valid") is True:
                    return {"status": "ok", "name": d.get("player_name"), "region": d.get("region")}
                return {"status": "invalid", "msg": err or _("ID не найден")}
            if r.status == 400:
                if cid in VALIDATE_SUPPORT:
                    return {"status": "invalid", "msg": err or _("Неверный формат данных")}
                return {"status": "unsupported"}
            if r.status == 422:
                return {"status": "unconfirmed", "msg": err or _("ID не удалось подтвердить")}
            logging.warning(f"validate-id HTTP {r.status}: {str(d)[:200]}")
            return {"status": "unavailable", "msg": f"HTTP {r.status}"}
    except Exception as e:
        return {"status": "unavailable", "msg": type(e).__name__}

def offers_request(tid, cid):
    if tid == "topups": return f"{BASE_URL}/topups/offers", {"category_id": cid}
    if tid == "giftcards": return f"{BASE_URL}/giftcards/cards", {"category_id": cid}
    if tid == "gamekeys": return f"{BASE_URL}/gamekeys/keys", {"game_id": cid}
    return None, None

def parse_offers(d):
    raw = d.get("offers") or d.get("keys") or d.get("cards") or []
    out = []
    for o in raw:
        if not isinstance(o, dict): continue
        oid = o.get("offer_id") or o.get("card_id") or o.get("key_id")
        name = o.get("name")
        try: price = Decimal(str(o.get("price_usd")))
        except Exception: continue
        if oid is None or not name or price <= 0: continue
        stock = o.get("stock")
        out.append({"id": str(oid), "name": name, "price": price,
                    "stock": _int(stock, 0) if stock is not None else None,
                    "minq": _int(o.get("min_order_quantity"), 1) or 1,
                    "maxq": _int(o.get("max_order_quantity"), 0)})
    return out

def sellable(o):
    if o["stock"] is not None and o["stock"] < 1: return False
    if o["minq"] > 1: return False      # бот продаёт строго по 1 шт.
    return True

async def check_item_availability(item):
    """Актуальная цена и наличие перед оплатой."""
    if item['type_id'] in SPECIAL_TYPES: return True, ""
    url, params = offers_request(item['type_id'], item['cat_id'])
    if not url: return False, "unknown type"
    try:
        async with http().get(url, params=params, headers=HEADERS, timeout=tmo(15)) as r:
            d = await _read_json(r)
            if r.status != 200 or not isinstance(d, dict) or not d.get("ok"):
                return False, f"API {r.status}"
            for o in parse_offers(d):
                if o["id"] == str(item['offer_id']):
                    if abs(o["price"] - Decimal(str(item['price_usd']))) > Decimal("0.01"):
                        return False, _("Цена изменилась. Откройте каталог заново.")
                    if not sellable(o): return False, _("Товар распродан")
                    return True, ""
            return False, _("Товар не найден у поставщика")
    except Exception as e:
        return False, _("Ошибка проверки: {0}").format(type(e).__name__)

async def fz_get(path, params=None, timeout=15):
    try:
        async with http().get(BASE_URL + path, headers=HEADERS, params=params, timeout=tmo(timeout)) as r:
            d = await _read_json(r)
            if r.status == 200 and isinstance(d, dict) and d.get("ok"): return d
            logging.warning(f"GET {path}: HTTP {r.status} {str(d)[:200]}")
    except Exception as e:
        logging.warning(f"GET {path}: {e}")
    return None

async def fz_post(path, payload, timeout=15):
    try:
        async with http().post(BASE_URL + path, json=payload, headers=HEADERS, timeout=tmo(timeout)) as r:
            return r.status, await _read_json(r)
    except Exception as e:
        logging.warning(f"POST {path}: {e}")
        return 0, None

async def get_fazer_balance():
    try:
        async with http().get(f"{BASE_URL}/balance", headers=HEADERS, timeout=tmo(10)) as r:
            d = await _read_json(r)
            if r.status == 200 and isinstance(d, dict) and d.get("ok"):
                return Decimal(str(d.get("balance")))
    except Exception as e:
        logging.warning(f"balance err: {e}")
    return None

async def check_supplier_balance(bot, price_usd: Decimal):
    bal = await get_fazer_balance()
    if bal is None:
        logging.warning("Баланс FazerCards не получен — проверка пропущена")
        return True, ""
    row = await fetch_one("SELECT COALESCE(SUM(price_usd),0) AS s FROM pending_orders WHERE status IN ('processing','fz_uncertain')")
    reserved = Decimal(str(row['s'] if row else 0))
    if bal < price_usd + reserved:
        await notify_admin(bot, f"💰 Не хватает баланса FazerCards: {bal} USD (нужно {price_usd + reserved}). Продажи приостановлены.",
                           key="nobalance", cooldown=1800)
        return False, _("Магазин временно не принимает заказы. Попробуйте позже.")
    return True, ""

async def supplier_health(bot):
    bal = await get_fazer_balance()
    if bal is not None and bal < LOW_BALANCE_USD:
        await notify_admin(bot, f"💰 Низкий баланс FazerCards: {bal} USD", key="lowbal", cooldown=6 * 3600)
    try:
        async with http().get(f"{BASE_URL}/subscription", headers=HEADERS, timeout=tmo(10)) as r:
            d = await _read_json(r)
            if r.status == 403:
                await notify_admin(bot, f"🚨 Подписка FazerCards неактивна: {str(d)[:300]}", key="subinactive", cooldown=6 * 3600)
            elif r.status == 200 and isinstance(d, dict):
                if not d.get("subscriptionActive"):
                    await notify_admin(bot, "🚨 Подписка FazerCards неактивна!", key="subinactive", cooldown=6 * 3600)
                else:
                    try:
                        exp = datetime.fromisoformat(str(d.get("planExpiresAt")).replace("Z", "+00:00"))
                        if exp.tzinfo is None: exp = exp.replace(tzinfo=timezone.utc)
                        left = (exp - now_utc()).total_seconds() / 86400
                        if left <= 3:
                            await notify_admin(bot, f"⏰ Подписка FazerCards истекает через {left:.1f} дн. "
                                                    f"(автопродление: {d.get('planAutoRenew')}). Держите баланс.",
                                               key="subsoon", cooldown=12 * 3600)
                    except Exception:
                        pass
    except Exception as e:
        logging.warning(f"subscription check err: {e}")

async def send_fazercards_order(tid, cid, oid, pid, idem, fields=None):
    h = HEADERS.copy()
    if idem: h["Idempotency-Key"] = idem
    fields = fields or {"player_id": pid}
    if tid == "topups": url = f"{BASE_URL}/topups/order"; p = {"category_id": cid, "offer_id": oid, "fields": fields}
    elif tid == "giftcards": url = f"{BASE_URL}/giftcards/order"; p = {"category_id": cid, "card_id": oid, "quantity": 1}
    elif tid == "gamekeys": url = f"{BASE_URL}/gamekeys/order"; p = {"game_id": cid, "key_id": oid, "quantity": 1}
    elif tid == "tg_stars": url = f"{BASE_URL}/telegram/stars/buy"; p = {"telegram_username": fields.get("telegram_username"), "quantity": _int(oid)}
    elif tid == "tg_premium": url = f"{BASE_URL}/telegram/premium/buy"; p = {"telegram_username": fields.get("telegram_username"), "months": _int(oid)}
    elif tid == "steam_topup": url = f"{BASE_URL}/steam-topup/order"; p = {"steamLogin": fields.get("steamLogin"), "currency": "USD", "amount": str(fields.get("amount"))}
    else: return {"status": "error", "msg": "unknown type"}
    try:
        async with http().post(url, json=p, headers=h, timeout=tmo(25)) as r:
            d = await _read_json(r)
            err = str(d.get("error", "")) if isinstance(d, dict) else ""
            code = str(d.get("code", "")) if isinstance(d, dict) else ""
            desc = f"HTTP {r.status} {code} {err}".strip()
            # 408/409/429/5xx — исход неизвестен, повтор с тем же Idempotency-Key безопасен
            if r.status in (408, 409, 429) or r.status >= 500:
                return {"status": "uncertain", "msg": desc}
            if r.status >= 400:
                return {"status": "error", "msg": desc}
            if not isinstance(d, dict):
                return {"status": "uncertain", "msg": _("HTTP {0} невалидный JSON").format(r.status)}
            if d.get("ok"): return {"status": "success", "data": d.get("order", {}) or {}}
            return {"status": "error", "msg": f"{desc} {str(d)[:200]}"}
    except asyncio.TimeoutError:
        return {"status": "uncertain", "msg": "timeout"}
    except Exception as e:
        return {"status": "uncertain", "msg": f"{type(e).__name__}: {e}"}

def extract_codes(od, tid):
    if tid not in ("giftcards", "gamekeys") or not isinstance(od, dict): return []
    codes = od.get("cards")
    if not isinstance(codes, list): return []
    result = []
    for x in codes:
        if isinstance(x, str) and x.strip(): result.append(x.strip())
        elif isinstance(x, dict):
            c = x.get("code") or x.get("key")
            if c and str(c).strip(): result.append(str(c).strip())
    return result


# ====================== OXAPAY ======================
async def create_oxapay_invoice(amount, oid, desc):
    try:
        async with http().post("https://api.oxapay.com/v1/payment/invoice", json={
            "amount": round(float(amount), 2), "currency": "USD", "to_currency": "USDT",
            "lifetime": 15, "fee_paid_by_payer": 1, "under_paid_coverage": float(UNDERPAID_COVERAGE),
            "order_id": oid, "description": desc[:100]
        }, headers={"merchant_api_key": OXAPAY_MERCHANT_KEY, "Content-Type": "application/json"}, timeout=tmo(20)) as r:
            body = await _read_json(r)
            d = body.get("data") if isinstance(body, dict) else None
            if r.status == 200 and isinstance(d, dict) and d.get("track_id") and d.get("payment_url"):
                return {"status": "success", "data": d}
            return {"status": "error", "msg": f"HTTP {r.status}: {str(body)[:200]}"}
    except asyncio.TimeoutError:
        return {"status": "uncertain", "msg": "timeout"}
    except Exception as e:
        return {"status": "uncertain", "msg": f"{type(e).__name__}: {e}"}

async def get_oxapay_invoice_status(track):
    try:
        async with http().get(f"https://api.oxapay.com/v1/payment/{track}",
                              headers={"merchant_api_key": OXAPAY_MERCHANT_KEY}, timeout=tmo(15)) as r:
            if r.status != 200: return None
            d = await _read_json(r)
            if isinstance(d, dict) and d.get("status") == 200 and isinstance(d.get("data"), dict): return d["data"]
    except Exception as e:
        logging.warning(f"oxapay get err: {e}")
    return None

async def find_oxapay_invoice_by_order_id(order_id):
    try:
        async with http().post("https://api.oxapay.com/merchants/list",
                               json={"merchant": OXAPAY_MERCHANT_KEY, "orderId": order_id, "size": 1}, timeout=tmo(15)) as r:
            if r.status != 200: return None
            d = await _read_json(r)
            if isinstance(d, dict) and d.get("result") == 100 and isinstance(d.get("data"), list) and d["data"]:
                return d["data"][0]
    except Exception as e:
        logging.warning(f"oxapay find err: {e}")
    return None

def confirmed_usdt_amount(inv):
    total = Decimal("0"); txs = inv.get("txs")
    if not isinstance(txs, list): return total
    for tx in txs:
        if not isinstance(tx, dict) or str(tx.get("status", "")).lower() != "confirmed": continue
        conv = tx.get("auto_convert")
        try:
            if isinstance(conv, dict) and conv.get("processed") is True and str(conv.get("currency", "")).upper() == "USDT":
                amt = Decimal(str(conv.get("amount", "0")))
            elif str(tx.get("currency", "")).upper() == "USDT":
                amt = Decimal(str(tx.get("amount", "0")))
            else: continue
            if amt.is_finite() and amt > 0: total += amt
        except Exception:
            continue
    return total

def verify_oxapay(o, inv):
    exp_oid = str(o["provider_order_id"] or "").strip(); ret_oid = str(inv.get("order_id") or "").strip()
    if not exp_oid or ret_oid != exp_oid: return "order_mismatch"
    ap = confirmed_usdt_amount(inv); ea = Decimal(str(o['price_usdt']))
    min_ok = ea * (Decimal("1") - UNDERPAID_COVERAGE / Decimal("100"))
    return "ok" if ap >= min_ok else "underpaid"


# ====================== ВОЗВРАТ STARS ======================
async def refund_stars_idempotent(bot, o) -> str:
    """no_charge / done / pending / failed"""
    use_user(o['user_id'])
    oid = o['invoice_id']; cid = o['telegram_charge_id']
    if not cid:
        await execute("UPDATE pending_orders SET refund_status='no_charge' WHERE invoice_id=?", (oid,))
        return "no_charge"
    if o['refund_status'] == 'done':
        return "done"
    async with connect() as db:
        cur = await db.execute("UPDATE pending_orders SET refund_status='pending' WHERE invoice_id=? "
                               "AND (refund_status IN ('none','failed') OR refund_status IS NULL)", (oid,))
        await db.commit()
        if cur.rowcount == 0:
            async with db.execute("SELECT refund_status FROM pending_orders WHERE invoice_id=?", (oid,)) as c:
                row = await c.fetchone()
            return "pending" if row and row[0] == 'pending' else "done"
    try:
        await bot.refund_star_payment(user_id=o['user_id'], telegram_payment_charge_id=cid)
        await update_pending_status(oid, 'refunded', refund_status='done')
        try: await bot.send_message(o['chat_id'], _("⚠️ Заказ отменён. Stars возвращены."))
        except Exception: pass
        return "done"
    except Exception as e:
        logging.error(f"Ошибка возврата Stars {oid}: {e}")
        first = o['refund_status'] != 'failed'
        await update_pending_status(oid, o['status'] or 'manual_check', refund_status='failed', next_retry_at=in_minutes(30))
        if first:
            await notify_admin(bot, f"🚨 Ошибка возврата Stars для {oid}: {e}\nБот повторит попытку через 30 мин. Вручную: /refund {oid}")
        return "failed"

async def fail_order(bot, o, reason):
    """Заказ не выполнен: Stars возвращаем автоматически, крипту — вручную."""
    use_user(o['user_id'])
    oid = o['invoice_id']
    if o['telegram_charge_id']:
        r = await refund_stars_idempotent(bot, o)
        await notify_admin(bot, f"❌ Заказ {oid} не выполнен: {reason}\nВозврат Stars: {r}")
        if r in ("failed", "pending"):
            try: await bot.send_message(o['chat_id'], _("⚠️ Заказ не выполнен, возврат оформляется. Поддержка: @{0}").format(SUPPORT_USERNAME))
            except Exception: pass
    else:
        await update_pending_status(oid, 'manual_check')
        await notify_admin(bot, f"❌ Заказ {oid} (крипто) не выполнен: {reason}\nНужен ручной возврат USDT. user={o['user_id']}")
        try: await bot.send_message(o['chat_id'], _("⚠️ Не удалось выполнить заказ. Мы свяжемся с вами для возврата средств. Поддержка: @{0}").format(SUPPORT_USERNAME))
        except Exception: pass


# ====================== FSM / КЛАВИАТУРЫ ======================
class BuyStates(StatesGroup):
    waiting_for_id = State()
    waiting_for_search = State()
    waiting_for_target = State()

def support_btn():
    return InlineKeyboardButton(text=_("🆘 Поддержка"), url=f"https://t.me/{SUPPORT_USERNAME}")

def home_btn():
    return InlineKeyboardButton(text=_("🏠 Меню"), callback_data="main_menu")

def sections_rows(kb):
    kb.row(InlineKeyboardButton(text=_("🎮 Пополнение игр"), callback_data="catalog_topups"),
           InlineKeyboardButton(text=_("🎁 Гифт-карты"), callback_data="catalog_giftcards"))
    kb.row(InlineKeyboardButton(text=_("🔑 Ключи игр"), callback_data="catalog_gamekeys"),
           InlineKeyboardButton(text="🟦 Steam", callback_data="steam_menu"))
    kb.row(InlineKeyboardButton(text=_("⭐ Telegram Stars и Premium"), callback_data="tg_menu"))
    kb.row(InlineKeyboardButton(text=_("🔍 Поиск по каталогу"), callback_data="search_game"))

def main_menu_kb():
    kb = InlineKeyboardBuilder()
    sections_rows(kb)
    kb.row(InlineKeyboardButton(text=_("👤 Профиль"), callback_data="profile"),
           InlineKeyboardButton(text=_("📜 История"), callback_data="history:0"))
    kb.row(InlineKeyboardButton(text=_("ℹ️ О нас"), callback_data="about_us"), support_btn())
    return kb.as_markup()

def catalog_type_kb():
    kb = InlineKeyboardBuilder()
    sections_rows(kb)
    kb.row(home_btn())
    return kb.as_markup()

def cancel_kb(b="catalog"):
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data=b), home_btn())
    kb.row(support_btn())
    return kb.as_markup()

def main_reply_kb():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text=_("🛒 Каталог товаров"))],
        [KeyboardButton(text=_("ℹ️ О нас")), KeyboardButton(text=_("🆘 Поддержка"))],
        [KeyboardButton(text=_("👤 Мой профиль")), KeyboardButton(text=_("📜 История"))],
    ], resize_keyboard=True)

def start_links_kb():
    kb = InlineKeyboardBuilder()
    if REVIEWS_URL: kb.button(text=_("✅ Наши отзывы"), url=REVIEWS_URL)
    if CHAT_URL: kb.button(text=_("💬 Наш чат"), url=CHAT_URL)
    kb.button(text=_("🆘 Поддержка"), url=f"https://t.me/{SUPPORT_USERNAME}")
    kb.adjust(2)
    return kb.as_markup()

def about_kb():
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_("🛒 Перейти в каталог"), callback_data="catalog"))
    kb.row(home_btn())
    return kb.as_markup()

def start_text():
    return (
    _("👋 <b>Привеет, {name}!</b> 🫶\n\n🚀 Этот бот создан, чтобы ты мог быстро, безопасно и удобно купить дешёвый донат для своих любимых игр!\n\n❓ <b>Почему выбирают нас?</b>\n• ⚡️ Быстрая автоматическая выдача товара 24/7\n• 💰 Дешевле, чем в игре\n• ✅ Безопасно — оплата через Telegram Stars и USDT\n• 🙋 Поддержка 24/7 — если что-то пошло не так, мы обязательно поможем\n\n🎮 Игры · 🎁 Гифт-карты · 🔑 Ключи · 🟦 Steam · ⭐ Telegram Stars и Premium\n\n🎮 <b>Играй с нами, играй с выгодой!</b>\nОстались вопросы? Пиши в поддержку — мы на связи!\n\nДля покупок используй клавиатуру внизу 👇")
)

def about_text():
    return (
    _("ℹ️ <b>О нашем магазине</b>\n\n🚀 Мы продаём игровую валюту, гифт-карты, ключи для игр, пополнение Steam, Telegram Stars и Premium.\n\n<b>Почему выбирают нас:</b>\n• ⚡️ Моментальная автоматическая выдача 24/7\n• 💎 Цены ниже, чем в официальных магазинах\n• 🛡 Безопасная оплата: Telegram Stars и криптовалюта USDT\n• 🙋 Поддержка 24/7 — всегда поможем, если что-то пошло не так\n\n🎮 <b>Играй с нами, играй с выгодой!</b>")
)

GAME_EMOJI = [
    ("pubg", "🔫"), ("brawl", "🌟"), ("clash of clans", "🏰"), ("clash royale", "👑"),
    ("clash", "⚔️"), ("genshin", "🌸"), ("free fire", "🔥"), ("mobile legends", "🛡"),
    ("roblox", "🟥"), ("fortnite", "🎯"), ("standoff", "💥"), ("arena breakout", "🎖"),
    ("delta force", "🪖"), ("blood strike", "🩸"), ("call of duty", "🎖️"),
    ("minecraft", "⛏️"), ("steam", "🚂"), ("google play", "▶️"), ("google", "▶️"),
    ("app store", "🍎"), ("itunes", "🍎"), ("netflix", "🎬"), ("youtube", "📺"),
    ("playstation", "🎮"), ("psn", "🎮"), ("xbox", "🟩"), ("amazon", "📦"),
    ("spotify", "🎧"), ("tiktok", "🎵"), ("tik tok", "🎵"), ("binance", "💰"),
    ("razer", "🐍"), ("nintendo", "🕹️"), ("ubisoft", "🎭"), ("rockstar", "⭐"),
    ("epic", "🌪️"), ("diamond", "💎"), ("oxide", "☢️"),
    ("undawn", "🌅"), ("league", "🧙"), ("crossout", "🚗"), ("cats", "🐱"),
]

def game_emoji(name, gt="topups"):
    n = name.lower()
    for k, e in GAME_EMOJI:
        if k in n:
            return e
    return {"topups": "🎮", "giftcards": "🎁", "gamekeys": "🔑"}.get(gt, "🎮")

def payment_kb(ps, pu):
    kb = InlineKeyboardBuilder()
    kb.button(text=_("Оплатить {0} ⭐ (Stars)").format(ps), callback_data="pay_stars")
    kb.button(text=_("Оплатить {0:.2f} USDT").format(pu), callback_data="pay_crypto")
    kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data="catalog"))
    kb.row(support_btn())
    kb.adjust(1)
    return kb.as_markup()

def choose_id_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text=_("✅ Использовать сохранённые"), callback_data="use_saved")
    kb.button(text=_("✏️ Ввести новые"), callback_data="enter_new")
    kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data="catalog"))
    kb.row(support_btn())
    return kb.as_markup()


# ====================== СТАРТ И АДМИН-КОМАНДЫ (выше FSM-хендлеров!) ======================
def is_admin(msg):
    return msg.from_user and msg.from_user.id == ADMIN_ID

@router.message(CommandStart())
async def cmd_start(msg: Message, state: FSMContext):
    await state.clear()
    await execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (msg.from_user.id,))
    await msg.answer(start_text().format(name=esc(msg.from_user.first_name or _("друг"))), reply_markup=main_reply_kb())
    await msg.answer(_("🔗 <b>Мы в Telegram:</b>"), reply_markup=start_links_kb())

@router.message(Command("admin"))
async def admin_panel(msg: Message):
    if not is_admin(msg): return
    u = (await fetch_one("SELECT COUNT(*) AS n FROM users"))['n']
    g = (await fetch_one("SELECT COUNT(*) AS n FROM games"))['n']
    rows = await fetch_all("SELECT status, COUNT(*) AS n FROM pending_orders GROUP BY status")
    st = "\n".join(f"  {r['status']}: {r['n']}" for r in rows) or "  пусто"
    bal = await get_fazer_balance()
    await msg.answer(f"👑 <b>Админ</b>\n👥 {u} | 🎮 {g}\n💰 Баланс FazerCards: {bal}\n⏳ Заказы:\n{st}\n\n"
                     "/manual_check — требуют внимания\n/order_details &lt;id&gt;\n/send_code &lt;id&gt; &lt;код&gt;\n"
                     "/resend &lt;id&gt; — повторно отправить сохранённые коды\n/refund &lt;id&gt; — вернуть Stars\n/balance")

@router.message(Command("balance"))
async def admin_balance(msg: Message):
    if not is_admin(msg): return
    await msg.answer(f"💰 Баланс FazerCards: {await get_fazer_balance()} USD")

@router.message(Command("manual_check"))
async def list_manual_check(msg: Message):
    if not is_admin(msg): return
    rows = await fetch_all("SELECT invoice_id, item_name, user_id, status FROM pending_orders "
                           "WHERE status IN ('manual_check','delivery_failed','history_error') LIMIT 20")
    if not rows: await msg.answer("Пусто."); return
    t = "🔧 <b>Требуют внимания</b>\n\n" + "\n".join(
        f"<code>{esc(r['invoice_id'])}</code> | {esc(r['status'])} | {esc(r['item_name'] or '')} | user {r['user_id']}" for r in rows)
    await msg.answer(t)

@router.message(Command("order_details"))
async def order_details(msg: Message):
    if not is_admin(msg): return
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2: await msg.answer("Использование: /order_details &lt;invoice_id&gt;"); return
    o = await get_pending_order(parts[1].strip())
    if not o: await msg.answer("Не найден."); return
    t = (f"<code>{esc(o['invoice_id'])}</code>\nStatus: {esc(str(o['status']))}\nItem: {esc(o['item_name'] or '')}\nUser: {o['user_id']}\n"
         f"FZ: {esc(str(o['fazer_order_id']))}\nCharge: {esc(str(o['telegram_charge_id']))}\nRefund: {o['refund_status']}\n"
         f"Retries: {o['retry_count']}\nAttempts: {o['delivery_attempts']}\nКоды сохранены: {'да' if o['codes_json'] else 'нет'}\n"
         f"Создан: {o['created_at']}")
    await msg.answer(t)

@router.message(Command("send_code"))
async def admin_send_code(msg: Message):
    if not is_admin(msg): return
    parts = (msg.text or "").split(maxsplit=2)
    if len(parts) < 3: await msg.answer("Использование: /send_code &lt;invoice_id&gt; &lt;код&gt;"); return
    oid, code = parts[1], parts[2]
    o = await get_pending_order(oid)
    if not o: await msg.answer("Заказ не найден."); return
    if o['status'] not in ('manual_check', 'delivery_failed', 'waiting_for_codes', 'history_error', 'fz_uncertain', 'processing'):
        await msg.answer(f"Заказ в статусе {o['status']} — ручная выдача не разрешена."); return
    cid = o['telegram_charge_id'] or oid
    if await is_charge_processed(cid):
        await msg.answer("Заказ уже выдан ранее."); await delete_pending_order(oid); return
    try:
        await msg.bot.send_message(o['chat_id'], f"🎁 Ваш товар:\n<code>{esc(code)}</code>", reply_markup=main_menu_kb())
    except Exception as e:
        await msg.answer(f"Ошибка отправки: {e}. Заказ сохранён, статус не изменён."); return
    ok = await add_order_log(o['user_id'], o['item_name'], o['paid_amount'] or o['price_usd'], o['paid_currency'] or "USDT",
                             "success", charge_id=cid, fazer_order_id=o['fazer_order_id'])
    if ok:
        await delete_pending_order(oid); await msg.answer("Код отправлен, история записана, заказ завершён.")
    else:
        await update_pending_status(oid, 'history_error'); await msg.answer("⚠️ Код отправлен, но история не записана (history_error).")

@router.message(Command("resend"))
async def admin_resend(msg: Message):
    if not is_admin(msg): return
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2: await msg.answer("Использование: /resend &lt;invoice_id&gt;"); return
    o = await get_pending_order(parts[1].strip())
    if not o: await msg.answer("Не найден."); return
    if o['status'] not in ('manual_check', 'delivery_failed', 'history_error', 'waiting_for_codes', 'fz_uncertain'):
        await msg.answer(f"Статус {o['status']} — нельзя."); return
    if not o['codes_json'] and o['type_id'] != 'topups':
        await msg.answer("Сохранённых кодов нет. Используйте /send_code."); return
    codes = json.loads(o['codes_json']) if o['codes_json'] else []
    ok = await finalize_delivery(msg.bot, o['invoice_id'], o['fazer_order_id'], codes)
    await msg.answer("✅ Отправлено и завершено." if ok else "⚠️ Не удалось (см. статус /order_details).")

@router.message(Command("refund"))
async def admin_refund(msg: Message):
    if not is_admin(msg): return
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2: await msg.answer("Использование: /refund &lt;invoice_id&gt;"); return
    o = await get_pending_order(parts[1].strip())
    if not o: await msg.answer("Не найден."); return
    if o['status'] not in ('manual_check', 'delivery_failed', 'fz_uncertain', 'waiting_for_codes', 'history_error'):
        await msg.answer(f"Статус {o['status']} — возврат запрещён (заказ может исполняться)."); return
    r = await refund_stars_idempotent(msg.bot, o)
    await msg.answer(f"Результат возврата: {r}")

@router.errors()
async def on_error(event: ErrorEvent, bot: Bot):
    exc = event.exception
    if isinstance(exc, TelegramBadRequest) and "message is not modified" in str(exc):
        return True
    logging.error("Handler error", exc_info=exc)
    await notify_admin(bot, f"Handler error: {type(exc).__name__}: {exc}", key=f"err:{type(exc).__name__}", cooldown=300)
    try:
        upd = event.update
        if upd.callback_query: await upd.callback_query.answer("⚠️ Произошла ошибка, попробуйте ещё раз.", show_alert=True)
        elif upd.message: await upd.message.answer("⚠️ Произошла ошибка, попробуйте ещё раз.")
    except Exception:
        pass
    return True


# ====================== НИЖНЕЕ МЕНЮ (reply-клавиатура) ======================
# Зарегистрировано ВЫШЕ FSM-хендлеров: кнопки работают даже посреди ввода ID.
async def build_profile(uid):
    rows = await fetch_all(
        "SELECT s.category_id, s.fields_json, (SELECT name FROM games g WHERE g.category_id=s.category_id AND g.type='topups' LIMIT 1) AS gname "
        "FROM saved_fields s WHERE s.user_id=? LIMIT 10", (uid,))
    t = _("👤 <b>Профиль</b>\n🆔 <code>{0}</code>\n\n🎮 <b>Сохранённые ID:</b>\n").format(uid)
    if rows:
        for r in rows:
            try: vals = ", ".join(str(v) for v in json.loads(r['fields_json']).values())
            except Exception: vals = "?"
            t += f"• {esc(r['gname'] or r['category_id'])}: <code>{esc(vals)}</code>\n"
    else:
        t += _("<i>нет</i>")
    return t

async def build_history(uid, page):
    lim = 10; off = page * lim
    tot = (await fetch_one("SELECT COUNT(*) AS n FROM orders WHERE user_id=?", (uid,)))['n']
    ords = await fetch_all("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT ? OFFSET ?", (uid, lim, off))
    if not ords and page == 0:
        kb = InlineKeyboardBuilder().row(home_btn()).as_markup()
        return _("📜 <b>История</b>\n\nПока нет покупок."), kb
    t = _("📜 <b>История</b>\n\n")
    for o in ords:
        ps = f"⭐ {o['price']:.0f} Stars" if o['currency'] == "XTR" else f"💰 {o['price']:.2f} USDT"
        t += f"<b>{esc(o['item_name'])}</b>\n{ps}\n📅 {o['date']}\n\n"
    kb = InlineKeyboardBuilder()
    if page > 0: kb.button(text="⬅️", callback_data=f"history:{page-1}")
    if off + lim < tot: kb.button(text="➡️", callback_data=f"history:{page+1}")
    kb.row(InlineKeyboardButton(text=_("⬅️ В меню"), callback_data="main_menu"))
    return t, kb.as_markup()

@router.message(F.text.in_(variants("🛒 Каталог товаров")))
async def menu_catalog(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer(_("🛍 <b>Выберите раздел</b> 👇"), reply_markup=catalog_type_kb())

@router.message(F.text.in_(variants("ℹ️ О нас")))
async def menu_about(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer(about_text(), reply_markup=about_kb())

@router.message(F.text.in_(variants("🆘 Поддержка")))
async def menu_support(msg: Message, state: FSMContext):
    await state.clear()
    kb = InlineKeyboardBuilder(); kb.row(support_btn())
    await msg.answer(_("🆘 <b>Поддержка</b>\n\nЕсли возник вопрос или проблема с заказом, напишите нам:\n👉 @{0}\n\nМы на связи и обязательно поможем!").format(SUPPORT_USERNAME), reply_markup=kb.as_markup())

@router.message(F.text.in_(variants("👤 Мой профиль")))
async def menu_profile(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer(await build_profile(msg.from_user.id))

@router.message(F.text.in_(variants("📜 История")))
async def menu_history(msg: Message, state: FSMContext):
    await state.clear()
    t, kb = await build_history(msg.from_user.id, 0)
    await msg.answer(t, reply_markup=kb)


# ====================== МЕНЮ / ПРОФИЛЬ / ИСТОРИЯ ======================
@router.callback_query(F.data == "main_menu")
async def back_main(c: CallbackQuery, state: FSMContext):
    await c.answer(); await state.clear()
    try: await c.message.delete()
    except TelegramBadRequest: pass
    await c.message.answer(_("🏠 <b>Главное меню</b>\nВыберите раздел 👇"), reply_markup=main_menu_kb())

@router.callback_query(F.data == "about_us")
async def show_about(c: CallbackQuery):
    await c.answer()
    await safe_edit(c.message, about_text(), about_kb())

@router.callback_query(F.data == "profile")
async def show_profile(c: CallbackQuery):
    await c.answer()
    kb = InlineKeyboardBuilder().row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data="main_menu")).as_markup()
    await safe_edit(c.message, await build_profile(c.from_user.id), kb)

@router.callback_query(F.data.startswith("history:"))
async def show_history(c: CallbackQuery):
    await c.answer()
    t, kb = await build_history(c.from_user.id, int(c.data.split(":")[1]))
    await safe_edit(c.message, t, kb)


# ====================== КАТАЛОГ ======================
@router.callback_query(F.data == "catalog")
async def show_catalog(c: CallbackQuery, state: FSMContext):
    await c.answer(); await state.clear()
    await safe_edit(c.message, _("🛍 <b>Выберите раздел</b> 👇"), catalog_type_kb())

IMG_CACHE = {}   # url -> (bytes|None, ts)

def image_full_url(iu):
    if iu.startswith("http"): return iu
    if iu.startswith("/"): return MEDIA_ROOT + iu
    return f"{MEDIA_ROOT}/api/v2/media/game-key-covers/{iu}"

async def fetch_image(iu):
    url = image_full_url(iu)
    hit = IMG_CACHE.get(url)
    if hit and (hit[0] is not None or time.time() - hit[1] < 600):
        return hit[0]
    data = None
    try:
        h = HEADERS if url.startswith(MEDIA_ROOT) else None
        async with http().get(url, headers=h, timeout=tmo(15)) as r:
            if r.status == 200:
                b = await r.read()
                if 0 < len(b) <= 5_000_000: data = b
            else:
                logging.warning(f"image {url}: HTTP {r.status}")
    except Exception as e:
        logging.warning(f"image {url}: {e}")
    IMG_CACHE[url] = (data, time.time())
    return data

TYPE_ICON = {"topups": "🎮", "giftcards": "🎁", "gamekeys": "🔑"}
TYPE_TITLES = {"topups": _("🎮 <b>Пополнение игр</b>"), "giftcards": _("🎁 <b>Гифт-карты</b>"), "gamekeys": _("🔑 <b>Ключи игр</b>")}
PRIORITY = {
    "topups": ["pubg", "arena breakout", "genshin", "oxide", "call of duty", "free fire", "brawl stars", "clash of clans", "mobile legends", "cats", "crossout", "undawn", "league of legend"],
    "giftcards": ["roblox", "google", "app store", "netflix", "binance", "steam", "amazon", "tik tok", "ozon", "spotify", "playstation", "neteasepay", "nintendo", "razer", "imo", "tinder", "twitch", "xbox"],
    "gamekeys": ["steam", "epic", "xbox", "playstation", "gog", "minecraft", "roblox", "electronic arts", "ubisoft", "rockstar"],
}

async def show_games_with_photos(c: CallbackQuery, gt):
    gl = [dict(g) for g in await fetch_all("SELECT rowid, category_id, name, image_url, type FROM games WHERE type=?", (gt,))]
    sg = []; seen = set()
    for p in PRIORITY[gt]:
        for g in gl:
            if p in g['name'].lower():
                b = base_name(g['name']).lower()
                if b not in seen: seen.add(b); sg.append(g); break
    for g in gl:
        b = base_name(g['name']).lower()
        if b not in seen: seen.add(b); sg.append(g)
    pg = sg[:5]; eg = sg[5:30]
    try: await c.message.delete()
    except TelegramBadRequest: pass
    if not pg:
        await c.message.answer(_("Нет товаров."), reply_markup=cancel_kb("catalog")); return
    await c.message.answer(TYPE_TITLES[gt])
    pics = [(g, g['image_url']) for g in pg if g['image_url']]
    if pics:
        datas = await asyncio.gather(*[fetch_image(u) for _, u in pics])
        media = [InputMediaPhoto(media=BufferedInputFile(d, filename=f"{i}.jpg"), caption=base_name(g['name']))
                 for i, ((g, _), d) in enumerate(zip(pics, datas)) if d]
        try:
            if len(media) >= 2: await c.message.answer_media_group(media=media)
            elif len(media) == 1: await c.message.answer_photo(photo=media[0].media, caption=media[0].caption)
        except Exception as e:
            logging.error(f"photo err: {e}")
    kb = InlineKeyboardBuilder()
    for g in pg: kb.button(text=f"{game_emoji(g['name'], g['type'])} {base_name(g['name'])}"[:60], callback_data=f"grp:{g['type']}:{g['rowid']}")
    for g in eg: kb.button(text=f"{game_emoji(g['name'], g['type'])} {base_name(g['name'])}"[:60], callback_data=f"grp:{g['type']}:{g['rowid']}")
    kb.adjust(*([1] * len(pg) + [2] * ((len(eg) + 1) // 2)))
    kb.row(InlineKeyboardButton(text=_("🔍 Поиск"), callback_data="search_game"))
    kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data="catalog"))
    await c.message.answer(_("Выберите игру 👆"), reply_markup=kb.as_markup())

@router.callback_query(F.data.in_({"catalog_topups", "catalog_giftcards", "catalog_gamekeys"}))
async def catalog_by_type(c: CallbackQuery):
    await c.answer()
    await show_games_with_photos(c, c.data.split("_", 1)[1])

@router.callback_query(F.data == "search_game")
async def ask_search(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await safe_edit(c.message, _("🔍 <b>Поиск</b>\nВведите название игры или сервиса, например: <i>pubg</i>, <i>steam</i>, <i>roblox</i>"), cancel_kb("catalog"))
    await state.set_state(BuyStates.waiting_for_search)

@router.message(BuyStates.waiting_for_search)
async def process_search(msg: Message, state: FSMContext):
    q = (msg.text or "").strip()
    if not q or q.startswith("/"): await msg.answer(_("Введите название игры текстом.")); return
    gs = await fetch_all("SELECT rowid, name, type FROM games WHERE name LIKE ? ESCAPE '\\' LIMIT 20", (f"%{like_escape(q)}%",))
    if not gs: await msg.answer(_("Не найдено."), reply_markup=cancel_kb("catalog")); return
    kb = InlineKeyboardBuilder()
    for g in gs: kb.button(text=f"{game_emoji(g['name'], g['type'])} {g['name']}"[:60], callback_data=f"grp:{g['type']}:{g['rowid']}")
    kb.adjust(1); kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data="catalog"))
    await msg.answer(_("Результаты 👇"), reply_markup=kb.as_markup()); await state.clear()

async def render_offers(msg, tid, rid, page=0):
    game = await fetch_one("SELECT category_id, name FROM games WHERE rowid=? AND type=?", (int(rid), tid))
    if not game:
        await msg.answer(_("Не найдено."), reply_markup=cancel_kb("catalog")); return
    cid = game['category_id']
    url, params = offers_request(tid, cid)
    back_cb = {"topups": "catalog_topups", "giftcards": "catalog_giftcards", "gamekeys": "catalog_gamekeys"}[tid]
    try:
        async with http().get(url, params=params, headers=HEADERS, timeout=tmo(15)) as r:
            d = await _read_json(r)
            status = r.status
    except Exception as e:
        logging.error(f"offers err: {e}")
        await safe_edit(msg, _("⚠️ Ошибка загрузки. Попробуйте позже."), cancel_kb(back_cb)); return
    if status != 200 or not isinstance(d, dict) or not d.get("ok"):
        logging.error(f"offers HTTP {status}: {str(d)[:200]}")
        await safe_edit(msg, _("⚠️ Ошибка загрузки: {0}").format(esc(str(d.get('error', status)) if isinstance(d, dict) else status)), cancel_kb(back_cb)); return
    offers = [o for o in parse_offers(d) if sellable(o)]
    if not offers:
        await safe_edit(msg, _("Нет товаров в наличии."), cancel_kb(back_cb)); return
    rf = d.get("fields") or []
    fjs = json.dumps(rf) if rf else None
    suffix = ""; header = f"<b>{esc(base_name(game['name']))}</b>\n"
    if tid == "gamekeys":
        bits = [str(x) for x in (d.get("platform"), d.get("region")) if x]
        if bits: suffix = " [" + " · ".join(bits) + "]"; header += f"🖥 {esc(' · '.join(bits))}\n"
        if d.get("region_restriction"): header += _("⚠️ Есть ограничения по странам активации.\n")
    pages = (len(offers) + PER_PAGE - 1) // PER_PAGE
    page = max(0, min(page, pages - 1))
    kb = InlineKeyboardBuilder()
    for o in offers[page * PER_PAGE:(page + 1) * PER_PAGE]:
        rid_item = await save_item(tid, cid, o["id"], float(o["price"]), o["name"] + suffix, fjs)
        kb.button(text=f"💎 {o['name'][:38]} — {calc_usdt(o['price']):.2f} USDT", callback_data=f"buy:{rid_item}")
    kb.adjust(1)
    if pages > 1:
        nav = []
        if page > 0: nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"pg:{tid}:{rid}:{page-1}"))
        nav.append(InlineKeyboardButton(text=f"{page+1}/{pages}", callback_data="noop"))
        if page < pages - 1: nav.append(InlineKeyboardButton(text="➡️", callback_data=f"pg:{tid}:{rid}:{page+1}"))
        kb.row(*nav)
    kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data=back_cb))
    await safe_edit(msg, header + _("💰 Цены указаны в USDT\nВыберите товар 👇"), kb.as_markup())

@router.callback_query(F.data == "noop")
async def noop(c: CallbackQuery):
    await c.answer()

@router.callback_query(F.data.startswith("pg:"))
async def offers_page(c: CallbackQuery):
    await c.answer()
    _, tid, rid, page = c.data.split(":")
    await render_offers(c.message, tid, rid, int(page))

@router.callback_query(F.data.startswith("grp:"))
async def show_group_menu(c: CallbackQuery):
    _, tid, rid = c.data.split(":", 2)
    game = await fetch_one("SELECT name FROM games WHERE rowid=? AND type=?", (int(rid), tid))
    if not game:
        await c.answer(_("Не найдено."), show_alert=True); return
    await c.answer()
    bn = base_name(game['name'])
    allg = await fetch_all("SELECT rowid, name FROM games WHERE type=?", (tid,))
    variants = [v for v in allg if base_name(v['name']).lower() == bn.lower()]
    if len(variants) <= 1:
        await render_offers(c.message, tid, rid); return
    kb = InlineKeyboardBuilder()
    for v in variants: kb.button(text=f"🌍 {v['name']}"[:60], callback_data=f"game:{tid}:{v['rowid']}")
    kb.adjust(1); kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data="catalog"))
    await safe_edit(c.message, _("Вариант для <b>{0}</b> 👇").format(esc(bn)), kb.as_markup())

@router.callback_query(F.data.startswith("game:"))
async def show_game_offers(c: CallbackQuery):
    await c.answer()
    _, tid, rid = c.data.split(":", 2)
    await render_offers(c.message, tid, rid)


# ====================== ПОКУПКА: ПОЛЯ ======================
def opt_pair(o):
    if isinstance(o, dict):
        val = next((o[k] for k in ("value", "key", "id", "code", "name", "label") if o.get(k) not in (None, "")), "")
        lab = next((o[k] for k in ("label", "name", "title", "value") if o.get(k) not in (None, "")), val)
        return str(val), str(lab)
    return str(o), str(o)

@router.callback_query(F.data.startswith("buy:"))
async def start_buy_flow(c: CallbackQuery, state: FSMContext):
    await c.answer()
    idata = await get_item(int(c.data.split(":")[1]))
    if not idata:
        await safe_edit(c.message, _("⚠️ Товар устарел."), cancel_kb("catalog")); return
    fl = []
    if idata['fields_json']:
        try: fl = json.loads(idata['fields_json'])
        except Exception: pass
    if idata['type_id'] == "topups" and not fl:
        fl = [{"key": "player_id", "label": _("Игровой ID"), "type": "text"}]
    if idata['type_id'] != "topups":
        fl = []
    await state.set_data({})
    await state.update_data(item_id=idata['id'], type_id=idata['type_id'], cat_id=idata['cat_id'], offer_id=idata['offer_id'],
                            price_usd=idata['price_usd'], name=idata['name'], required_fields=fl,
                            collected_fields={}, current_field_idx=0)
    if idata['type_id'] != "topups":
        await show_payment_methods(c.message, state); return
    saved = await load_fields(c.from_user.id, idata['cat_id'])
    keys = {f.get("key", "player_id") for f in fl}
    if saved and set(saved.keys()) == keys:
        txt = "".join(f"🎮 {esc(k)}: <code>{esc(str(v))}</code>\n" for k, v in saved.items())
        await safe_edit(c.message, _("Ваши сохранённые данные:\n{0}").format(txt), choose_id_kb())
        await state.set_state(BuyStates.waiting_for_id); return
    await ask_next_field(c.message, state, c.from_user.id)

async def ask_next_field(msg, state, user_id):
    data = await state.get_data(); fl = data.get('required_fields', []); idx = data.get('current_field_idx', 0)
    if idx >= len(fl):
        await finalize_fields(msg, state, user_id); return
    cf = fl[idx]; lbl = cf.get("label") or cf.get("key") or _("Игровой ID")
    opts = cf.get("options") or []
    if cf.get("type") == "select" and opts:
        pairs = [opt_pair(o) for o in opts]
        await state.update_data(current_options=pairs)
        kb = InlineKeyboardBuilder()
        for i, (_, lab) in enumerate(pairs): kb.button(text=lab[:60], callback_data=f"sel:{i}")
        kb.adjust(2); kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data="catalog"))
        await safe_edit(msg, _("🎮 Выберите <b>{0}</b>:").format(esc(lbl)), kb.as_markup())
    else:
        await state.update_data(current_options=[])
        await safe_edit(msg, _("🎮 Введите <b>{0}</b>:").format(esc(lbl)), cancel_kb("catalog"))
    await state.set_state(BuyStates.waiting_for_id)

@router.callback_query(F.data == "use_saved")
async def use_saved(c: CallbackQuery, state: FSMContext):
    await c.answer(); data = await state.get_data()
    if not data.get('cat_id'):
        await c.message.answer(_("Сессия устарела. Откройте каталог заново."), reply_markup=cancel_kb("catalog")); return
    saved = await load_fields(c.from_user.id, data['cat_id'])
    if not saved:
        await c.message.answer(_("Сохранённые данные не найдены."), reply_markup=cancel_kb("catalog")); return
    await state.update_data(collected_fields=saved, current_field_idx=len(data.get('required_fields', [])))
    await finalize_fields(c.message, state, c.from_user.id)

@router.callback_query(F.data == "enter_new")
async def enter_new(c: CallbackQuery, state: FSMContext):
    await c.answer(); data = await state.get_data()
    if not data.get('cat_id'):
        await c.message.answer(_("Сессия устарела. Откройте каталог заново."), reply_markup=cancel_kb("catalog")); return
    await state.update_data(collected_fields={}, current_field_idx=0)
    await ask_next_field(c.message, state, c.from_user.id)

@router.callback_query(F.data.startswith("sel:"))
async def select_option(c: CallbackQuery, state: FSMContext):
    data = await state.get_data(); opts = data.get('current_options') or []
    fl = data.get('required_fields', []); idx = data.get('current_field_idx', 0)
    try:
        val = opts[int(c.data.split(":")[1])][0]; key = fl[idx].get("key", "player_id")
    except Exception:
        await c.answer(_("Устарело, откройте каталог заново."), show_alert=True); return
    await c.answer()
    cfld = data.get('collected_fields', {}); cfld[key] = val
    await state.update_data(collected_fields=cfld, current_field_idx=idx + 1)
    await ask_next_field(c.message, state, c.from_user.id)

@router.message(BuyStates.waiting_for_id)
async def process_field_input(msg: Message, state: FSMContext):
    data = await state.get_data(); fl = data.get('required_fields', []); idx = data.get('current_field_idx', 0)
    if not data.get('cat_id') or idx >= len(fl):
        await state.clear(); await msg.answer(_("Сессия устарела. Откройте каталог заново."), reply_markup=main_menu_kb()); return
    cf = fl[idx]
    if cf.get("type") == "select" and cf.get("options"):
        await msg.answer(_("Выберите вариант кнопкой выше 👆")); return
    ui = (msg.text or "").strip()
    if ui.startswith("/"): await msg.answer(_("Введите значение текстом или нажмите «Назад»."), reply_markup=cancel_kb("catalog")); return
    if len(ui) < 2: await msg.answer(_("❌ Слишком короткое значение."), reply_markup=cancel_kb("catalog")); return
    if len(ui) > 64: await msg.answer(_("❌ Слишком длинное значение."), reply_markup=cancel_kb("catalog")); return
    cfld = data.get('collected_fields', {}); cfld[cf.get("key", "player_id")] = ui
    await state.update_data(collected_fields=cfld, current_field_idx=idx + 1)
    await ask_next_field(msg, state, msg.from_user.id)

async def finalize_fields(msg, state, user_id):
    data = await state.get_data(); cf = data.get('collected_fields', {})
    if data['type_id'] != "topups":
        await show_payment_methods(msg, state); return
    wait = 2 - (time.time() - VALIDATE_LAST.get(user_id, 0))
    if wait > 0: await asyncio.sleep(wait)
    VALIDATE_LAST[user_id] = time.time()
    m = await msg.answer(_("⏳ Проверяем данные..."))
    res = await validate_player_id(data['cat_id'], cf)
    try: await m.delete()
    except Exception: pass
    st = res["status"]
    if st in ("ok", "unsupported"):
        await save_fields(user_id, data['cat_id'], cf)
        if st == "ok" and res.get("name"):
            region = f" ({esc(str(res['region']))})" if res.get("region") else ""
            kb = InlineKeyboardBuilder()
            kb.button(text=_("✅ Да, это мой аккаунт"), callback_data="confirm_id")
            kb.button(text=_("✏️ Ввести другой"), callback_data="enter_new")
            kb.adjust(1)
            await msg.answer(_("Аккаунт найден:\n👤 <b>{0}</b>{1}\n\nЭто ваш аккаунт?").format(esc(str(res['name'])), region), reply_markup=kb.as_markup())
            return
        await show_payment_methods(msg, state); return
    if st == "unavailable":
        kb = InlineKeyboardBuilder()
        kb.button(text=_("🔄 Повторить проверку"), callback_data="retry_validate")
        kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data="catalog"))
        await msg.answer(_("⚠️ Сервис проверки ID временно недоступен. Попробуйте через минуту."), reply_markup=kb.as_markup()); return
    text = _("❌ Не удалось подтвердить ID. Проверьте данные или обратитесь в поддержку.") if st == "unconfirmed" \
        else _("❌ {0}").format(esc(str(res.get('msg', 'ID не найден'))))
    await msg.answer(text, reply_markup=cancel_kb("catalog"))
    await state.update_data(collected_fields={}, current_field_idx=0)
    await ask_next_field(msg, state, user_id)

@router.callback_query(F.data == "confirm_id")
async def confirm_id(c: CallbackQuery, state: FSMContext):
    await c.answer()
    if not (await state.get_data()).get('cat_id'):
        await c.message.answer(_("Сессия устарела. Откройте каталог заново."), reply_markup=cancel_kb("catalog")); return
    await show_payment_methods(c.message, state)

@router.callback_query(F.data == "retry_validate")
async def retry_validate(c: CallbackQuery, state: FSMContext):
    await c.answer()
    if not (await state.get_data()).get('cat_id'):
        await c.message.answer(_("Сессия устарела. Откройте каталог заново."), reply_markup=cancel_kb("catalog")); return
    await finalize_fields(c.message, state, c.from_user.id)

async def show_payment_methods(msg, state):
    data = await state.get_data()
    bd = Decimal(str(data['price_usd']))
    pu = float(calc_usdt(bd)); ps = calc_stars(bd)
    await state.update_data(price_stars=ps, price_usdt=pu)
    cf = data.get('collected_fields', {})
    ft = "".join(f"🎮 {esc(k)}: <code>{esc(str(v))}</code>\n" for k, v in cf.items())
    t = (_("🧾 <b>Ваш заказ</b>\n━━━━━━━━━━━━\n{0}📦 {1}\n━━━━━━━━━━━━\n💎 USDT — моментально\n⭐ Stars — заморозка 21 день\n\n👇 Выберите способ оплаты").format(ft, esc(data['name'])))
    await safe_edit(msg, t, payment_kb(ps, pu))


# ====================== TELEGRAM / STEAM (оплата только USDT) ======================
def crypto_only_kb(pu, back):
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_("💎 Оплатить {0:.2f} USDT").format(pu), callback_data="pay_crypto"))
    kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data=back), home_btn())
    kb.row(support_btn())
    return kb.as_markup()

@router.callback_query(F.data == "tg_menu")
async def tg_menu(c: CallbackQuery, state: FSMContext):
    await c.answer(); await state.clear()
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="⭐ Telegram Stars", callback_data="tg_stars"))
    kb.row(InlineKeyboardButton(text="💎 Telegram Premium", callback_data="tg_premium"))
    kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data="catalog"), home_btn())
    await safe_edit(c.message, _("⭐ <b>Telegram</b>\n━━━━━━━━━━━━\n⭐ Звёзды — для подарков, ботов и каналов\n💎 Premium — подписка на 3, 6 или 12 месяцев\n━━━━━━━━━━━━\n💳 Оплата в USDT\n📨 Выдача на @username получателя"), kb.as_markup())

async def get_stars_quote():
    d = await fz_get("/telegram/stars")
    try: return Decimal(str(d["price_per_star"])), int(d["min_amount"]), int(d["max_amount"])
    except Exception: return None

@router.callback_query(F.data == "tg_stars")
async def tg_stars(c: CallbackQuery):
    await c.answer()
    q = await get_stars_quote()
    if not q:
        await safe_edit(c.message, _("⚠️ Не удалось получить цены. Попробуйте позже."), cancel_kb("tg_menu")); return
    per, mn, mx = q
    kb = InlineKeyboardBuilder()
    for n in (50, 100, 250, 500, 1000, 2500):
        if mn <= n <= mx:
            kb.button(text=f"⭐ {n} — {usdt_price(per * n, TG_MARKUP):.2f} USDT", callback_data=f"tgs:{n}")
    kb.adjust(2)
    kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data="tg_menu"), home_btn())
    await safe_edit(c.message, _("⭐ <b>Telegram Stars</b>\n💰 Цены в USDT\nВыберите количество 👇"), kb.as_markup())

@router.callback_query(F.data.startswith("tgs:"))
async def tg_stars_pick(c: CallbackQuery, state: FSMContext):
    n = _int(c.data.split(":")[1]); q = await get_stars_quote()
    if not q or not (q[1] <= n <= q[2]):
        await c.answer(_("Цена недоступна, попробуйте позже."), show_alert=True); return
    await c.answer()
    cost = (q[0] * n).quantize(Decimal("0.0001"), rounding=ROUND_CEILING)
    await start_target_flow(c, state, "tg_stars", str(n), f"⭐ {n} Telegram Stars", cost, usdt_price(cost, TG_MARKUP), "tg")

@router.callback_query(F.data == "tg_premium")
async def tg_premium(c: CallbackQuery):
    await c.answer()
    d = await fz_get("/telegram/premium")
    plans = [pl for pl in (d or {}).get("plans", []) if pl.get("months") in (3, 6, 12)]
    if not plans:
        await safe_edit(c.message, _("⚠️ Не удалось получить цены. Попробуйте позже."), cancel_kb("tg_menu")); return
    kb = InlineKeyboardBuilder()
    for pl in plans:
        try: kb.button(text=_("💎 {0} мес. — {1:.2f} USDT").format(pl['months'], usdt_price(Decimal(str(pl['price_usd'])), TG_MARKUP)), callback_data=f"tgp:{pl['months']}")
        except Exception: continue
    kb.adjust(1)
    kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data="tg_menu"), home_btn())
    await safe_edit(c.message, _("💎 <b>Telegram Premium</b>\n💰 Цены в USDT\nВыберите срок 👇"), kb.as_markup())

@router.callback_query(F.data.startswith("tgp:"))
async def tg_premium_pick(c: CallbackQuery, state: FSMContext):
    months = _int(c.data.split(":")[1])
    d = await fz_get("/telegram/premium")
    cost = None
    for pl in (d or {}).get("plans", []):
        if pl.get("months") == months:
            try: cost = Decimal(str(pl["price_usd"]))
            except Exception: pass
    if cost is None:
        await c.answer(_("Цена недоступна, попробуйте позже."), show_alert=True); return
    await c.answer()
    await start_target_flow(c, state, "tg_premium", str(months), _("💎 Telegram Premium {0} мес.").format(months), cost, usdt_price(cost, TG_MARKUP), "tg")

STEAM_AMOUNTS = (5, 10, 20, 50, 100)

@router.callback_query(F.data == "steam_menu")
async def steam_menu(c: CallbackQuery, state: FSMContext):
    await c.answer(); await state.clear()
    kb = InlineKeyboardBuilder()
    for a in STEAM_AMOUNTS:
        kb.button(text=f"🟦 {a} USD — {usdt_price(Decimal(a), STEAM_MARKUP):.2f} USDT", callback_data=f"stm:{a}")
    kb.adjust(2)
    kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data="catalog"), home_btn())
    await safe_edit(c.message, _("🟦 <b>Пополнение Steam</b>\n━━━━━━━━━━━━\nПополнение кошелька по логину Steam.\n💳 Оплата в USDT\n\nВыберите сумму 👇"), kb.as_markup())

@router.callback_query(F.data.startswith("stm:"))
async def steam_pick(c: CallbackQuery, state: FSMContext):
    a = _int(c.data.split(":")[1])
    if a not in STEAM_AMOUNTS:
        await c.answer(_("Сумма недоступна."), show_alert=True); return
    await c.answer()
    await start_target_flow(c, state, "steam_topup", str(a), f"🟦 Steam {a} USD", Decimal(a), usdt_price(Decimal(a), STEAM_MARKUP), "steam")

async def start_target_flow(c, state, type_id, offer_id, name, cost, price_usdt, kind):
    await state.set_data({})
    await state.update_data(type_id=type_id, cat_id=kind, offer_id=offer_id, price_usd=float(cost), price_usdt=float(price_usdt),
                            name=name, required_fields=[], collected_fields={}, current_field_idx=0, target_kind=kind)
    back = "tg_menu" if kind == "tg" else "steam_menu"
    kb = InlineKeyboardBuilder()
    if kind == "tg" and c.from_user.username:
        kb.row(InlineKeyboardButton(text=_("👤 Для себя (@{0})").format(c.from_user.username), callback_data="tg_self"))
    kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data=back), home_btn())
    prompt = (_("📨 Отправьте <b>@username</b> получателя.") if kind == "tg"
              else _("🟦 Отправьте <b>логин Steam</b> (не никнейм!), на который нужно пополнить кошелёк."))
    await safe_edit(c.message, _("{0}\n💰 К оплате: <b>{1:.2f} USDT</b>\n\n{2}").format(esc(name), price_usdt, prompt), kb.as_markup())
    await state.set_state(BuyStates.waiting_for_target)

async def finish_target(msg, state, fields, display, extra=""):
    data = await state.get_data()
    await state.update_data(collected_fields=fields, display_target=display)
    pu = data['price_usdt']
    t = (_("🧾 <b>Ваш заказ</b>\n━━━━━━━━━━━━\n📦 {0}\n👤 Получатель: <code>{1}</code>\n━━━━━━━━━━━━\n💎 К оплате: <b>{2:.2f} USDT</b>{3}\n\n⚠️ Проверьте данные: после выдачи возврат невозможен.").format(esc(data['name']), esc(display), pu, extra))
    await safe_edit(msg, t, crypto_only_kb(pu, "tg_menu" if data.get('target_kind') == "tg" else "steam_menu"))

@router.callback_query(F.data == "tg_self")
async def tg_self(c: CallbackQuery, state: FSMContext):
    data = await state.get_data(); u = c.from_user.username
    if data.get('target_kind') != "tg" or not u:
        await c.answer(_("Сессия устарела."), show_alert=True); return
    await c.answer()
    await finish_target(c.message, state, {"telegram_username": u}, f"@{u}")

@router.message(BuyStates.waiting_for_target)
async def process_target_input(msg: Message, state: FSMContext):
    data = await state.get_data(); kind = data.get('target_kind')
    if not kind:
        await state.clear(); await msg.answer(_("Сессия устарела. Откройте меню заново."), reply_markup=main_menu_kb()); return
    back = "tg_menu" if kind == "tg" else "steam_menu"
    txt = (msg.text or "").strip()
    if txt.startswith("/") and kind != "tg": txt = ""
    if kind == "tg":
        u = txt.lstrip("@")
        if not re.fullmatch(r"[A-Za-z0-9_]{5,32}", u):
            await msg.answer(_("❌ Неверный username. Пример: <code>@durov</code>"), reply_markup=cancel_kb(back)); return
        await finish_target(msg, state, {"telegram_username": u}, f"@{u}"); return
    if not 2 <= len(txt) <= 64 or " " in txt:
        await msg.answer(_("❌ Введите логин Steam одним словом (без пробелов)."), reply_markup=cancel_kb(back)); return
    m = await msg.answer(_("⏳ Проверяем логин..."))
    st, d = await fz_post("/steam-topup/check-login", {"steamLogin": txt})
    try: await m.delete()
    except Exception: pass
    extra = ""
    if st == 200 and isinstance(d, dict) and d.get("ok"):
        if not d.get("can_refill"):
            await msg.answer(_("❌ На этот аккаунт нельзя пополнить кошелёк. Проверьте логин."), reply_markup=cancel_kb(back)); return
        if d.get("unverified"):
            extra = _("\n⚠️ Логин не удалось проверить заранее, убедитесь, что он верный.")
    elif st == 400:
        await msg.answer(_("❌ Неверный логин Steam."), reply_markup=cancel_kb(back)); return
    else:
        await msg.answer(_("⚠️ Сервис проверки временно недоступен. Попробуйте через минуту."), reply_markup=cancel_kb(back)); return
    fields = {"steamLogin": txt, "currency": "USD", "amount": f"{Decimal(data['offer_id']):.2f}"}
    await finish_target(msg, state, fields, txt, extra)


# ====================== ОПЛАТА ======================
async def precheck_purchase(c, data):
    item = {"type_id": data['type_id'], "cat_id": data['cat_id'], "offer_id": data['offer_id'], "price_usd": data['price_usd']}
    ok, err = await check_item_availability(item)
    if not ok:
        await safe_edit(c.message, _("❌ Товар недоступен: {0}").format(esc(err)), cancel_kb("catalog")); return False
    ok, err = await check_supplier_balance(c.bot, Decimal(str(data['price_usd'])))
    if not ok:
        await safe_edit(c.message, f"❌ {esc(err)}", cancel_kb("catalog")); return False
    dup = await fetch_one(
        "SELECT invoice_id FROM pending_orders WHERE user_id=? AND item_name=? AND status IN ('pending_payment','creating_invoice') "
        "AND ((paid_currency='XTR' AND created_at > datetime('now','-30 minutes')) "
        "OR (paid_currency!='XTR' AND created_at > datetime('now','-20 minutes')))", (c.from_user.id, data['name']))
    if dup:
        await c.message.answer(_("⚠️ У вас уже есть неоплаченный счёт на этот товар. Оплатите его или подождите, пока истечёт."))
        return False
    return True

@router.callback_query(F.data == "pay_stars")
async def pay_stars(c: CallbackQuery, state: FSMContext):
    await c.answer(); data = await state.get_data()
    if not data.get('cat_id'):
        await c.message.answer(_("Сессия устарела. Откройте каталог заново."), reply_markup=cancel_kb("catalog")); return
    if data.get('type_id') in SPECIAL_TYPES:
        await c.message.answer(_("Этот товар оплачивается только в USDT.")); return
    if not await precheck_purchase(c, data): return
    ps = int(data.get('price_stars') or calc_stars(Decimal(str(data['price_usd']))))
    pid = f"STARS-{uuid.uuid4().hex[:12].upper()}"
    cf = data.get('collected_fields', {}); pl = cf.get('player_id')
    await save_pending_order(invoice_id=pid, user_id=c.from_user.id, chat_id=c.message.chat.id, type_id=data['type_id'],
                             cat_id=data['cat_id'], offer_id=data['offer_id'], player_id=pl, item_name=data['name'],
                             price_usd=data['price_usd'], price_usdt=0, status='pending_payment', paid_amount=ps,
                             paid_currency="XTR", fields_json=json.dumps(cf), idempotency_key=pid)
    try: await c.message.edit_text(_("⏳ Выставляем счёт..."))
    except TelegramBadRequest: pass
    try:
        await c.message.answer_invoice(title=data['name'][:32] or _("Покупка"), description=data['name'][:255] or _("Оплата"),
                                       payload=f"buy_{pid}", provider_token="", currency="XTR",
                                       prices=[LabeledPrice(label=_("Товар"), amount=ps)])
    except Exception as e:
        logging.error(f"Stars invoice err: {e}")
        await update_pending_status(pid, 'expired')
        await c.message.answer(_("❌ Не удалось выставить счёт Stars: {0}. Оплата не требуется, попробуйте ещё раз.").format(esc(str(e))))

@router.callback_query(F.data == "pay_crypto")
async def pay_crypto(c: CallbackQuery, state: FSMContext):
    await c.answer(); data = await state.get_data()
    if not data.get('cat_id'):
        await c.message.answer(_("Сессия устарела. Откройте каталог заново."), reply_markup=cancel_kb("catalog")); return
    amt = data.get('price_usdt')
    if not amt or amt < 0.01: await c.message.answer(_("❌ Сумма мала.")); return
    if not await precheck_purchase(c, data): return
    try: await c.message.edit_text(_("⏳ Создаём счёт..."))
    except TelegramBadRequest: pass
    tid = f"TEMP-{uuid.uuid4().hex[:8].upper()}"; oid = f"ORDER-{uuid.uuid4().hex[:12].upper()}"
    cf = data.get('collected_fields', {}); pl = cf.get('player_id') or data.get('display_target')
    await save_pending_order(invoice_id=tid, user_id=c.from_user.id, chat_id=c.message.chat.id, type_id=data['type_id'],
                             cat_id=data['cat_id'], offer_id=data['offer_id'], player_id=pl, item_name=data['name'],
                             price_usd=data['price_usd'], price_usdt=amt, status='creating_invoice', provider_order_id=oid,
                             paid_amount=amt, paid_currency="USDT", fields_json=json.dumps(cf), idempotency_key=tid)
    res = await create_oxapay_invoice(amt, oid, _("Покупка {0}").format(data['name']))
    if res["status"] == "uncertain":
        await update_pending_status(tid, 'invoice_creation_uncertain')
        await notify_admin(c.bot, f"🚨 OxaPay uncertain: order_id={oid}")
        await c.message.answer(_("⚠️ Платёжная система не ответила. Если вы не получили ссылку на оплату — ничего не платите, попробуйте позже.")); return
    if res["status"] != "success":
        logging.error(f"OxaPay create error: {res.get('msg')}")
        await update_pending_status(tid, 'expired')
        await c.message.answer(_("❌ Ошибка платёжной системы. Попробуйте позже.")); return
    inv = res["data"]; trid = inv.get("track_id"); purl = inv.get("payment_url")
    await execute("UPDATE pending_orders SET invoice_id=?,status='pending_payment' WHERE invoice_id=?", (trid, tid))
    kb = InlineKeyboardBuilder()
    kb.button(text=_("💳 Перейти к оплате"), url=purl); kb.button(text=_("✅ Я оплатил"), callback_data=f"check_oxapay:{trid}")
    kb.adjust(1); kb.row(InlineKeyboardButton(text=_("⬅️ Назад"), callback_data="catalog"))
    await safe_edit(c.message, _("Счёт на <b>{0} USDT</b>\nСчёт действует 15 минут.").format(amt), kb.as_markup())

@router.callback_query(F.data.startswith("check_oxapay:"))
async def check_oxapay(c: CallbackQuery):
    trid = c.data.split(":")[1]
    o = await get_pending_order(trid)
    if not o: await c.answer(_("Заказ не найден."), show_alert=True); return
    if o['user_id'] != c.from_user.id: await c.answer(_("Чужой заказ."), show_alert=True); return
    if o['status'] != 'pending_payment': await c.answer(_("Уже в обработке."), show_alert=True); return
    inv = await get_oxapay_invoice_status(trid)
    if not inv: await c.answer(_("Ожидаем данные."), show_alert=True); return
    st = str(inv.get("status", "")).lower()
    if st in ("paid", "manual_accept"):
        v = verify_oxapay(o, inv)
        if v == "order_mismatch": await c.answer(_("Ошибка сверки ID."), show_alert=True); return
        if v == "underpaid": await c.answer(_("Сумма не подтверждена."), show_alert=True); return
        if not await claim_pending_order(trid, 'pending_payment', 'processing'):
            await c.answer(_("Уже обрабатывается."), show_alert=True); return
        await c.answer(_("✅ Оплата подтверждена!"))
        try: await c.message.edit_text(_("✅ Крипта получена! Выполняем..."))
        except Exception: pass
        await process_order_delivery(c.bot, trid)
    elif st in ("new", "waiting", "paying", "confirming"): await c.answer(_("Ожидаем перевод."), show_alert=True)
    elif st == "expired":
        await update_pending_status(trid, 'expired'); await c.answer(_("Счёт истёк."), show_alert=True)
    else: await c.answer(_("Статус: {0}.").format(st), show_alert=True)

@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    try: pid = q.invoice_payload.split("_", 1)[1]
    except Exception: await q.answer(ok=False, error_message=_("Ошибка счёта.")); return
    o = await get_pending_order(pid)
    if not o: await q.answer(ok=False, error_message=_("Заказ не найден.")); return
    if o['user_id'] != q.from_user.id: await q.answer(ok=False, error_message=_("Чужой счёт.")); return
    if o['status'] != 'pending_payment': await q.answer(ok=False, error_message=_("Счёт уже оплачен или истёк.")); return
    if q.currency != "XTR": await q.answer(ok=False, error_message=_("Неверная валюта.")); return
    if q.total_amount != int(round(o['paid_amount'] or 0)): await q.answer(ok=False, error_message=_("Неверная сумма.")); return
    await q.answer(ok=True)

async def refund_unmatched(msg, cid, reason):
    """Платёж Stars прошёл, но привязать к заказу не удалось — возвращаем напрямую."""
    ok = True
    try:
        await msg.bot.refund_star_payment(user_id=msg.from_user.id, telegram_payment_charge_id=cid)
        await msg.answer(_("⚠️ Не удалось обработать платёж. Stars возвращены."))
    except Exception as e:
        ok = False
        await msg.answer(_("⚠️ Платёж не удалось обработать. Напишите в поддержку: @{0}").format(SUPPORT_USERNAME))
        logging.error(f"direct refund err: {e}")
    await notify_admin(msg.bot, f"Платёж Stars без заказа: {reason}\nuser={msg.from_user.id} charge={cid}\n"
                                f"Автовозврат: {'ок' if ok else 'НЕ УДАЛСЯ — вернуть вручную'}")

@router.message(F.successful_payment)
async def success_payment(msg: Message):
    sp = msg.successful_payment; cid = sp.telegram_payment_charge_id; uid = msg.from_user.id
    try: pid = sp.invoice_payload.split("_", 1)[1]
    except Exception: pid = None
    if await is_charge_processed(cid) or await is_charge_in_pending(cid):
        await msg.answer(_("Платёж уже обработан.")); return
    o = await get_pending_order(pid) if pid else None
    problem = None
    if not o: problem = _("заказ не найден")
    elif o['user_id'] != uid: problem = _("чужой заказ")
    elif sp.currency != "XTR": problem = _("неверная валюта")
    elif sp.total_amount != int(round(o['paid_amount'] or 0)): problem = _("неверная сумма")
    if problem:
        await refund_unmatched(msg, cid, f"{problem}, payload={sp.invoice_payload}"); return
    if not await register_charge_if_absent(pid, cid):
        await refund_unmatched(msg, cid, f"заказ {pid} уже привязан к другому платежу"); return
    if not await claim_pending_order(pid, 'pending_payment', 'processing'):
        o2 = await get_pending_order(pid)
        await notify_admin(msg.bot, f"Оплата пришла, но заказ {pid} в статусе {o2['status']}. Делаю возврат.")
        await refund_stars_idempotent(msg.bot, o2); return
    await msg.answer(_("✅ Оплата получена! Выполняем..."))
    await process_order_delivery(msg.bot, pid)


# ====================== ВЫДАЧА ======================
async def finalize_delivery(bot, oid, foid, codes):
    """Отправляет товар клиенту, пишет историю, удаляет pending. True = завершено."""
    o = await get_pending_order(oid)
    if not o: return False
    use_user(o['user_id'])
    await update_pending_status(oid, 'delivering', str(foid) if foid else None)
    if codes:
        await execute("UPDATE pending_orders SET codes_json=? WHERE invoice_id=?", (json.dumps(codes), oid))
    cid = o['telegram_charge_id'] or oid
    if await is_charge_processed(cid):
        await delete_pending_order(oid); return True
    try:
        if codes:
            sc = "\n".join(esc(x) for x in codes)
            await bot.send_message(o['chat_id'], _("🎉 <b>Спасибо за покупку!</b>\n\n<code>{0}</code>").format(sc), reply_markup=main_menu_kb())
        else:
            pv = str(o['player_id'] or "")
            if not pv and o['fields_json']:
                try: pv = ", ".join(str(v) for v in json.loads(o['fields_json']).values())
                except Exception: pass
            await bot.send_message(o['chat_id'], _("🎉 <b>Спасибо за покупку!</b>\nТовар отправлен на <code>{0}</code>.").format(esc(pv)), reply_markup=main_menu_kb())
    except Exception as e:
        logging.error(f"Telegram send err {oid}: {e}")
        first = o['last_notified'] != 'send_fail'
        await update_pending_status(oid, 'delivery_failed', delivery_attempts=(o['delivery_attempts'] or 0) + 1,
                                    next_retry_at=in_minutes(2), last_notified='send_fail')
        if first:
            await notify_admin(bot, f"🚨 Не удалось отправить товар клиенту, заказ {oid}: {e}\nБот повторит попытки; коды сохранены (/resend {oid}).")
        return False
    pa = o['paid_amount'] or o['price_usd']; pc = o['paid_currency'] or "USDT"
    ok = await add_order_log(o['user_id'], o['item_name'], pa, pc, "success", charge_id=cid,
                             fazer_order_id=str(foid or o['fazer_order_id'] or ""))
    if ok:
        await delete_pending_order(oid)
    else:
        await update_pending_status(oid, 'history_error')
        await notify_admin(bot, f"🚨 Ошибка записи истории: {oid}")
    return True

async def process_order_delivery(bot, oid):
    if not await atomic_claim_for_delivery(oid):
        logging.warning(f"{oid}: process_order_delivery пропущен — уже захвачен или финальный статус")
        return False
    try:
        o = await get_pending_order(oid)
        if not o: return False
        use_user(o['user_id'])
        fields = json.loads(o['fields_json']) if o['fields_json'] else {}
        res = await send_fazercards_order(o['type_id'], o['cat_id'], o['offer_id'], o['player_id'],
                                          o['idempotency_key'] or oid, fields=fields)
        if res["status"] == "uncertain":
            if o['type_id'] in NO_IDEMPOTENCY:
                # без идемпотентности повтор может создать дубль заказа и списать баланс дважды
                await update_pending_status(oid, 'manual_check')
                await notify_admin(bot, f"🚨 FZ не подтвердил заказ ({res['msg']}) | {oid}. Автоповтор отключён (риск дубля). Проверьте заказ в кабинете FazerCards и либо отправьте /send_code, либо верните оплату.")
                try: await bot.send_message(o['chat_id'], _("⚠️ Заказ выполняется дольше обычного. Мы проверим вручную. Поддержка: @{0}").format(SUPPORT_USERNAME))
                except Exception: pass
                return False
            attempts = o['delivery_attempts'] or 1
            if attempts >= MAX_DELIVERY_ATTEMPTS:
                await update_pending_status(oid, 'manual_check')
                await notify_admin(bot, f"🚨 FZ не отвечает после {attempts} попыток: {res['msg']} | {oid}. Сверьте заказ вручную.")
                try: await bot.send_message(o['chat_id'], _("⚠️ Заказ выполняется дольше обычного. Мы разберёмся вручную. Поддержка: @{0}").format(SUPPORT_USERNAME))
                except Exception: pass
            else:
                await update_pending_status(oid, 'fz_uncertain', next_retry_at=in_minutes(1))
                logging.warning(f"{oid}: FZ uncertain ({res['msg']}), повтор через минуту")
            return False
        if res["status"] != "success":
            await fail_order(bot, o, f"FZ: {res['msg']}")
            return False
        od = res.get("data", {}); foid = od.get("id") or od.get("order_id")
        st = str(od.get("status", "")).strip().lower()
        if not foid:
            await update_pending_status(oid, 'manual_check')
            await notify_admin(bot, f"🚨 FZ без ID заказа: {od} | {oid}")
            return False
        foid = str(foid)
        codes = extract_codes(od, o['type_id'])
        if st == "completed":
            if o['type_id'] in ("giftcards", "gamekeys") and not codes:
                await update_pending_status(oid, 'waiting_for_codes', foid); return True
            return await finalize_delivery(bot, oid, foid, codes)
        if st in ("pending", "processing", "created"):
            await update_pending_status(oid, 'pending_fazer', foid)
            try: await bot.send_message(o['chat_id'], _("⏳ Заказ оплачен и выполняется. Пришлём результат сразу после выполнения."))
            except Exception: pass
            return True
        if st in ("failed", "refund", "refunded", "cancelled", "canceled"):
            await update_pending_status(oid, 'manual_check', foid)
            await fail_order(bot, await get_pending_order(oid), f"FZ статус {st}")
            return False
        await update_pending_status(oid, 'manual_check', foid)
        await notify_admin(bot, f"🚨 Неизвестный статус FZ: '{st}'. {oid} / {foid}\n{str(od)[:500]}")
        return False
    except Exception as e:
        logging.exception(f"process_order_delivery crash {oid}")
        try: await update_pending_status(oid, 'manual_check')
        except Exception: pass
        await notify_admin(bot, f"🚨 crash {oid}: {e}")
        return False


# ====================== ФОНОВЫЕ ЗАДАЧИ ======================
async def alert_once(bot, p, key, text):
    if p['last_notified'] != key:
        await notify_admin(bot, text)
        await update_pending_status(p['invoice_id'], p['status'], last_notified=key)

async def expire_stale():
    await execute("UPDATE pending_orders SET status='expired' WHERE status='pending_payment' AND paid_currency='XTR' "
                  "AND created_at < datetime('now','-30 minutes')")
    # счёт OxaPay мог быть создан, но ответ потерян — отдаём на восстановление по order_id
    await execute("UPDATE pending_orders SET status='invoice_creation_uncertain' WHERE status='creating_invoice' "
                  "AND created_at < datetime('now','-3 minutes')")

async def retry_failed_refunds(bot):
    rows = await fetch_all("SELECT * FROM pending_orders WHERE refund_status='failed' "
                           "AND (next_retry_at IS NULL OR next_retry_at <= datetime('now'))")
    for p in rows:
        await refund_stars_idempotent(bot, p)

async def check_crypto_bg(bot, p):
    oid = p['invoice_id']
    inv = await get_oxapay_invoice_status(oid)
    if not inv: return
    st = str(inv.get("status", "")).lower()
    if st == 'expired':
        await update_pending_status(oid, 'expired')
        try: await bot.send_message(p['chat_id'], _("❌ Счёт истёк."))
        except Exception: pass
        return
    if st in ("paid", "manual_accept"):
        v = verify_oxapay(p, inv)
        if v == "ok":
            if await claim_pending_order(oid, 'pending_payment', 'processing'):
                await process_order_delivery(bot, oid)
            return
        rc = (p['retry_count'] or 0) + 1
        if rc >= 5:
            await update_pending_status(oid, 'manual_check', retry_count=rc)
            await notify_admin(bot, f"🚨 OxaPay 'paid', но проверка не прошла ({v}). {oid}\nОтвет: {json.dumps(inv, ensure_ascii=False)[:1500]}")
        else:
            await update_pending_status(oid, 'pending_payment', retry_count=rc)

async def poll_fazer(bot, p):
    oid = p['invoice_id']; foid = p['fazer_order_id']
    if not foid:
        await update_pending_status(oid, 'manual_check')
        await notify_admin(bot, f"🚨 {p['status']} без номера заказа FZ: {oid}"); return
    try:
        async with http().get(f"{BASE_URL}/orders/{foid}", headers=HEADERS, timeout=tmo(15)) as r:
            rd = await _read_json(r); status = r.status
    except Exception as e:
        logging.warning(f"poll {foid}: {e}"); return
    if status != 200 or not isinstance(rd, dict) or not rd.get("ok"):
        logging.warning(f"poll {foid}: HTTP {status} {str(rd)[:200]}")
        if _age_minutes(p) > 60:
            await alert_once(bot, p, 'poll_err', f"Не удаётся получить статус заказа FZ {foid} ({oid}): HTTP {status} {str(rd)[:200]}")
        return
    od = rd.get("order", {}) or {}; st = str(od.get("status", "")).strip().lower()
    if st == "completed":
        codes = extract_codes(od, p['type_id'])
        if p['type_id'] in ("giftcards", "gamekeys") and not codes:
            retries = (p['retry_count'] or 0) + 1
            if retries > 10:
                await update_pending_status(oid, 'manual_check', retry_count=retries)
                await notify_admin(bot, f"🚨 FZ completed без кода: {foid} ({oid})")
            else:
                await update_pending_status(oid, 'waiting_for_codes', retry_count=retries, next_retry_at=in_minutes(1))
            return
        await finalize_delivery(bot, oid, foid, codes)
    elif st in ("failed", "refund", "refunded", "cancelled", "canceled"):
        await fail_order(bot, p, f"FZ статус {st}")
    elif st in ("pending", "processing", "created", ""):
        if _age_minutes(p) > 120:
            await alert_once(bot, p, 'slow', f"Заказ {oid} (FZ {foid}) выполняется больше 2 часов, статус '{st}'")
    else:
        await update_pending_status(oid, 'manual_check')
        await notify_admin(bot, f"🚨 Неизвестный статус FZ '{st}': {oid} / {foid}\n{str(od)[:500]}")

async def handle_pending(bot, p):
    use_user(p['user_id'])
    oid = p['invoice_id']; st = p['status']
    if st == 'history_error':
        cid = p['telegram_charge_id'] or oid
        if await is_charge_processed(cid): await delete_pending_order(oid); return
        ok = await add_order_log(p['user_id'], p['item_name'], p['paid_amount'] or p['price_usd'], p['paid_currency'] or "USDT",
                                 "success", charge_id=cid, fazer_order_id=p['fazer_order_id'])
        if ok: await delete_pending_order(oid)
    elif st == 'delivery_failed':
        if (p['delivery_attempts'] or 0) >= 6:
            await update_pending_status(oid, 'manual_check')
            await notify_admin(bot, f"🚨 Не удалось доставить товар после нескольких попыток: {oid}. /resend {oid} или /send_code")
            return
        codes = json.loads(p['codes_json']) if p['codes_json'] else []
        if p['type_id'] in ("giftcards", "gamekeys") and not codes:
            await update_pending_status(oid, 'manual_check')
            await notify_admin(bot, f"🚨 delivery_failed без сохранённых кодов: {oid}"); return
        await finalize_delivery(bot, oid, p['fazer_order_id'], codes)
    elif st in ('processing', 'fz_uncertain'):
        if (p['delivery_attempts'] or 0) >= MAX_DELIVERY_ATTEMPTS:
            await update_pending_status(oid, 'manual_check')
            await notify_admin(bot, f"🚨 {st}: слишком много попыток, нужна ручная сверка: {oid}"); return
        await process_order_delivery(bot, oid)
    elif st == 'error_creating':
        await update_pending_status(oid, 'expired')
    elif st == 'invoice_creation_uncertain':
        found = await find_oxapay_invoice_by_order_id(p['provider_order_id'])
        if found and found.get("track_id"):
            await execute("UPDATE pending_orders SET invoice_id=?,status='pending_payment' WHERE invoice_id=?", (found["track_id"], oid))
            await notify_admin(bot, f"✅ Восстановлен OxaPay {oid} -> {found['track_id']}")
        else:
            await update_pending_status(oid, 'manual_check')
            await notify_admin(bot, f"🚨 OxaPay uncertain {oid} / order_id={p['provider_order_id']}. Проверьте кабинет OxaPay.")
    elif st == 'pending_payment':
        if p['provider_order_id']: await check_crypto_bg(bot, p)
    elif st in ('pending_fazer', 'waiting_for_codes'):
        await poll_fazer(bot, p)

async def background_order_checker(bot):
    print("✅ Фоновая проверка запущена")
    while True:
        await asyncio.sleep(30)
        try:
            await expire_stale()
            await retry_failed_refunds(bot)
            rows = await fetch_all(
                "SELECT * FROM pending_orders WHERE status IN ('pending_fazer','waiting_for_codes','pending_payment','processing',"
                "'history_error','error_creating','invoice_creation_uncertain','fz_uncertain','delivery_failed') "
                "AND (next_retry_at IS NULL OR next_retry_at <= datetime('now'))")
            for p in rows:
                try: await handle_pending(bot, p)
                except Exception as e:
                    logging.exception(f"BG per-order {p['invoice_id']}")
                    await notify_admin(bot, f"BG ошибка {p['invoice_id']}: {e}", key=f"bg:{p['invoice_id']}", cooldown=1800)
        except Exception:
            logging.exception("BG critical")

async def maintenance_loop(bot):
    n = 0
    while True:
        await asyncio.sleep(3600)
        n += 1
        try:
            await supplier_health(bot)
            if n % 6 == 0:
                await sync_catalog(); await sync_validate_list()
        except Exception:
            logging.exception("maintenance")


# ====================== MAIN ======================
async def startup_checks():
    try:
        async with http().get(f"{BASE_URL}/balance", headers=HEADERS, timeout=tmo(15)) as r:
            d = await _read_json(r)
            if r.status == 401:
                print("❌ FAZER_API_KEY неверный (401)."); sys.exit(1)
            if r.status == 403:
                print(f"⚠️ FazerCards 403 (подписка неактивна или аккаунт заблокирован): {str(d)[:200]}")
            elif r.status == 200 and isinstance(d, dict):
                print(f"✅ Баланс FazerCards: {d.get('balance')} {d.get('currency')}")
            else:
                print(f"⚠️ FazerCards /balance: HTTP {r.status}")
    except Exception as e:
        print(f"⚠️ Не удалось проверить FazerCards: {e}")

async def main():
    check_config()
    print("=== ЗАПУСК ===")
    if shutil.which("termux-wake-lock"):
        os.system("termux-wake-lock")
    await init_db(); print("✅ БД ок")
    await startup_checks()
    await sync_catalog(); await sync_validate_list(); print("✅ Каталог ок")
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage()); dp.include_router(router)
    tasks = [asyncio.create_task(background_order_checker(bot), name="checker"),
             asyncio.create_task(maintenance_loop(bot), name="maintenance")]
    asyncio.create_task(supplier_health(bot))
    print("=== БОТ ЗАПУЩЕН ===")
    try:
        await bot.delete_webhook(drop_pending_updates=False)
        await dp.start_polling(bot)
    finally:
        for t in tasks: t.cancel()
        for t in tasks:
            try: await t
            except asyncio.CancelledError: pass
        if _session and not _session.closed: await _session.close()
        await bot.session.close()

if __name__ == "__main__":
    try: asyncio.run(main())
    except (KeyboardInterrupt, SystemExit): print("Бот остановлен.")
    except Exception as e: logging.exception(f"Критическая ошибка: {e}")
