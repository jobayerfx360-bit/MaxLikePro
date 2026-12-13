BOT_TOKEN = ""
ADMIN_IDS = [123456789]
FUHX_API_KEY = ""
NAGORIKPAY_API_KEY = ""
NAGORIKPAY_WEBHOOK_SECRET = ""
DEFAULT_INSTANT_PRICE = 6
GROUP_USERNAME = ""
GROUP_ADMIN = 0
NAGORIKPAY_API_BASE = "https://secure-pay.nagorikpay.com/api/payment"


import hashlib
import hmac
import html as html_lib
import importlib.util
import json
import os
import random
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timedelta, timezone

def _load_fuhx_txt():
    global BOT_TOKEN, ADMIN_IDS, FUHX_API_KEY
    global NAGORIKPAY_API_KEY, NAGORIKPAY_WEBHOOK_SECRET, DEFAULT_INSTANT_PRICE
    global GROUP_USERNAME, GROUP_ADMIN
    p = os.environ.get("RESELLER_FUHX_TXT") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "fuhx.txt")
    try:
        with open(p, encoding="utf-8") as f:
            ls = f.read().splitlines()
    except Exception:
        return
    d = {}
    for l in ls:
        l = l.strip()
        if not l or l.startswith("#") or "=" not in l:
            continue
        k, v = l.split("=", 1)
        d[k.strip()] = v.strip().strip('"').strip("'")
    if d.get("BOT_TOKEN"):
        BOT_TOKEN = d["BOT_TOKEN"]
    if d.get("ADMIN_IDS"):
        try:
            ADMIN_IDS = [int(x) for x in d["ADMIN_IDS"].split(",") if x.strip()]
        except Exception:
            pass
    if d.get("FUHX_API_KEY"):
        FUHX_API_KEY = d["FUHX_API_KEY"]
    if d.get("NAGORIKPAY_API_KEY"):
        NAGORIKPAY_API_KEY = d["NAGORIKPAY_API_KEY"]
    if d.get("NAGORIKPAY_WEBHOOK_SECRET"):
        NAGORIKPAY_WEBHOOK_SECRET = d["NAGORIKPAY_WEBHOOK_SECRET"]
    if d.get("INSTANT_PRICE"):
        try:
            DEFAULT_INSTANT_PRICE = int(d["INSTANT_PRICE"])
        except Exception:
            pass
    if d.get("GROUP_USERNAME"):
        GROUP_USERNAME = d["GROUP_USERNAME"].lstrip("@")
    if d.get("GROUP_ADMIN"):
        try:
            GROUP_ADMIN = int(d["GROUP_ADMIN"])
        except Exception:
            pass


_load_fuhx_txt()

# Render / hosting Environment Variables take priority over fuhx.txt.
# If an environment variable is absent or empty, keep the value loaded from fuhx.txt.
def _load_environment_variables():
    global BOT_TOKEN, ADMIN_IDS, FUHX_API_KEY
    global NAGORIKPAY_API_KEY, NAGORIKPAY_WEBHOOK_SECRET, DEFAULT_INSTANT_PRICE
    global GROUP_USERNAME, GROUP_ADMIN

    value = os.environ.get("BOT_TOKEN", "").strip()
    if value:
        BOT_TOKEN = value

    value = os.environ.get("ADMIN_IDS", "").strip()
    if value:
        try:
            ADMIN_IDS = [int(x.strip()) for x in value.split(",") if x.strip()]
        except ValueError:
            print("WARNING: ADMIN_IDS must be comma-separated numeric Telegram IDs.")

    for env_name, global_name in (
        ("FUHX_API_KEY", "FUHX_API_KEY"),
        ("NAGORIKPAY_API_KEY", "NAGORIKPAY_API_KEY"),
        ("NAGORIKPAY_WEBHOOK_SECRET", "NAGORIKPAY_WEBHOOK_SECRET"),
    ):
        value = os.environ.get(env_name, "").strip()
        if value:
            globals()[global_name] = value

    value = os.environ.get("INSTANT_PRICE", "").strip()
    if value:
        try:
            DEFAULT_INSTANT_PRICE = int(value)
        except ValueError:
            print("WARNING: INSTANT_PRICE must be a whole number.")

    value = os.environ.get("GROUP_USERNAME", "").strip()
    if value:
        GROUP_USERNAME = value.lstrip("@")

    value = os.environ.get("GROUP_ADMIN", "").strip()
    if value:
        try:
            GROUP_ADMIN = int(value)
        except ValueError:
            print("WARNING: GROUP_ADMIN must be a numeric Telegram ID.")


_load_environment_variables()


def _missing_modules():
    a = []
    for b, c in (("telebot", "pyTelegramBotAPI"),
                               ("requests", "requests"),
                               ("aiohttp", "aiohttp")):
        if b in sys.modules:
            continue
        try:
            if importlib.util.find_spec(b) is None:
                a.append(c)
        except Exception:
            a.append(c)
    return a


def _install_command(a):
    return "pip install " + " ".join(a)


_MISS = _missing_modules()
if _MISS:
    print("=" * 60)
    print("এই module গুলো লাগবে / Missing modules: " + ", ".join(_MISS))
    print("একবার এই কমান্ডটি চালান / Run once:")
    print("  " + _install_command(_MISS))
    print("যদি error দেয় তাহলে / If that errors:")
    print("  " + _install_command(["--break-system-packages"] + _MISS))
    print("তারপর আবার চালান / Then run again.")
    print("=" * 60)
    sys.exit(1)


import requests
import telebot

try:
    import aiohttp
    from aiohttp import web as aio_web
except Exception:
    aiohttp = None
    aio_web = None


FUHX_BASE = "https://fuhx.shop/api/public/v1"
BD_TZ = timezone(timedelta(hours=6))


PACKAGES = [
    {"id": "bc732fd6-ed6e-4558-ba0b-718092f3f40c", "name": "220 Likes",
     "website_price": 4, "likes": 220, "days": 0, "kind": "instant"},
    {"id": "bf1a80ce-4ffe-4cef-96ae-d0c0435b0a3f", "name": "8 Day Auto-Like",
     "website_price": 32, "likes": 1760, "days": 8, "kind": "auto"},
    {"id": "0ac9fd2f-6395-40fa-908c-f2a8b3997b0f", "name": "15 Day Auto-Like",
     "website_price": 60, "likes": 3300, "days": 15, "kind": "auto"},
    {"id": "d06ac867-6e9e-4ecd-a0b7-6704267b7b09", "name": "30 Day Auto-Like",
     "website_price": 120, "likes": 6600, "days": 30, "kind": "auto"},
    {"id": "9911dfaa-7fdd-4bf7-aca8-504f30f0c470", "name": "60 Day Auto-Like",
     "website_price": 240, "likes": 13200, "days": 60, "kind": "auto"},
    {"id": "1a3d177b-69f9-40af-9855-05fbf0e3f2ca", "name": "90 Day Auto-Like",
     "website_price": 360, "likes": 19800, "days": 90, "kind": "auto"},
]
INSTANT_PACKAGE = PACKAGES[0]
PACKAGE_BY_ID = {a["id"]: a for a in PACKAGES}
CUSTOM_MIN_DAYS = 7
CUSTOM_MAX_DAYS = 30


def _custom_pkg(a):
    try:
        b = int(a)
    except Exception:
        return None
    if b < CUSTOM_MIN_DAYS or b > CUSTOM_MAX_DAYS:
        return None
    return {"id": "c%d" % b, "name": "Custom %d Day Auto-Like" % b,
            "website_price": b * 4, "likes": b * 220, "days": b,
            "kind": "custom"}

ADD_MIN = 20
ADD_MAX = 50000


def log(a):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), a), flush=True)


_BOLD_SRC = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
_BOLD_DST = ("𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙"
             "𝐚𝐛𝐜𝐝𝐞𝐟𝐠𝐡𝐢𝐣𝐤𝐥𝐦𝐧𝐨𝐩𝐪𝐫𝐬𝐭𝐮𝐯𝐰𝐱𝐲𝐳"
             "𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗")
_BOLD_MAP = str.maketrans(_BOLD_SRC, _BOLD_DST)


def B(a):
    return str(a).translate(_BOLD_MAP)


def _bold(a):
    b = str(a or "")
    if not b.strip():
        return b
    return "<b>" + b.replace("<b>", "").replace("</b>", "") + "</b>"


def fmt_time(a):
    try:
        return datetime.fromtimestamp(int(a), BD_TZ).strftime("%d %b, %I:%M %p")
    except Exception:
        return "-"


def valid_uid(a):
    b = str(a or "").strip()
    return bool(re.fullmatch(r"\d{5,16}", b))


DATA_DIR = os.getenv("RESELLER_DATA_DIR",
                     os.path.dirname(os.path.abspath(__file__)))
USERS_FILE = os.path.join(DATA_DIR, "users.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
PAYMENTS_FILE = os.path.join(DATA_DIR, "payments.json")

STORE_LOCK = threading.RLock()


_CORRUPT = set()


def _load_json(a, b):
    try:
        with open(a, "r", encoding="utf-8") as c:
            d = json.load(c)
        return d if isinstance(d, dict) else b
    except FileNotFoundError:
        return b
    except Exception:
        try:
            with open(a + ".bak", "r", encoding="utf-8") as c:
                d = json.load(c)
            if isinstance(d, dict):
                log("WARNING: %s corrupt — loaded .bak backup instead." % a)
                return d
        except Exception:
            pass
        _CORRUPT.add(a)
        log("WARNING: %s is corrupt and no backup works — NOT overwriting "
            "it. Delete or fix the file, then restart." % a)
        return b


def _save_json(a, b):
    if a in _CORRUPT:
        log("ERROR: refusing to overwrite corrupt %s" % a)
        return
    try:
        if os.path.exists(a):


            with open(a, "r", encoding="utf-8") as c:
                d = json.load(c)
            if isinstance(d, dict):
                shutil.copyfile(a, a + ".bak")
    except Exception:
        pass
    e = a + ".tmp"
    with open(e, "w", encoding="utf-8") as c:
        json.dump(b, c, ensure_ascii=False, indent=2)
    os.replace(e, a)


DEFAULT_PREMIUM_EMOJI_IDS = {
    "like": "6129805465476929485", "box": "5433811242135331842",
    "money": "6089117655438990048", "wallet": "6150059526222516756",
    "history": "5334882760735598374", "user": "5373012449597335010",
    "gift": "6131660826924292492", "shield": "5251203410396458957",
    "users": "5372926953978341366", "card": "6129926111108275647",
    "mega": "6129433877791382400", "key": "5330115548900501467",
    "star": "6334867575217850170", "check": "6129812419028982717",
    "cross": "5210952531676504517", "clock": "5413704112220949842",
    "trophy": "6156436440260549720",
}


DEFAULT_SETTINGS = {
    "instant_price": DEFAULT_INSTANT_PRICE,
    "referral_enabled": False,
    "referral_bonus": 2,
    "premium_emoji": False,
    "premium_emoji_ids": dict(DEFAULT_PREMIUM_EMOJI_IDS),
    "np_key": "",
    "np_secret": "",
}

USERS = _load_json(USERS_FILE, {})
SETTINGS = _load_json(SETTINGS_FILE, {})
for _k, _v in DEFAULT_SETTINGS.items():
    SETTINGS.setdefault(_k, _v)
PAYMENTS = _load_json(PAYMENTS_FILE, {})


def save_users():
    with STORE_LOCK:
        _save_json(USERS_FILE, USERS)


def save_settings():
    with STORE_LOCK:
        _save_json(SETTINGS_FILE, SETTINGS)


def save_payments():
    with STORE_LOCK:
        _save_json(PAYMENTS_FILE, PAYMENTS)


_PE_IDS = SETTINGS.get("premium_emoji_ids")
if not isinstance(_PE_IDS, dict):
    _PE_IDS = {}
    SETTINGS["premium_emoji_ids"] = _PE_IDS
_PE_NEW = False
for _k, _v in DEFAULT_PREMIUM_EMOJI_IDS.items():
    if _k not in _PE_IDS:
        _PE_IDS[_k] = _v
        _PE_NEW = True
if _PE_NEW:
    save_settings()


def settings_get(a, b=None):
    return SETTINGS.get(a, b)


def get_user(a):
    b = str(a)
    with STORE_LOCK:
        c = USERS.get(b)
        if c is None:
            c = {"balance": 0, "total_spent": 0, "total_likes": 0,
                 "orders": [], "ref_by": None, "ref_count": 0,
                 "ref_earned": 0, "first_order_done": False,
                 "memberships": [], "name": ""}
            USERS[b] = c
            save_users()
        return c


NORMAL_EMOJI = {
    "like": "⚡", "box": "📦", "money": "💰", "wallet": "👛",
    "history": "📜", "user": "👤", "gift": "🎁", "shield": "🛡",
    "users": "👥", "card": "💳", "mega": "📣", "key": "🔑",
    "star": "✨", "check": "✅", "cross": "❌", "back": "⬅️",
    "clock": "⏰", "trophy": "🏆",
}


def emj(a):
    b = NORMAL_EMOJI.get(a, "•")
    if settings_get("premium_emoji"):
        c = settings_get("premium_emoji_ids") or {}
        d = c.get(a)
        if d:
            return '<tg-emoji emoji-id="%s">%s</tg-emoji>' % (d, b)
    return b


def instant_price():
    try:
        return int(settings_get("instant_price", DEFAULT_INSTANT_PRICE))
    except Exception:
        return DEFAULT_INSTANT_PRICE


def price_for(a, b=None):
    c = instant_price() if b is None else int(b)
    return int(round(float(a) * c / 4.0))


def package_prices():
    return [(a, price_for(a["website_price"])) for a in PACKAGES]


def build_like_url(a, b, c=None, d=None):
    e = {"uid": str(a), "key": b}
    if d:
        e["day"] = int(d)
    elif c:
        e["package"] = c
    return FUHX_BASE + "/like?" + urllib.parse.urlencode(e)


def build_membership_url(a, b=None, c=False):
    d = {"key": a}
    if b:
        d["uid"] = str(b)
    if c:
        d["all"] = "1"
    return FUHX_BASE + "/membership?" + urllib.parse.urlencode(d)


def build_refund_url(a, b, c=False):
    d = {"key": a, "uid": str(b)}
    if c:
        d["preview"] = "1"
    return FUHX_BASE + "/refund?" + urllib.parse.urlencode(d)


_API_LOCK = threading.Lock()
_API_LAST = [0.0]


def _http_request(a, b, c=30):
    with _API_LOCK:
        d = 3.0 - (time.time() - _API_LAST[0])
        if d > 0:
            time.sleep(d)
        _API_LAST[0] = time.time()
    if a == "GET":
        e = requests.get(b, timeout=c)
    else:
        e = requests.post(b, timeout=c)
    try:
        f = e.json()
    except Exception:
        f = {}
    return e.status_code, (f if isinstance(f, dict) else {})


def call_like(a, b=None, c=None, d=None):
    c = c or FUHX_API_KEY
    e = build_like_url(a, c, b, d)
    f, g = _http_request("GET", e, c=120)
    g["_http"] = f
    return g


def call_membership(a=None, b=False, c=None):
    c = c or FUHX_API_KEY
    d = build_membership_url(c, b=a, c=b)
    e, f = _http_request("GET", d, c=30)
    f["_http"] = e
    return f


def call_refund(a, b=False, c=None):
    c = c or FUHX_API_KEY
    d = build_refund_url(c, a, c=b)
    e, f = _http_request("GET", d, c=30)
    f["_http"] = e
    return f


def _status_of(a):
    try:
        return int(a.get("status"))
    except Exception:
        return 0


INFO_API_URL = "https://apis.topuphunt.com/api/game-id-checker"


INFO_DEVICES = [
    ('Mozilla/5.0 (Linux; Android 13; SM-G991B Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0.6360.220 Mobile Safari/537.36',
     '"Android WebView";v="120", "Chromium";v="120", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; SM-G996B Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/121.0.6363.221 Mobile Safari/537.36',
     '"Android WebView";v="121", "Chromium";v="121", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; SM-G998B Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/122.0.6366.222 Mobile Safari/537.36',
     '"Android WebView";v="122", "Chromium";v="122", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; SM-S901E Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/123.0.6369.223 Mobile Safari/537.36',
     '"Android WebView";v="123", "Chromium";v="123", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; SM-S906E Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6372.224 Mobile Safari/537.36',
     '"Android WebView";v="124", "Chromium";v="124", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; SM-S908E Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/125.0.6375.225 Mobile Safari/537.36',
     '"Android WebView";v="125", "Chromium";v="125", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; SM-S911B Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/126.0.6378.226 Mobile Safari/537.36',
     '"Android WebView";v="126", "Chromium";v="126", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; SM-S916B Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/127.0.6381.227 Mobile Safari/537.36',
     '"Android WebView";v="127", "Chromium";v="127", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; SM-S918B Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/128.0.6384.228 Mobile Safari/537.36',
     '"Android WebView";v="128", "Chromium";v="128", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; SM-S921B Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/129.0.6387.229 Mobile Safari/537.36',
     '"Android WebView";v="129", "Chromium";v="129", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; SM-S926B Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/130.0.6390.230 Mobile Safari/537.36',
     '"Android WebView";v="130", "Chromium";v="130", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; SM-S928B Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/131.0.6393.231 Mobile Safari/537.36',
     '"Android WebView";v="131", "Chromium";v="131", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; SM-A546E Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/132.0.6396.232 Mobile Safari/537.36',
     '"Android WebView";v="132", "Chromium";v="132", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; SM-A556E Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/133.0.6399.233 Mobile Safari/537.36',
     '"Android WebView";v="133", "Chromium";v="133", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; SM-A536E Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0.6360.220 Mobile Safari/537.36',
     '"Android WebView";v="120", "Chromium";v="120", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; SM-A346E Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/121.0.6363.221 Mobile Safari/537.36',
     '"Android WebView";v="121", "Chromium";v="121", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; SM-A146P Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/122.0.6366.222 Mobile Safari/537.36',
     '"Android WebView";v="122", "Chromium";v="122", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; SM-M346B Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/123.0.6369.223 Mobile Safari/537.36',
     '"Android WebView";v="123", "Chromium";v="123", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; SM-F946B Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6372.224 Mobile Safari/537.36',
     '"Android WebView";v="124", "Chromium";v="124", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; SM-F731B Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/125.0.6375.225 Mobile Safari/537.36',
     '"Android WebView";v="125", "Chromium";v="125", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; Pixel 7 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/127.0.6381.227 Mobile Safari/537.36',
     '"Android WebView";v="127", "Chromium";v="127", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; Pixel 7 Pro Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/128.0.6384.228 Mobile Safari/537.36',
     '"Android WebView";v="128", "Chromium";v="128", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; Pixel 7a Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/129.0.6387.229 Mobile Safari/537.36',
     '"Android WebView";v="129", "Chromium";v="129", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; Pixel 8 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/130.0.6390.230 Mobile Safari/537.36',
     '"Android WebView";v="130", "Chromium";v="130", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; Pixel 8 Pro Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/131.0.6393.231 Mobile Safari/537.36',
     '"Android WebView";v="131", "Chromium";v="131", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; Pixel 6 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/122.0.6366.222 Mobile Safari/537.36',
     '"Android WebView";v="122", "Chromium";v="122", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; Pixel 6a Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/123.0.6369.223 Mobile Safari/537.36',
     '"Android WebView";v="123", "Chromium";v="123", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; Pixel 5 Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/118.0.6354.218 Mobile Safari/537.36',
     '"Android WebView";v="118", "Chromium";v="118", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 10; Redmi Note 7 Build/QKQ1.190910.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/149.0.6447.249 Mobile Safari/537.36',
     '"Android WebView";v="149", "Chromium";v="149", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; 22111317I Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/122.0.6366.222 Mobile Safari/537.36',
     '"Android WebView";v="122", "Chromium";v="122", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; 23021RAAEG Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/123.0.6369.223 Mobile Safari/537.36',
     '"Android WebView";v="123", "Chromium";v="123", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; 2201117TG Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/118.0.6354.218 Mobile Safari/537.36',
     '"Android WebView";v="118", "Chromium";v="118", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 11; 2109119DG Build/RKQ1.211119.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.6348.216 Mobile Safari/537.36',
     '"Android WebView";v="116", "Chromium";v="116", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 11; M2101K6G Build/RKQ1.211119.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/115.0.6345.215 Mobile Safari/537.36',
     '"Android WebView";v="115", "Chromium";v="115", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; 2312DRA50G Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6372.224 Mobile Safari/537.36',
     '"Android WebView";v="124", "Chromium";v="124", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; 23129RAA4G Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/125.0.6375.225 Mobile Safari/537.36',
     '"Android WebView";v="125", "Chromium";v="125", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 10; M2012K11AG Build/QKQ1.190910.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/114.0.6342.214 Mobile Safari/537.36',
     '"Android WebView";v="114", "Chromium";v="114", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; 22041219G Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/119.0.6357.219 Mobile Safari/537.36',
     '"Android WebView";v="119", "Chromium";v="119", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; 2201116PG Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/118.0.6354.218 Mobile Safari/537.36',
     '"Android WebView";v="118", "Chromium";v="118", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; 2210132G Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/121.0.6363.221 Mobile Safari/537.36',
     '"Android WebView";v="121", "Chromium";v="121", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; 23049PCD8G Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/126.0.6378.226 Mobile Safari/537.36',
     '"Android WebView";v="126", "Chromium";v="126", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; 23122PCD1G Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/127.0.6381.227 Mobile Safari/537.36',
     '"Android WebView";v="127", "Chromium";v="127", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 11; M2102J20SG Build/RKQ1.211119.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/117.0.6351.217 Mobile Safari/537.36',
     '"Android WebView";v="117", "Chromium";v="117", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; 2201122G Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/122.0.6366.222 Mobile Safari/537.36',
     '"Android WebView";v="122", "Chromium";v="122", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; 23053RN02Y Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/123.0.6369.223 Mobile Safari/537.36',
     '"Android WebView";v="123", "Chromium";v="123", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 10; M2006C3LG Build/QKQ1.190910.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/113.0.6339.213 Mobile Safari/537.36',
     '"Android WebView";v="113", "Chromium";v="113", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 11; M2101K9AG Build/RKQ1.211119.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.6348.216 Mobile Safari/537.36',
     '"Android WebView";v="116", "Chromium";v="116", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; 23030RA60G Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/123.0.6369.223 Mobile Safari/537.36',
     '"Android WebView";v="123", "Chromium";v="123", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; Nord Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/118.0.6354.218 Mobile Safari/537.36',
     '"Android WebView";v="118", "Chromium";v="118", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; CPH2609 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6372.224 Mobile Safari/537.36',
     '"Android WebView";v="124", "Chromium";v="124", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; CPH2449 Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0.6360.220 Mobile Safari/537.36',
     '"Android WebView";v="120", "Chromium";v="120", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; CPH2381 Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/121.0.6363.221 Mobile Safari/537.36',
     '"Android WebView";v="121", "Chromium";v="121", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; CPH2413 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/125.0.6375.225 Mobile Safari/537.36',
     '"Android WebView";v="125", "Chromium";v="125", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; CPH2451 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6372.224 Mobile Safari/537.36',
     '"Android WebView";v="124", "Chromium";v="124", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; CPH2611 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/128.0.6384.228 Mobile Safari/537.36',
     '"Android WebView";v="128", "Chromium";v="128", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 11; KB2003 Build/RKQ1.211119.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/115.0.6345.215 Mobile Safari/537.36',
     '"Android WebView";v="115", "Chromium";v="115", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; CPH2487 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6372.224 Mobile Safari/537.36',
     '"Android WebView";v="124", "Chromium";v="124", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; CPH2525 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/126.0.6378.226 Mobile Safari/537.36',
     '"Android WebView";v="126", "Chromium";v="126", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; CPH2467 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/122.0.6366.222 Mobile Safari/537.36',
     '"Android WebView";v="122", "Chromium";v="122", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; CPH2385 Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0.6360.220 Mobile Safari/537.36',
     '"Android WebView";v="120", "Chromium";v="120", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; CPH2333 Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/119.0.6357.219 Mobile Safari/537.36',
     '"Android WebView";v="119", "Chromium";v="119", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; CPH2423 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/123.0.6369.223 Mobile Safari/537.36',
     '"Android WebView";v="123", "Chromium";v="123", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; CPH2663 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/128.0.6384.228 Mobile Safari/537.36',
     '"Android WebView";v="128", "Chromium";v="128", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; CPH2569 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/127.0.6381.227 Mobile Safari/537.36',
     '"Android WebView";v="127", "Chromium";v="127", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; V2247 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/122.0.6366.222 Mobile Safari/537.36',
     '"Android WebView";v="122", "Chromium";v="122", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; V2302 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/123.0.6369.223 Mobile Safari/537.36',
     '"Android WebView";v="123", "Chromium";v="123", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; V2318 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/125.0.6375.225 Mobile Safari/537.36',
     '"Android WebView";v="125", "Chromium";v="125", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; V2220 Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0.6360.220 Mobile Safari/537.36',
     '"Android WebView";v="120", "Chromium";v="120", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 11; V2120 Build/RKQ1.211119.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/115.0.6345.215 Mobile Safari/537.36',
     '"Android WebView";v="115", "Chromium";v="115", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; V2337 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/128.0.6384.228 Mobile Safari/537.36',
     '"Android WebView";v="128", "Chromium";v="128", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; V2205 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6372.224 Mobile Safari/537.36',
     '"Android WebView";v="124", "Chromium";v="124", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; V2145 Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/119.0.6357.219 Mobile Safari/537.36',
     '"Android WebView";v="119", "Chromium";v="119", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; RMX3763 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6372.224 Mobile Safari/537.36',
     '"Android WebView";v="124", "Chromium";v="124", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; RMX3710 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/122.0.6366.222 Mobile Safari/537.36',
     '"Android WebView";v="122", "Chromium";v="122", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; RMX3551 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/123.0.6369.223 Mobile Safari/537.36',
     '"Android WebView";v="123", "Chromium";v="123", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; RMX3663 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/127.0.6381.227 Mobile Safari/537.36',
     '"Android WebView";v="127", "Chromium";v="127", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; RMX3700 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6372.224 Mobile Safari/537.36',
     '"Android WebView";v="124", "Chromium";v="124", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; RMX3491 Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0.6360.220 Mobile Safari/537.36',
     '"Android WebView";v="120", "Chromium";v="120", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; RMX3393 Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/119.0.6357.219 Mobile Safari/537.36',
     '"Android WebView";v="119", "Chromium";v="119", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; RMX3841 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/128.0.6384.228 Mobile Safari/537.36',
     '"Android WebView";v="128", "Chromium";v="128", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; X6815 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/123.0.6369.223 Mobile Safari/537.36',
     '"Android WebView";v="123", "Chromium";v="123", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; X6716 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6372.224 Mobile Safari/537.36',
     '"Android WebView";v="124", "Chromium";v="124", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; X6525 Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0.6360.220 Mobile Safari/537.36',
     '"Android WebView";v="120", "Chromium";v="120", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; X6833B Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/127.0.6381.227 Mobile Safari/537.36',
     '"Android WebView";v="127", "Chromium";v="127", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; X669 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/125.0.6375.225 Mobile Safari/537.36',
     '"Android WebView";v="125", "Chromium";v="125", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; X680 Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/119.0.6357.219 Mobile Safari/537.36',
     '"Android WebView";v="119", "Chromium";v="119", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; KI5k Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6372.224 Mobile Safari/537.36',
     '"Android WebView";v="124", "Chromium";v="124", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; KJ5 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/123.0.6369.223 Mobile Safari/537.36',
     '"Android WebView";v="123", "Chromium";v="123", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; CK7n Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0.6360.220 Mobile Safari/537.36',
     '"Android WebView";v="120", "Chromium";v="120", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; LG7n Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/125.0.6375.225 Mobile Safari/537.36',
     '"Android WebView";v="125", "Chromium";v="125", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; BG6 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/122.0.6366.222 Mobile Safari/537.36',
     '"Android WebView";v="122", "Chromium";v="122", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; CL6 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/128.0.6384.228 Mobile Safari/537.36',
     '"Android WebView";v="128", "Chromium";v="128", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; XT2343 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6372.224 Mobile Safari/537.36',
     '"Android WebView";v="124", "Chromium";v="124", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; XT2335 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/123.0.6369.223 Mobile Safari/537.36',
     '"Android WebView";v="123", "Chromium";v="123", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 13; XT2325 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/125.0.6375.225 Mobile Safari/537.36',
     '"Android WebView";v="125", "Chromium";v="125", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; XT2301 Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0.6360.220 Mobile Safari/537.36',
     '"Android WebView";v="120", "Chromium";v="120", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; XT2233 Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/119.0.6357.219 Mobile Safari/537.36',
     '"Android WebView";v="119", "Chromium";v="119", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 14; XT2403 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/128.0.6384.228 Mobile Safari/537.36',
     '"Android WebView";v="128", "Chromium";v="128", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 10; VOG-L29 Build/QKQ1.190910.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/113.0.6339.213 Mobile Safari/537.36',
     '"Android WebView";v="113", "Chromium";v="113", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 11; ASUS_I006D Build/RKQ1.211119.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.6348.216 Mobile Safari/537.36',
     '"Android WebView";v="116", "Chromium";v="116", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; TA-1418 Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/119.0.6357.219 Mobile Safari/537.36',
     '"Android WebView";v="119", "Chromium";v="119", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 11; LM-G900 Build/RKQ1.211119.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/114.0.6342.214 Mobile Safari/537.36',
     '"Android WebView";v="114", "Chromium";v="114", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 11; SO-51B Build/RKQ1.211119.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/115.0.6345.215 Mobile Safari/537.36',
     '"Android WebView";v="115", "Chromium";v="115", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 12; Pixel 4a Build/SP1A.210812.016; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/118.0.6354.218 Mobile Safari/537.36',
     '"Android WebView";v="118", "Chromium";v="118", "Not)A;Brand";v="24"'),
    ('Mozilla/5.0 (Linux; Android 10; M1908C3JG Build/QKQ1.190910.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/112.0.6336.212 Mobile Safari/537.36',
     '"Android WebView";v="112", "Chromium";v="112", "Not)A;Brand";v="24"'),
]

_INFO_LOCK = threading.Lock()
_INFO_LAST = [0.0]
_INFO_MIN_GAP = 1.0


def _info_headers():
    a, b = random.choice(INFO_DEVICES)
    return {
        "User-Agent": a,
        "Accept": "application/json",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Content-Type": "application/json",
        "sec-ch-ua-platform": '"Android"',
        "sec-ch-ua": b,
        "sec-ch-ua-mobile": "?1",
        "Origin": "https://topuphunt.com",
        "X-Requested-With": "mark.via.gp",
        "Sec-Fetch-Site": "same-site",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
        "Referer": "https://topuphunt.com/",
        "Accept-Language": "en-GB,en-US;q=0.9,en;q=0.8",
    }


def _info_throttle():
    with _INFO_LOCK:
        a = _INFO_MIN_GAP - (time.time() - _INFO_LAST[0])
        if a > 0:
            time.sleep(a)
        _INFO_LAST[0] = time.time()


def call_player_info(a):
    try:
        _info_throttle()
        b = requests.post(INFO_API_URL, json={"playerid": str(a)},
                          headers=_info_headers(), timeout=10)
        c = b.json()
    except Exception:
        return None
    if not isinstance(c, dict):
        return None
    if c.get("error") is True or c.get("msg") != "id_found":
        return None
    d = c.get("data") or {}
    e = d.get("username") if isinstance(d, dict) else None
    if not e or not isinstance(e, str):
        return None
    e = e.strip()
    if not e or e == str(a):
        return None
    return e


def refund_order(a, b, c="error"):
    d = int(b.get("charged", 0) or 0)
    if d > 0:
        a["balance"] = int(a.get("balance", 0) or 0) + d
        a["total_spent"] = max(0, int(a.get("total_spent", 0) or 0) - d)
    b["status"] = "failed"
    b["charged"] = 0
    b["likes"] = 0
    return ("<b>%s Failed</b> (%s)\n\n"
            "৳%d refunded to your balance.\n"
            "Please try again." % (emj("cross"), c, d))


def apply_like_outcome(a, b, c):
    d = _status_of(c)
    e = int(b.get("charged", 0) or 0)
    f = str(b.get("uid", ""))
    if d == 1:
        try:
            g = int(c.get("LikesGivenByAPI") or 0)
        except Exception:
            g = 0
            log("like outcome: bad LikesGivenByAPI %r"
                % (c.get("LikesGivenByAPI"),))
        a["total_likes"] = int(a.get("total_likes", 0) or 0) + g
        b["status"] = "done"
        b["likes"] = g
        b["order_no"] = c.get("OrderNo")
        h = html_lib.escape(str(c.get("PlayerNickname") or "-"))
        return ("<b>%s Likes Sent!</b>\n\n"
                "UID: %s\n"
                "Player: %s\n"
                "Likes sent: %d\n"
                "Charged: ৳%d\n"
                "Balance: ৳%d" % (emj("check"), f, h, g, e,
                                  int(a.get("balance", 0) or 0)))
    if d == 2:

        refund_order(a, b, "already sent today")
        b["status"] = "already_today"
        return ("<b>Already sent today</b>\n\n"
                "This UID already got likes today.\n"
                "৳%d refunded to your balance.\n"
                "Try again after 04:00 AM (Dhaka)." % e)
    if d == 3:
        b["status"] = "pending"
        b["order_no"] = c.get("OrderNo")
        return ("<b>%s Delivery running</b>\n\n"
                "Your likes are being delivered.\n"
                "Do not send again — check Like Use History." % emj("clock"))
    if d == 4:
        a["total_likes"] = int(a.get("total_likes", 0) or 0) + 220
        b["status"] = "done"
        b["likes"] = 220
        b["order_no"] = c.get("OrderNo")
        a.setdefault("memberships", []).append({
            "uid": f,
            "package_id": str(b.get("package_id", "")),
            "order_no": c.get("OrderNo"),
            "created": int(time.time()),
        })
        return ("<b>%s Package Activated!</b>\n\n"
                "UID: %s\n"
                "Package: %s\n"
                "First 220 likes sent now.\n"
                "Then 220/day at 04:30 AM (Dhaka)." % (
                    emj("check"), f, b.get("package", "")))
    i = str(c.get("error") or "delivery_failed")
    return refund_order(a, b, i)


def maybe_credit_referral(a):
    b = None
    with STORE_LOCK:
        c = get_user(a)
        if c.get("first_order_done"):
            return

        c["first_order_done"] = True
        save_users()
        if not settings_get("referral_enabled"):
            return
        d = c.get("ref_by")
        if not d or int(d) == int(a):
            return
        if str(d) not in USERS:
            return
        e = int(settings_get("referral_bonus", 2) or 0)
        f = get_user(int(d))
        f["ref_count"] = int(f.get("ref_count", 0) or 0) + 1
        if e > 0:
            f["balance"] = int(f.get("balance", 0) or 0) + e
            f["ref_earned"] = int(f.get("ref_earned", 0) or 0) + e
            b = (int(d), e)
        save_users()
    if b:
        try:
            bot.send_message(
                b[0],
                _bold("<b>%s Referral bonus!</b>\n\n+৳%d — your friend completed "
                      "their first order." % (emj("gift"), b[1])),
                parse_mode="HTML")
        except Exception:
            pass


def parse_memberships(a):
    b = []
    for c in a.get("Memberships") or []:
        if not isinstance(c, dict):
            continue
        try:
            d = int(c.get("TotalLikes") or 0)
        except Exception:
            d = 0
        try:
            e = int(c.get("DeliveredLikes") or 0)
        except Exception:
            e = 0
        try:
            f = int(c.get("RemainingLikes") or 0)
        except Exception:
            f = 0
        b.append({
            "uid": str(c.get("UID", "")),
            "nickname": str(c.get("PlayerNickname") or "-"),
            "package": str(c.get("Package") or "-"),
            "total": d,
            "delivered": e,
            "remaining": f,
            "per_day": c.get("LikesPerDay"),
            "progress": c.get("ProgressPercent"),
            "days_left": c.get("EstimatedDaysLeft"),
            "status": str(c.get("Status") or ""),
            "order_no": c.get("OrderNo"),
        })
    return b


def format_membership_sections(a, b):
    c = [str(a) for a in b]
    d = {}
    for e in a:
        if e["uid"] in c:
            d.setdefault(e["uid"], []).append(e)
    f = []
    for g in c:
        h = ["<b>UID: %s</b>" % g]
        i = d.get(g) or []
        if not i:
            h.append("No active package.")
        for e in i:
            j = html_lib.escape(e["nickname"])
            h.append(
                "%s — %s\n"
                "Delivered: %d/%d | Left: %d\n"
                "Progress: %s%% | Days left: ~%s\n"
                "Next batch: 04:30 AM (Dhaka) | Status: %s" % (
                    j, e["package"], e["delivered"], e["total"],
                    e["remaining"],
                    e["progress"] if e["progress"] is not None else "-",
                    e["days_left"] if e["days_left"] is not None else "-",
                    e["status"]))
        f.append("\n".join(h))
    if not f:
        return ["<b>My Membership</b>\n\nNo memberships yet.\n"
                "Buy an Auto Like Package first."]
    k = []
    for l in range(0, len(f), 2):
        k.append("<b>My Membership</b>\n\n" + "\n\n".join(f[l:l + 2]))
    return k


def _load_memberships_for_uids(a):
    b = []
    c = 0
    for d in [str(a) for a in a]:
        try:
            f = call_membership(a=d)
        except Exception as e:
            c += 1
            log("membership load failed for UID %s: %s" % (d, e))
            continue
        b.extend(parse_memberships(f))
    return b, c


def user_local_uids(a):
    b = []
    for c in a.get("orders", []):
        d = str(c.get("uid", ""))
        if d and d not in b:
            b.append(d)
    for e in a.get("memberships", []):
        d = str(e.get("uid", ""))
        if d and d not in b:
            b.append(d)
    return b


def refund_preview_text(a, b):
    if _status_of(a) != 1:
        return ("<b>%s Refund not available</b> (%s)\n\n"
                "Nothing to refund for this UID."
                % (emj("cross"), a.get("error", "")))
    c = ["<b>Refund Preview</b>",
             "UID: %s" % b,
             "Likes left: %s" % (a.get("likes_left", "-"),),
             "Refund amount: ৳%s" % (a.get("refundable_amount", "-"),)]
    for d in a.get("packages") or []:
        if isinstance(d, dict):
            c.append("- %s: %s left" % (d.get("Package", ""),
                                            d.get("RemainingLikes", "-")))
    c.append("Confirm to refund now.")
    return "\n".join(c)


def _refund_confirm_keyboard(a, b):
    c = telebot.types.InlineKeyboardMarkup()
    c.row(_ib_btn(
        B("Confirm Refund — ৳%s" % b),
        callback_data="rf:%s:%s" % (a, b)))
    c.row(_ib_btn(
        B("Cancel"), callback_data="cx"))
    return c


def refund_result_text(a):
    if _status_of(a) != 1:
        return ("<b>%s Refund failed</b> (%s)\n\n"
                "Wait 60 seconds and try once."
                % (emj("cross"), a.get("error", "")))
    return ("<b>%s Refund done!</b>\n\n"
            "Refunded: ৳%s\n"
            "Website balance: ৳%s"
            % (emj("check"), a.get("refunded_amount", "-"),
               a.get("new_balance", "-")))


BOT_ID = 0


def ok_to_process(a):
    try:
        b = a.from_user.id if a.from_user else 0
    except Exception:
        return False
    if BOT_ID and b == BOT_ID:
        return False
    c = time.time()
    d = _LAST_MSG.get(b, 0)
    if c - d < _RATE_LIMIT_S:
        return False
    _LAST_MSG[b] = c
    return True


def is_admin(a):
    return int(a) in ADMIN_IDS


try:
    NP_PORT = int(os.getenv("PORT", "8080"))
except Exception:
    NP_PORT = 8080
    log("WARNING: bad PORT value \u2014 using 8080")
NP_PUBLIC_URL = ""
NP_READY = threading.Event()


def _alert_admin(a):
    for b in ADMIN_IDS:
        try:
            bot.send_message(b, _bold(a), parse_mode="HTML")
        except Exception:
            pass


_LAST_NPKEY_ALERT = [0.0]


def _alert_np_key_missing():
    a = time.time()
    if a - _LAST_NPKEY_ALERT[0] < 3600:
        return
    _LAST_NPKEY_ALERT[0] = a
    _alert_admin(
        "<b>Add Money is not set up!</b>\n\n"
        "A user tried to add money but no NagorikPay key is set. "
        "Set it in Admin Panel > NagorikPay Key.")


def np_key():
    return settings_get("np_key") or NAGORIKPAY_API_KEY


def np_secret():
    return settings_get("np_secret") or NAGORIKPAY_WEBHOOK_SECRET


def np_headers():
    return {"API-KEY": np_key(), "Content-Type": "application/json"}


def deposit_marker(a):
    return "bdt:deposit:%s" % a


_TXN_SKIP_SEGMENTS = {"payment", "pay", "checkout", "invoice", "api",
                      "secure-pay", "gateway", "create"}


def txn_candidates(a):
    try:
        b = urllib.parse.urlparse(a or "")
        c = [a for a in b.path.split("/") if a]
        d = [a[0] for a in
                 urllib.parse.parse_qs(b.query).values() if a]
    except Exception:
        return []
    e = []
    for f in list(reversed(c)) + d:
        if (f.lower() not in _TXN_SKIP_SEGMENTS
                and re.fullmatch(r"[A-Za-z0-9_-]{6,64}", f)
                and f not in e):
            e.append(f)
    return e[:3]


def fmt_amount(a):
    return ("%.2f" % a).rstrip("0").rstrip(".")


def np_create_payment(a, b, c, d):
    if not np_key():
        raise RuntimeError("NagorikPay key not set. "
                           "Admin Panel > NagorikPay Key.")
    if not NP_PUBLIC_URL:


        if not NP_READY.wait(timeout=120):
            raise RuntimeError("Payment URL not ready yet (tunnel starting). "
                               "Try again in a minute.")
    e = {
        "cus_name": c or "Telegram User",
        "cus_email": os.getenv("CUSTOMER_EMAIL", "customer@example.com"),
        "amount": fmt_amount(d),
        "success_url": NP_PUBLIC_URL + "/success",
        "cancel_url": NP_PUBLIC_URL + "/cancel",
        "webhook_url": NP_PUBLIC_URL + "/webhook",
        "metadata": {"order_id": a, "user_id": int(b)},
    }
    f = requests.post(NAGORIKPAY_API_BASE + "/create", json=e,
                      headers=np_headers(), timeout=30)
    g = f.json()
    h = g.get("payment_url") if isinstance(g, dict) else None
    if not h:
        raise RuntimeError("Gateway error: %s" % (g,))
    return h


def np_verify(a):
    try:
        b = requests.post(NAGORIKPAY_API_BASE + "/verify",
                          json={"transaction_id": a},
                          headers=np_headers(), timeout=30)
        c = b.json()
        return c if isinstance(c, dict) else {}
    except Exception:
        return {}


def credit_payment(a, b, c):
    if int(c) <= 0:
        return ("unknown", None, 0, False)
    with STORE_LOCK:
        d = PAYMENTS.get(a)
        if not d:
            return ("unknown", None, 0, False)
        e = get_user(d["user"])
        f = e.get("credited_payments") or []
        if a in f or d.get("credited"):
            return ("duplicate", d["user"], 0, False)
        g = d.get("status") == "cancelled"
        e["balance"] = int(e.get("balance", 0) or 0) + int(c)
        f.append(a)
        e["credited_payments"] = f
        save_users()
        d["credited"] = True
        d["status"] = "paid_after_cancel" if g else "paid"
        d["txn"] = b
        save_payments()
        return ("ok", d["user"], int(c), g)


def process_transaction(a):
    if not a:
        return None
    b = np_verify(a)
    if str(b.get("status", "")).upper() != "COMPLETED":
        return None
    c = b.get("metadata") or {}
    if isinstance(c, str):
        try:
            c = json.loads(c)
        except Exception:
            c = {}
    d = c.get("order_id")
    if not d:
        _alert_admin(
            "<b>Payment with no order id!</b>\n\n"
            "Gateway says COMPLETED for txn %s but sent no order_id. "
            "Check the gateway dashboard." % a)
        return b
    try:
        e = int(float(b.get("amount", 0)))
    except Exception:
        e = 0
    f = PAYMENTS.get(d)
    if not f:
        _alert_admin(
            "<b>Paid but no payment record!</b>\n\n"
            "Gateway says COMPLETED for txn %s (৳%d) but payment %s "
            "is not in this bot. Check the gateway dashboard."
            % (a, e, d))
        return b
    g = int(f.get("amount", 0) or 0)
    if e <= 0:
        _alert_admin(
            "<b>Payment verify has no amount!</b>\n\n"
            "Txn %s for payment %s (expected ৳%d) verified COMPLETED "
            "but returned no amount. NOT credited — check the gateway."
            % (a, d, g))
        return b
    h = min(e, g) if g > 0 else e
    if g > 0 and e != g:
        _alert_admin(
            "<b>Payment amount mismatch!</b>\n\n"
            "Txn %s for payment %s: gateway says ৳%d, expected ৳%d. "
            "Credited ৳%d (the smaller amount)."
            % (a, d, e, g, h))
    i = credit_payment(d, a, h)
    if i[0] == "ok":
        j, k, l = i[1], i[2], i[3]
        try:
            bot.send_message(
                j,
                _bold("<b>%s Payment Done</b>\n\n"
                      "৳%d added to your balance.\n"
                      "Balance: ৳%d" % (emj("check"), k,
                                        int(get_user(j).get("balance", 0) or 0))),
                parse_mode="HTML")
        except Exception:
            pass
        if l:
            _alert_admin(
                "<b>Paid after cancel — credited.</b>\n\n"
                "Payment %s (৳%d) was cancelled in Telegram but the "
                "gateway completed it, so it was credited to user %s."
                % (d, k, j))
    elif i[0] == "unknown":
        _alert_admin(
            "<b>Paid but no payment record!</b>\n\n"
            "Gateway says COMPLETED for txn %s (৳%d) but payment %s "
            "is not in this bot." % (a, h, d))
    return b


def signature_ok(a, b, c):
    if not a or not b or not np_secret():
        return False
    d = "sha256=" + hmac.new(
        np_secret().encode(), a.encode() + b"." + c,
        hashlib.sha256).hexdigest()
    return hmac.compare_digest(d, b)


def _drain_pipe(a):
    try:
        for b in a:
            pass
    except Exception:
        pass


def _np_tunnel_thread():
    global NP_PUBLIC_URL
    if not shutil.which("cloudflared"):
        if os.environ.get("PREFIX", "").startswith("/data/data/com.termux"):
            log("cloudflared not found — Add Money needs it. "
                "Run: pkg install cloudflared")
        else:
            log("cloudflared not found — Add Money needs it. "
                "Run: curl -L -o /usr/local/bin/cloudflared "
                "https://github.com/cloudflare/cloudflared/releases/latest/"
                "download/cloudflared-linux-amd64 && chmod +x "
                "/usr/local/bin/cloudflared")
        return
    while True:
        try:
            a = subprocess.Popen(
                ["cloudflared", "tunnel", "--url",
                 "http://localhost:%d" % NP_PORT,
                 "--no-autoupdate", "--protocol", "http2"],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                text=True)
            b = None
            for c in a.stderr:
                d = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", c)
                if d:
                    b = d.group(0)
                    break
            if not b:
                a.terminate()
                time.sleep(10)
                continue
            threading.Thread(target=_drain_pipe, args=(a.stderr,),
                             daemon=True).start()
            NP_PUBLIC_URL = b
            NP_READY.set()
            log("Public payment URL: %s" % b)
            a.wait()
            NP_PUBLIC_URL = ""
            NP_READY.clear()
            log("Tunnel died — relaunching in 10s... (pending payments "
                "keep their stored txn ids; the poller will still verify "
                "them)")
            time.sleep(10)
        except Exception as e:
            log("Tunnel error: %s" % e)
            time.sleep(10)


def _np_poller_thread():
    while True:
        time.sleep(20)
        try:
            a = int(time.time())
            for b, c in list(PAYMENTS.items()):
                if c.get("status") not in ("pending", "cancelled"):
                    continue
                if a - int(c.get("created", 0) or 0) > 600:
                    continue
                d = c.get("txn_candidates") or []
                if not d:


                    d = txn_candidates(c.get("payment_url") or "")
                    if d:
                        c["txn_candidates"] = d
                        save_payments()
                for f in d:
                    if process_transaction(f):
                        break
            g = False
            for b, c in list(PAYMENTS.items()):
                if (c.get("status") == "pending"
                        and a - int(c.get("created", 0) or 0) > 600):
                    c["status"] = "expired"
                    g = True
            if g:
                save_payments()
        except Exception as e:
            log("poller error: %s" % e)


def _np_server_thread():
    if aio_web is None:
        log("aiohttp not installed — payments disabled. "
            "pip install aiohttp")
        return
    import asyncio

    async def webhook(a):
        b = await a.read()
        if not signature_ok(
                a.headers.get("X-NagorikPay-Timestamp", ""),
                a.headers.get("X-NagorikPay-Signature", ""), b):
            return aio_web.Response(status=401, text="invalid signature")
        c = {a: b[0] for a, b in
                  urllib.parse.parse_qs(b.decode(errors="ignore")).items()}
        if c.get("status", "").lower() == "completed":
            threading.Thread(
                target=process_transaction,
                args=(c.get("transactionId", ""),),
                daemon=True).start()
        return aio_web.Response(text="ok")

    async def success(a):
        b = a.query.get("transactionId", "")
        if b:
            threading.Thread(target=process_transaction, args=(b,),
                             daemon=True).start()
        return aio_web.Response(text="Payment Done",
                                content_type="text/plain")

    async def cancel(a):
        return aio_web.Response(text="Payment Cancelled",
                                content_type="text/plain")

    async def health(a):
        return aio_web.Response(text="ok")

    a = aio_web.Application()
    a.router.add_post("/webhook", webhook)
    a.router.add_get("/success", success)
    a.router.add_get("/cancel", cancel)
    a.router.add_get("/health", health)
    b = asyncio.new_event_loop()
    asyncio.set_event_loop(b)
    c = aio_web.AppRunner(a)
    try:
        b.run_until_complete(c.setup())
        b.run_until_complete(
            aio_web.TCPSite(c, "0.0.0.0", NP_PORT).start())
    except Exception as e:
        log("Payment server failed to start on port %d (%s) \u2014 "
            "payments disabled. Set PORT to a free port."
            % (NP_PORT, e))
        return
    log("Payment server listening on 0.0.0.0:%d" % NP_PORT)
    threading.Thread(target=_np_tunnel_thread, daemon=True).start()
    b.run_forever()


bot = telebot.TeleBot(BOT_TOKEN if BOT_TOKEN else "0:PLACEHOLDER")


BTN_LIKE = B("220 Like")
BTN_PACKAGE = B("Auto Like Package")
BTN_ADDMONEY = B("Add Money")
BTN_BALANCE = B("Balance")
BTN_HISTORY = B("Like Use History")
BTN_MEMBERSHIP = B("My Membership")
BTN_REFER = B("Refer & Earn")
BTN_ADMIN = B("Admin Panel")
BTN_USERS = B("Users")
BTN_REFUND = B("Memberships / Refund")
BTN_BROADCAST = B("Broadcast")
BTN_PRICE = B("Set 220 Like Price")
BTN_NPKEY = B("NagorikPay Key")
BTN_REFER_ADMIN = B("Refer & Earn (Admin)")
BTN_PREMIUM = B("Premium Emoji")
BTN_BACK = B("Back")


_LEGACY_BTN = {
    "⚡ " + BTN_LIKE: BTN_LIKE,
    "📦 " + BTN_PACKAGE: BTN_PACKAGE,
    "💰 " + BTN_ADDMONEY: BTN_ADDMONEY,
    "👛 " + BTN_BALANCE: BTN_BALANCE,
    "📜 " + BTN_HISTORY: BTN_HISTORY,
    "👤 " + BTN_MEMBERSHIP: BTN_MEMBERSHIP,
    "🎁 " + BTN_REFER: BTN_REFER,
    "🛡 " + BTN_ADMIN: BTN_ADMIN,
    "👥 " + BTN_USERS: BTN_USERS,
    "💳 " + BTN_REFUND: BTN_REFUND,
    "📣 " + BTN_BROADCAST: BTN_BROADCAST,
    "💰 " + BTN_PRICE: BTN_PRICE,
    "🔑 " + BTN_NPKEY: BTN_NPKEY,
    "⚙️ " + B("Refer & Earn"): BTN_REFER_ADMIN,
    "✨ " + BTN_PREMIUM: BTN_PREMIUM,
    "⬅️ " + BTN_BACK: BTN_BACK,
}

_state = {}


_IN_FLIGHT = set()
_IN_FLIGHT_LOCK = threading.Lock()


_LAST_TOGGLE = {}
_TOGGLE_DEBOUNCE_S = 2.0


_RATE_LIMIT_S = 1.5
_LAST_MSG = {}


def _in_flight_acquire(a):
    with _IN_FLIGHT_LOCK:
        if a in _IN_FLIGHT:
            return False
        _IN_FLIGHT.add(a)
        return True


def _in_flight_release(a):
    with _IN_FLIGHT_LOCK:
        _IN_FLIGHT.discard(a)


def _disable_confirm_keyboard(a):
    try:
        bot.edit_message_reply_markup(a.message.chat.id,
                                      a.message.message_id,
                                      reply_markup=None)
    except Exception:
        pass


def _toggle_debounced(a):
    b = time.time()
    c = _LAST_TOGGLE.get(a, 0)
    if b - c < _TOGGLE_DEBOUNCE_S:
        return True
    _LAST_TOGGLE[a] = b
    return False


def _btn_icon(a):
    if not a or not settings_get("premium_emoji"):
        return None
    b = settings_get("premium_emoji_ids") or {}
    return b.get(a) if isinstance(b, dict) else None


def _kb_btn(a, b=None, c=None):
    d = _btn_icon(c)
    try:
        if d and b:
            return telebot.types.KeyboardButton(a, icon_custom_emoji_id=d, style=b)
    except TypeError:
        pass
    try:
        if b:
            return telebot.types.KeyboardButton(a, style=b)
    except TypeError:
        pass
    try:
        if d:
            return telebot.types.KeyboardButton(a, icon_custom_emoji_id=d)
    except TypeError:
        pass
    return telebot.types.KeyboardButton(a)


def _ib_btn(a, callback_data=None, url=None):
    b = None
    c = None
    if callback_data:
        if callback_data.startswith(("lk:", "pc:", "ab:")):
            b = "success"
        elif callback_data.startswith(("pk:", "bc:")):
            b = "primary"
        elif callback_data.startswith(("rf:", "db:", "px:")):
            b = "danger"
        if callback_data.startswith(("lk:", "pc:")):
            c = "check"
        elif callback_data.startswith("pk:"):
            c = "box"
        elif callback_data.startswith("bc:"):
            c = "mega"
        elif callback_data.startswith(("rf:", "ab:", "db:", "rb:")):
            c = "money"
        elif callback_data.startswith("px:") or callback_data == "cx":
            c = "cross"
        elif callback_data.startswith("ao:"):
            c = "history"
        elif callback_data.startswith("am:"):
            c = "user"
        elif callback_data == "rt":
            c = "gift"
        elif callback_data in ("pt", "pe"):
            c = "star"
    elif url:
        b = "success"
        c = "card"
    d = _btn_icon(c)
    try:
        if d and b:
            return telebot.types.InlineKeyboardButton(a, callback_data=callback_data, url=url, icon_custom_emoji_id=d, style=b)
    except TypeError:
        pass
    try:
        if b:
            return telebot.types.InlineKeyboardButton(a, callback_data=callback_data, url=url, style=b)
    except TypeError:
        pass
    try:
        if d:
            return telebot.types.InlineKeyboardButton(a, callback_data=callback_data, url=url, icon_custom_emoji_id=d)
    except TypeError:
        pass
    return telebot.types.InlineKeyboardButton(a, callback_data=callback_data, url=url)


def _kb(a):
    b = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
    for c in a:
        b.row(*[_kb_btn(*d) if isinstance(d, tuple) else _kb_btn(d)
                for d in c])
    return b


def user_keyboard(a):
    b = [[(BTN_LIKE, "primary", "like"), (BTN_PACKAGE, "primary", "box")],
            [(BTN_ADDMONEY, "success", "money"), (BTN_BALANCE, None, "wallet")],
            [(BTN_HISTORY, None, "history"), (BTN_MEMBERSHIP, None, "user")]]
    if settings_get("referral_enabled"):
        b.append([(BTN_REFER, "primary", "gift")])
    if is_admin(a):
        b.append([(BTN_ADMIN, None, "shield")])
    return _kb(b)


def admin_keyboard():
    return _kb([[(BTN_USERS, None, "users"), (BTN_REFUND, "danger", "card")],
                [(BTN_BROADCAST, "primary", "mega")],
                [(BTN_PRICE, None, "money"), (BTN_NPKEY, None, "key")],
                [(BTN_REFER_ADMIN, None, "gift"), (BTN_PREMIUM, None, "star")],
                [(BTN_BACK, None, None)]])


def _send(a, b, c=None):
    bot.send_message(a, _bold(b), parse_mode="HTML",
                     reply_markup=c,
                     disable_web_page_preview=True)


def _bot_username():
    try:
        return bot.get_me().username or ""
    except Exception:
        return ""


def _set_state(a, b, **c):
    d = {"step": b}
    d.update(c)
    _state[int(a)] = d


def _clear_state(a):
    _state.pop(int(a), None)


@bot.message_handler(commands=["start"])
def on_start(a):
    if not ok_to_process(a):
        return
    b = a.from_user.id
    c = get_user(b)
    d = (a.from_user.first_name or "").strip()
    g = False
    if d and c.get("name") != d:
        c["name"] = d
        g = True
    e = (a.text or "").split()
    if len(e) > 1 and e[1].startswith("ref_"):
        try:
            f = int(e[1][4:])
        except Exception:
            f = 0
        if f and f != b and not c.get("ref_by"):
            c["ref_by"] = f
            g = True
    if g:
        save_users()
    _clear_state(b)
    _send(b,
          "<b>Welcome!</b> %s\n\n"
          "Buy Free Fire likes — instant or auto package.\n"
          "ফ্রি ফায়ার লাইক কিনুন — instant বা auto package।" % emj("like"),
          c=user_keyboard(b))


@bot.message_handler(commands=["cancel"])
def on_cancel(a):
    if not ok_to_process(a):
        return
    _clear_state(a.from_user.id)
    _send(a.from_user.id, "Cancelled. / বাতিল হয়েছে।",
          c=user_keyboard(a.from_user.id))


def _known_order_nos(a):
    b = set()
    for c in a.get("orders", []):
        if c.get("order_no") is not None:
            b.add(str(c.get("order_no")))
    for d in a.get("memberships", []):
        if d.get("order_no") is not None:
            b.add(str(d.get("order_no")))
    return b


def _probe_membership_for_order(a, b, c):
    d = str(b.get("uid", ""))
    e = b.get("order_no")
    f = _known_order_nos(a)
    if e is not None:
        f.discard(str(e))
    for g in parse_memberships(c):
        if g["uid"] != d or g["delivered"] <= 0:
            continue
        h = g.get("order_no")
        if h is None:
            continue
        if e is not None and str(h) == str(e):
            return g
        if str(h) in f:
            continue
        return g
    return None


def _handle_order_exception(a, b, c, d, f):
    log("order exception for %s (%s): %s" % (c.get("uid"), f, d))
    if f == "package":
        try:
            g = call_membership(a=str(c.get("uid")))
            h = _probe_membership_for_order(b, c, g)
            if h:
                i = int(h["delivered"])
                with STORE_LOCK:
                    c["status"] = "done"
                    c["likes"] = i
                    c["order_no"] = h.get("order_no")
                    b["total_likes"] = int(b.get("total_likes", 0) or 0) + i
                    b.setdefault("memberships", []).append({
                        "uid": str(c.get("uid")),
                        "package_id": str(c.get("package_id", "")),
                        "order_no": h.get("order_no"),
                        "created": int(time.time()),
                    })
                    save_users()
                maybe_credit_referral(a)
                return ("<b>%s Likes Sent!</b>\n\n"
                        "UID: %s\n"
                        "Likes sent: %d\n"
                        "Charged: ৳%d\n"
                        "Balance: ৳%d" % (emj("check"), c.get("uid"),
                                          i,
                                          int(c.get("charged", 0) or 0),
                                          int(b.get("balance", 0) or 0)))
        except Exception as e:
            log("membership cross-check failed for %s: %s"
                % (c.get("uid"), e))
    with STORE_LOCK:
        c["status"] = "unknown"
        save_users()
    _alert_admin(
        "<b>Order status unknown!</b>\n\n"
        "User %s, UID %s, %s, ৳%d — the /like call failed (%s) and "
        "delivery could not be confirmed. The charge is HELD, not "
        "refunded. Please check and refund manually if needed."
        % (a, c.get("uid"), c.get("package", ""),
           int(c.get("charged", 0) or 0), d))
    return ("<b>Delivery status unknown</b>\n\n"
            "Your order may have gone through, so ৳%d was NOT refunded "
            "automatically. The admin will check it — please do not "
            "send again." % int(c.get("charged", 0) or 0))


def _do_instant_like(a, b, c=None):
    with STORE_LOCK:
        d = get_user(a)
        c = int(c) if c else price_for(4)
        if int(d.get("balance", 0) or 0) < c:
            return ("<b>%s Insufficient balance</b>\n\n"
                    "220 Like costs ৳%d. Add Money first."
                    % (emj("cross"), c))
        d["balance"] = int(d.get("balance", 0) or 0) - c
        d["total_spent"] = int(d.get("total_spent", 0) or 0) + c
        f = {"time": int(time.time()), "uid": b, "kind": "instant",
                 "package": "220 Likes", "package_id": INSTANT_PACKAGE["id"],
                 "likes": 0, "charged": c, "status": "processing",
                 "order_no": None}
        d["orders"].append(f)
        save_users()
    try:
        g = call_like(b)
    except Exception as e:
        return _handle_order_exception(a, d, f, e, "instant")
    try:
        with STORE_LOCK:
            h = apply_like_outcome(d, f, g)
            save_users()
    except Exception as e:
        return _handle_order_exception(a, d, f, e, "instant")
    if f.get("status") == "done":
        maybe_credit_referral(a)
    return h


def _ask_like_uid(a):
    _set_state(a.from_user.id, "like_uid")
    _send(a.from_user.id,
          "Send the Free Fire UID (5-16 digits).\n"
          "ফ্রি ফায়ার UID পাঠান।\n\n"
          "Price: ৳%d — 220 likes, instant." % price_for(4))


def _confirm_like_keyboard(a):
    b = price_for(4)
    c = telebot.types.InlineKeyboardMarkup()
    c.row(_ib_btn(
        B("Confirm — ৳%d" % b),
        callback_data="lk:%s:%d" % (a, b)))
    c.row(_ib_btn(
        B("Cancel"), callback_data="cx"))
    return c


def _package_list_keyboard():
    a = telebot.types.InlineKeyboardMarkup()
    for b, c in package_prices():
        if b["kind"] == "instant":
            continue
        a.row(_ib_btn(
            B("%s — %d likes — ৳%d" % (b["name"], b["likes"], c)),
            callback_data="pk:%s" % b["id"]))
    a.row(_ib_btn(
        B("Custom Days (7-30 days)"), callback_data="pk:custom"))
    return a


def _do_package_order(a, b, c, d=None):
    with STORE_LOCK:
        f = get_user(a)
        d = int(d) if d else price_for(c["website_price"])
        if int(f.get("balance", 0) or 0) < d:
            return ("<b>%s Insufficient balance</b>\n\n"
                    "%s costs ৳%d. Add Money first."
                    % (emj("cross"), c["name"], d))
        f["balance"] = int(f.get("balance", 0) or 0) - d
        f["total_spent"] = int(f.get("total_spent", 0) or 0) + d
        g = {"time": int(time.time()), "uid": b, "kind": "package",
                 "package": c["name"], "package_id": c["id"],
                 "likes": 0, "charged": d, "status": "processing",
                 "order_no": None}
        f["orders"].append(g)
        save_users()
    try:
        if c.get("kind") == "custom":
            h = call_like(b, d=c["days"])
        else:
            h = call_like(b, b=c["id"])
    except Exception as e:
        return _handle_order_exception(a, f, g, e, "package")
    try:
        with STORE_LOCK:
            i = apply_like_outcome(f, g, h)
            save_users()
    except Exception as e:
        return _handle_order_exception(a, f, g, e, "package")
    if g.get("status") == "done":
        maybe_credit_referral(a)
    return i


def _confirm_package_keyboard(a, b):
    c = price_for(a["website_price"])
    d = telebot.types.InlineKeyboardMarkup()
    d.row(_ib_btn(
        B("Confirm — ৳%d" % c),
        callback_data="pc:%s:%s:%d" % (a["id"], b, c)))
    d.row(_ib_btn(
        B("Cancel"), callback_data="cx"))
    return d


def _start_add_money(a, b):
    if not np_key():
        _alert_np_key_missing()
        return ("<b>%s Payments not set up yet</b>\n\n"
                "Please contact the admin." % emj("cross")), None
    c = get_user(a)
    d = c.get("name") or "Telegram User"
    f = "np" + secrets.token_hex(6)
    PAYMENTS[f] = {"user": int(a), "amount": int(b),
                            "status": "pending", "created": int(time.time()),
                            "payment_url": "", "txn": None,
                            "credited": False}
    save_payments()
    try:
        g = np_create_payment(f, a, d, b)
    except Exception as e:
        PAYMENTS[f]["status"] = "failed"
        save_payments()
        log("create payment failed for %s: %s" % (f, e))
        return ("<b>%s Payment failed</b>\n\n"
                "Please try again in a minute."
                % emj("cross")), None
    PAYMENTS[f]["payment_url"] = g
    PAYMENTS[f]["txn_candidates"] = txn_candidates(g)
    save_payments()
    h = telebot.types.InlineKeyboardMarkup()
    h.row(_ib_btn(
        B("Pay Now"), url=g))
    h.row(_ib_btn(
        B("Cancel"), callback_data="px:%s" % f))
    return ("<b>%s Add Money — ৳%d</b>\n\n"
            "Tap Pay Now to pay. Link valid 10 minutes.\n"
            "Pay Now চাপুন — 10 মিনিটের মধ্যে।"
            % (emj("money"), int(b))), h


def _balance_text(a):
    b = get_user(a)
    return ("<b>%s Balance</b>\n\n"
            "Balance: ৳%d\n"
            "Total spent: ৳%d\n"
            "Total likes received: %d"
            % (emj("wallet"), int(b.get("balance", 0) or 0),
               int(b.get("total_spent", 0) or 0),
               int(b.get("total_likes", 0) or 0)))


def _history_text(a, b=10):
    c = get_user(a)
    d = list(c.get("orders", []))[-b:]
    e = ["<b>%s Like Use History</b>" % emj("history")]
    if not d:
        e.append("No orders yet.")
        return "\n\n".join(e)
    for f, g in enumerate(reversed(d), 1):
        e.append("%d. %s — UID %s — %d likes — ৳%d — %s" % (
            f, fmt_time(g.get("time", 0)), g.get("uid", "-"),
            int(g.get("likes", 0) or 0), int(g.get("charged", 0) or 0),
            g.get("status", "-")))
    return "\n".join(e)


def _refer_text(a):
    b = get_user(a)
    c = _bot_username()
    d = ("https://t.me/%s?start=ref_%d" % (c, a)) if c\
        else "Share your link after the bot username is set."
    e = sorted(USERS.items(),
                 key=lambda a: int((a[1] or {}).get("ref_count", 0) or 0),
                 reverse=True)[:10]
    f = ["<b>%s Refer &amp; Earn</b>" % emj("gift"),
             "Your link: %s" % d,
             "Referrals: %d | Earned: ৳%d" % (
                 int(b.get("ref_count", 0) or 0),
                 int(b.get("ref_earned", 0) or 0)),
             "Bonus: ৳%d per friend (on their first order)." % (
                 int(settings_get("referral_bonus", 2) or 0)),
             "",
             "<b>%s Leaderboard — Top Referrers</b>" % emj("trophy")]
    g = 0
    for h, i in e:
        if int((i or {}).get("ref_count", 0) or 0) <= 0:
            continue
        g += 1
        f.append("%d. %s \u2014 %d referrals" % (
            g, html_lib.escape(str(
                (i or {}).get("name") or ("User " + str(h)))),
            int((i or {}).get("ref_count", 0) or 0)))
    if g == 0:
        f.append("No referrers yet.")
    return "\n".join(f)


@bot.message_handler(func=lambda a: True, content_types=["text"])
def on_text(a):
    if not ok_to_process(a):
        return
    b = a.from_user.id
    c = get_user(b)
    d = (a.from_user.first_name or "").strip()
    if d and c.get("name") != d:
        c["name"] = d
        save_users()
    f = (a.text or "").strip()
    f = _LEGACY_BTN.get(f, f)
    if f.startswith("/"):
        return


    if is_admin(b):
        if _admin_text(a, f):
            return
    if f == BTN_LIKE:
        _ask_like_uid(a)
        return
    if f == BTN_PACKAGE:
        _set_state(b, "pkg_pick")
        _send(b, "<b>%s Auto Like Package</b>\n\nPick a package:"
              % emj("box"), c=_package_list_keyboard())
        return
    if f == BTN_ADDMONEY:
        _set_state(b, "add_amount")
        _send(b,
              "Send the amount (৳%d – ৳%d).\nটাকার পরিমাণ পাঠান।"
              % (ADD_MIN, ADD_MAX))
        return
    if f == BTN_BALANCE:
        _clear_state(b)
        _send(b, _balance_text(b))
        return
    if f == BTN_HISTORY:
        _clear_state(b)
        _send(b, _history_text(b))
        return
    if f == BTN_MEMBERSHIP:
        _clear_state(b)
        _send(b, "<b>Loading your memberships...</b>")
        g = user_local_uids(c)
        if not g:
            _send(b, "<b>My Membership</b>\n\nNo memberships yet.\n"
                  "Buy an Auto Like Package first.")
            return
        h, i = _load_memberships_for_uids(g)
        if i and not h:
            _send(b, "<b>%s Failed</b> — could not load memberships. "
                  "Try again." % emj("cross"))
            return
        j = format_membership_sections(h, g)
        for k in j:
            try:
                _send(b, k)
            except Exception as e:
                log("membership send failed for %s: %s" % (b, e))
            time.sleep(0.3)
        if i:
            _send(b, "Some memberships could not be loaded \u2014 try again.")
        return
    if f == BTN_REFER:
        _clear_state(b)
        if not settings_get("referral_enabled"):
            _send(b, "Refer &amp; Earn is off right now.")
            return
        _send(b, _refer_text(b))
        return
    if f == BTN_ADMIN:
        if not is_admin(b):
            return
        _clear_state(b)
        _send(b, "<b>%s Admin Panel</b>" % emj("shield"),
              c=admin_keyboard())
        return

    l = _state.get(b)
    if l:
        _handle_state_text(a, l, f)
        return
    _send(b, "Use the buttons below. / নিচের বাটন ব্যবহার করুন।",
          c=user_keyboard(b))


def _handle_state_text(a, b, c):
    d = a.from_user.id
    e = b.get("step")
    if e == "like_uid":
        if not valid_uid(c):
            _send(d, "Invalid UID — send 5-16 digits only.")
            return
        _clear_state(d)
        try:
            f = call_player_info(c)
        except Exception:
            f = None
        g = ("Player: %s\n" % html_lib.escape(f)) if f else ""
        _send(d,
              "<b>220 Like — ৳%d</b>\n\nUID: %s\n%s\nConfirm?"
              % (price_for(4), c, g),
              c=_confirm_like_keyboard(c))
        return
    if e == "pkg_custom_days":
        try:
            h = int(c)
        except Exception:
            _send(d, "Send a number from 7 to 30.\n"
                  "7 থেকে 30 এর মধ্যে একটা সংখ্যা লিখো।")
            return
        if h < CUSTOM_MIN_DAYS or h > CUSTOM_MAX_DAYS:
            _send(d, "Days must be 7 to 30.\n"
                  "দিন 7 থেকে 30 এর মধ্যে হতে হবে।")
            return
        _set_state(d, "pkg_uid", pkg="custom", days=h)
        _send(d, "Send the Free Fire UID for Custom %d Day Auto-Like "
              "(5-16 digits).\n%d likes, ৳%d."
              % (h, h * 220, price_for(h * 4)))
        return
    if e == "pkg_uid":
        h = PACKAGE_BY_ID.get(b.get("pkg"))
        if not h and b.get("pkg") == "custom":
            h = _custom_pkg(b.get("days"))
        if not h:
            _clear_state(d)
            _send(d, "Package expired — pick again.")
            return
        if not valid_uid(c):
            _send(d, "Invalid UID — send 5-16 digits only.")
            return
        _clear_state(d)
        try:
            f = call_player_info(c)
        except Exception:
            f = None
        g = ("Player: %s\n" % html_lib.escape(f)) if f else ""
        _send(d,
              "<b>%s — ৳%d</b>\n\nUID: %s\n%s%d likes, first 220 now, "
              "then 220/day at 04:30 AM (Dhaka).\n\nConfirm?"
              % (h["name"], price_for(h["website_price"]),
                 c, g, h["likes"]),
              c=_confirm_package_keyboard(h, c))
        return
    if e == "add_amount":
        try:
            i = int(c)
        except Exception:
            _send(d, "Send a number only (৳%d – ৳%d)."
                  % (ADD_MIN, ADD_MAX))
            return
        if i < ADD_MIN or i > ADD_MAX:
            _send(d, "Amount must be ৳%d – ৳%d."
                  % (ADD_MIN, ADD_MAX))
            return
        _clear_state(d)
        _send(d, "Creating payment link...")
        j, k = _start_add_money(d, i)
        _send(d, j, c=k)
        return
    if is_admin(d):
        _admin_state_text(a, b, c)
        return
    _clear_state(d)
    _send(d, "Use the buttons below. / নিচের বাটন ব্যবহার করুন।",
          c=user_keyboard(d))


def _admin_user_card(a):
    b = USERS.get(str(a))
    if not b:
        return None, None
    c = ("<b>%s User %s</b>\n\n"
            "Name: %s\n"
            "Balance: ৳%d\n"
            "Total spent: ৳%d\n"
            "Orders: %d\n"
            "Referrals: %d (earned ৳%d)"
            % (emj("user"), a, html_lib.escape(str(b.get("name") or "-")),
               int(b.get("balance", 0) or 0),
               int(b.get("total_spent", 0) or 0),
               len(b.get("orders", [])),
               int(b.get("ref_count", 0) or 0),
               int(b.get("ref_earned", 0) or 0)))
    d = telebot.types.InlineKeyboardMarkup()
    d.row(_ib_btn(
        B("Add Balance"), callback_data="ab:%s" % a),
        _ib_btn(
        B("Deduct Balance"), callback_data="db:%s" % a))
    d.row(_ib_btn(
        B("Orders"), callback_data="ao:%s" % a),
        _ib_btn(
        B("Memberships"), callback_data="am:%s" % a))
    return c, d


def _admin_text(a, b):
    c = a.from_user.id
    if b == BTN_USERS:
        _set_state(c, "admin_search")
        _send(c, "Send the user's Telegram ID.")
        return True
    if b == BTN_REFUND:
        _set_state(c, "admin_refund_uid")
        _send(c, "Send the UID to refund (membership refund).")
        return True
    if b == BTN_BROADCAST:
        _set_state(c, "admin_broadcast")
        _send(c, "Send the broadcast message (sent to all users).")
        return True
    if b == BTN_PRICE:
        _set_state(c, "admin_price")
        _send(c, "Current 220 Like price: ৳%d\nSend the new price."
              % instant_price())
        return True
    if b == BTN_NPKEY:
        _set_state(c, "admin_np_key")
        _send(c, "Send the NagorikPay API key.")
        return True
    if b == BTN_REFER_ADMIN:
        _clear_state(c)
        d = bool(settings_get("referral_enabled"))
        e = telebot.types.InlineKeyboardMarkup()
        e.row(_ib_btn(
            B("Refer & Earn: %s" % ("ON" if d else "OFF")),
            callback_data="rt"))
        e.row(_ib_btn(
            B("Set bonus (now ৳%d)" % int(settings_get("referral_bonus", 2) or 0)),
            callback_data="rb"))
        _send(c,
              "<b>%s Refer &amp; Earn</b>\n\n"
              "OFF = button hidden from users.\n"
              "Bonus is paid on the friend's first order."
              % emj("gift"), c=e)
        return True
    if b == BTN_PREMIUM:
        _clear_state(c)
        d = bool(settings_get("premium_emoji"))
        e = telebot.types.InlineKeyboardMarkup()
        e.row(_ib_btn(
            B("Premium Emoji: %s" % ("ON" if d else "OFF")),
            callback_data="pt"))
        e.row(_ib_btn(
            B("Set emoji IDs"), callback_data="pe"))
        _send(c,
              "<b>%s Premium Emoji</b>\n\n"
              "Default OFF = normal emoji in messages, plain buttons.\n"
              "ON = custom emoji in messages and buttons (ids built in).\n"
              "Paste ids below to change any of them."
              % emj("star"), c=e)
        return True
    if b == BTN_BACK:
        _clear_state(c)
        _send(c, "Back to user panel.",
              c=user_keyboard(c))
        return True
    return False


def _admin_state_text(a, b, c):
    d = a.from_user.id
    e = b.get("step")
    if e == "admin_search":
        try:
            f = int(c)
        except Exception:
            _send(d, "Send a Telegram ID (numbers only).")
            return
        _clear_state(d)
        g, h = _admin_user_card(f)
        if not g:
            _send(d, "User %d not found." % f)
            return
        _send(d, g, c=h)
        return
    if e == "admin_edit_balance":
        f = b.get("target")
        i = b.get("mode")
        try:
            j = int(c)
        except Exception:
            _send(d, "Send a number only.")
            return
        if j <= 0:
            _send(d, "Send a positive number.")
            return
        _clear_state(d)


        with STORE_LOCK:
            k = get_user(f)
            if i == "add":
                k["balance"] = int(k.get("balance", 0) or 0) + j
            else:
                k["balance"] = max(
                    0, int(k.get("balance", 0) or 0) - j)
            l = k["balance"]
            save_users()
        if i == "add":
            _send(d, "Added ৳%d to %s. New balance: ৳%d."
                  % (j, f, l))
        else:
            _send(d, "Deducted ৳%d from %s. New balance: ৳%d."
                  % (j, f, l))
        return
    if e == "admin_refund_uid":
        if not valid_uid(c):
            _send(d, "Invalid UID — send 5-16 digits only.")
            return
        _send(d, "Checking refund...")
        try:
            m = call_refund(c, b=True)
        except Exception:
            _send(d, "<b>%s Failed</b> — could not check refund. "
                  "Try again." % emj("cross"))
            return
        _clear_state(d)
        if _status_of(m) != 1:
            _send(d, refund_preview_text(m, c))
            return
        _send(d, refund_preview_text(m, c),
              c=_refund_confirm_keyboard(
                  c, m.get("refundable_amount", "-")))
        return
    if e == "admin_broadcast":
        _set_state(d, "admin_broadcast_confirm", text=c)
        h = telebot.types.InlineKeyboardMarkup()
        h.row(_ib_btn(
            B("Send to %d users" % len(USERS)),
            callback_data="bc:yes"))
        h.row(_ib_btn(
            B("Cancel"), callback_data="cx"))
        _send(d,
              "<b>Broadcast preview</b>\n\n%s\n\nSend this to %d users?"
              % (html_lib.escape(c), len(USERS)), c=h)
        return
    if e == "admin_broadcast_confirm":

        _clear_state(d)
        _send(d, "Broadcast cancelled — send the message again from "
              "the Broadcast button.", c=user_keyboard(d))
        return
    if e == "admin_price":
        try:
            n = int(c)
        except Exception:
            _send(d, "Send a number only.")
            return
        if n < 1:
            _send(d, "Price must be ৳1 or more.")
            return
        _clear_state(d)
        SETTINGS["instant_price"] = n
        save_settings()
        _send(d,
              "220 Like price set to ৳%d.\n"
              "Packages now: 8-day ৳%d, 15-day ৳%d, 30-day ৳%d, "
              "60-day ৳%d, 90-day ৳%d."
              % (n, price_for(32, n), price_for(60, n),
                 price_for(120, n), price_for(240, n),
                 price_for(360, n)))
        return
    if e == "admin_np_key":
        _set_state(d, "admin_np_secret", key=c.strip())
        _send(d, "Now send the NagorikPay webhook secret.")
        return
    if e == "admin_np_secret":
        _clear_state(d)
        SETTINGS["np_key"] = b.get("key", "").strip()
        SETTINGS["np_secret"] = c.strip()
        save_settings()
        _send(d,
              "<b>%s NagorikPay saved.</b>\n\n"
              "Add Money is live now — no restart needed."
              % emj("check"))
        return
    if e == "admin_ref_bonus":
        try:
            o = int(c)
        except Exception:
            _send(d, "Send a number only.")
            return
        if o < 0:
            _send(d, "Bonus cannot be negative.")
            return
        _clear_state(d)
        SETTINGS["referral_bonus"] = o
        save_settings()
        _send(d, "Referral bonus set to ৳%d." % o)
        return
    if e == "admin_pe_ids":
        _clear_state(d)
        p = {}
        q = []
        for r in c.splitlines():
            if ":" not in r:
                continue
            s, t = r.split(":", 1)
            s = s.strip()
            t = t.strip()
            if s not in NORMAL_EMOJI or not t:
                continue


            if t.isdigit() and 10 <= len(t) <= 25:
                p[s] = t
            else:
                q.append(s)
        u = SETTINGS.get("premium_emoji_ids") or {}
        if not isinstance(u, dict):
            u = {}
        u.update(p)
        SETTINGS["premium_emoji_ids"] = u
        save_settings()
        a = "Saved %d premium emoji id(s)." % len(p)
        if q:
            a += " Rejected (not numeric ids): " + ", ".join(q)
        _send(d, a)
        return
    _clear_state(d)
    _send(d, "Use the buttons below.",
          c=user_keyboard(d))


@bot.callback_query_handler(func=lambda a: True)
def on_callback(a):
    try:
        if not ok_to_process(a):
            return
    except Exception:
        return
    b = a.from_user.id
    c = a.data or ""
    try:
        bot.answer_callback_query(a.id)
    except Exception:
        pass

    if c == "cx":
        _clear_state(b)
        try:
            bot.edit_message_text(_bold("Cancelled. / বাতিল হয়েছে।"),
                                  a.message.chat.id,
                                  a.message.message_id,
                                  parse_mode="HTML")
        except Exception:
            pass
        return

    if c.startswith("lk:"):
        try:
            d, f, g = c.split(":", 2)
            g = int(g)
        except Exception:
            f, g = c[3:], None
        if g is not None and g != price_for(4):
            _send(b, "Price changed — 220 Like is now ৳%d. Confirm again?"
                  % price_for(4), c=_confirm_like_keyboard(f))
            return
        h = ("lk", b, f)
        if not _in_flight_acquire(h):
            return
        try:
            _disable_confirm_keyboard(a)
            i = _do_instant_like(b, f, c=g)
        finally:
            _in_flight_release(h)
        _send(b, i)
        return

    if c.startswith("pk:"):
        if c[3:] == "custom":
            _set_state(b, "pkg_custom_days")
            _send(b, "How many days? Send a number from 7 to 30.\n"
                  "কত দিন? 7 থেকে 30 এর মধ্যে লিখো।\n\n"
                  "220 likes/day, ৳%d/day, first 220 now."
                  % price_for(4))
            return
        j = PACKAGE_BY_ID.get(c[3:])
        if not j:
            _send(b, "Package not found.")
            return
        _set_state(b, "pkg_uid", pkg=j["id"])
        _send(b, "Send the Free Fire UID for %s (5-16 digits)."
              % j["name"])
        return

    if c.startswith("pc:"):
        k = c.split(":")
        try:
            if len(k) == 4:
                l, f = k[1], k[2]
                g = int(k[3])
            elif len(k) == 3:
                l, f = k[1], k[2]
                g = None
            else:
                raise ValueError("bad pc data")
        except Exception:
            _send(b, "Bad order — try again.")
            return
        j = PACKAGE_BY_ID.get(l)
        if not j and l.startswith("c") and l[1:].isdigit():
            j = _custom_pkg(l[1:])
        if not j:
            _send(b, "Package not found.")
            return
        if g is not None and g != price_for(j["website_price"]):
            _send(b, "Price changed — %s is now ৳%d. Confirm again?"
                  % (j["name"], price_for(j["website_price"])),
                  c=_confirm_package_keyboard(j, f))
            return
        h = ("pc", b, l, f)
        if not _in_flight_acquire(h):
            return
        try:
            _disable_confirm_keyboard(a)
            i = _do_package_order(b, f, j, d=g)
        finally:
            _in_flight_release(h)
        _send(b, i)
        return

    if c.startswith("px:"):
        h = c[3:]
        m = PAYMENTS.get(h)
        if m and m.get("user") != b:
            return
        if m and m.get("status") == "pending":
            m["status"] = "cancelled"
            save_payments()
            i = "Payment cancelled. No charge."
        elif m and m.get("status") in ("paid", "paid_after_cancel"):


            i = ("Already paid — ৳%s credited."
                    % m.get("amount", "-"))
        else:
            i = "Payment cancelled. No charge."
        try:
            bot.edit_message_text(_bold(i),
                                  a.message.chat.id,
                                  a.message.message_id,
                                  parse_mode="HTML")
        except Exception:
            _send(b, i)
        return

    if c.startswith("rf:"):
        if not is_admin(b):
            return
        k = c.split(":")
        f = k[1] if len(k) > 1 else ""
        n = None
        if len(k) > 2 and k[2] != "":
            try:
                n = float(k[2])
            except Exception:
                n = None
        if not valid_uid(f):
            return
        h = ("rf", b, f)
        if not _in_flight_acquire(h):
            return
        try:
            _disable_confirm_keyboard(a)


            try:
                o = call_refund(f, b=True)
            except Exception:
                _send(b, "<b>%s Failed</b> — try again."
                      % emj("cross"))
                return
            if _status_of(o) != 1:
                _send(b, refund_preview_text(o, f))
                return
            try:
                p = float(o.get("refundable_amount"))
            except Exception:
                p = None
            if (n is not None and p is not None
                    and abs(p - n) >= 0.01):
                _send(b, refund_preview_text(o, f)
                      + "\n\nAmount changed since your preview — "
                        "confirm the new amount.",
                      c=_refund_confirm_keyboard(
                          f, o.get("refundable_amount", "-")))
                return
            try:
                q = call_refund(f, b=False)
            except Exception:
                _send(b, "<b>%s Failed</b> — try again."
                      % emj("cross"))
                return
            _send(b, refund_result_text(q))
        finally:
            _in_flight_release(h)
        return

    if c.startswith("ab:") or c.startswith("db:"):
        if not is_admin(b):
            return
        try:
            r = int(c[3:])
        except Exception:
            return
        if str(r) not in USERS:
            _send(b, "User %d not found." % r)
            return
        s = "add" if c.startswith("ab:") else "deduct"
        _set_state(b, "admin_edit_balance", target=r, mode=s)
        _send(b, "Send the amount to %s for user %d."
              % ("add" if s == "add" else "deduct", r))
        return

    if c.startswith("ao:"):
        if not is_admin(b):
            return
        try:
            r = int(c[3:])
        except Exception:
            return
        _send(b, _history_text(r))
        return

    if c.startswith("am:"):
        if not is_admin(b):
            return
        try:
            r = int(c[3:])
        except Exception:
            return
        t = USERS.get(str(r))
        if not t:
            _send(b, "User %d not found." % r)
            return
        _send(b, "<b>Loading memberships...</b>")
        u = user_local_uids(t)
        if not u:
            _send(b, "No memberships for this user yet.")
            return
        v, w = _load_memberships_for_uids(u)
        if w and not v:
            _send(b, "<b>%s Failed</b> — try again." % emj("cross"))
            return
        for x in format_membership_sections(v, u):
            try:
                _send(b, x)
            except Exception as e:
                log("membership send failed for %s: %s" % (b, e))
            time.sleep(0.3)
        if w:
            _send(b, "Some memberships could not be loaded \u2014 try again.")
        return

    if c == "bc:yes":
        if not is_admin(b):
            return
        y = _state.get(b) or {}
        if y.get("step") != "admin_broadcast_confirm":
            _send(b, "Broadcast expired — send it again from the "
                  "Broadcast button.")
            return
        i = y.get("text", "")
        _clear_state(b)
        try:
            bot.edit_message_text(_bold("Broadcast sending..."),
                                  a.message.chat.id,
                                  a.message.message_id,
                                  parse_mode="HTML")
        except Exception:
            pass
        z = 0
        aa = 0
        for r in list(USERS.keys()):
            try:


                bot.send_message(int(r), _bold(html_lib.escape(i)),
                                 parse_mode="HTML")
                z += 1
            except Exception as e:
                aa += 1
                if "429" in str(e) or "Too Many Requests" in str(e):
                    time.sleep(10)
            time.sleep(0.05)
        _send(b, "Broadcast done. Sent: %d, failed: %d." % (z, aa))
        return

    if c == "rt":
        if not is_admin(b):
            return
        if _toggle_debounced("rt"):
            return
        SETTINGS["referral_enabled"] = not bool(
            settings_get("referral_enabled"))
        save_settings()
        _send(b, "Refer & Earn is now %s."
              % ("ON ✅ — button shows in user panel."
                 if SETTINGS["referral_enabled"]
                 else "OFF ❌ — button hidden."))
        return

    if c == "rb":
        if not is_admin(b):
            return
        _set_state(b, "admin_ref_bonus")
        _send(b, "Send the referral bonus amount in taka "
              "(now ৳%d)."
              % int(settings_get("referral_bonus", 2) or 0))
        return

    if c == "pt":
        if not is_admin(b):
            return
        if _toggle_debounced("pt"):
            return
        SETTINGS["premium_emoji"] = not bool(settings_get("premium_emoji"))
        save_settings()
        _send(b, "Premium Emoji is now %s."
              % ("ON ✨" if SETTINGS["premium_emoji"] else "OFF"))
        return

    if c == "pe":
        if not is_admin(b):
            return
        _set_state(b, "admin_pe_ids")
        _send(b,
              "Paste premium emoji ids to change, one per line, like:\n"
              "like:5368324175945113714\n"
              "money:5368324175945113715\n\n"
              "Names you can use: %s"
              % ", ".join(sorted(NORMAL_EMOJI.keys())))
        return


def _reconcile_pending_orders_once():
    a = int(time.time())
    for b, c in list(USERS.items()):
        for d in list(c.get("orders", [])):
            if d.get("status") not in ("pending", "unknown", "processing"):
                continue
            f = a - int(d.get("time", 0) or 0)
            if d.get("status") == "processing" and f < 600:


                continue
            g = str(d.get("uid", ""))
            if d.get("kind") != "package":


                if d.get("status") in ("pending", "processing") and f > 24 * 3600:
                    with STORE_LOCK:
                        if d.get("status") not in ("pending", "processing"):
                            continue
                        d["status"] = "unknown"
                        save_users()
                    _alert_admin(
                        "<b>Instant order status unknown!</b>\n\n"
                        "User %s, UID %s, ৳%d — pending 24h with no "
                        "confirmation. /membership cannot check instant "
                        "orders, so the charge is HELD, not refunded. "
                        "Please check and refund manually if needed."
                        % (b, g,
                           int(d.get("charged", 0) or 0)))
                    try:
                        bot.send_message(
                            int(b),
                            _bold("<b>Delivery status unknown</b>\n\n"
                                  "Your order for UID %s may have gone "
                                  "through, so ৳%d was NOT refunded "
                                  "automatically. The admin will check it."
                                  % (g,
                                     int(d.get("charged", 0) or 0))),
                            parse_mode="HTML")
                    except Exception:
                        pass
                    log("reconcile: instant order for UID %s held as "
                        "unknown after 24h (no auto-refund)." % g)
                continue
            try:
                h = call_membership(a=g)
                i = _probe_membership_for_order(c, d, h)
            except Exception as e:
                log("reconcile: membership check failed for %s: %s"
                    % (g, e))
                continue
            if i:
                j = int(i["delivered"])
                with STORE_LOCK:


                    if d.get("status") not in ("pending", "unknown", "processing"):
                        continue
                    d["status"] = "done"
                    d["likes"] = j
                    d["order_no"] = i.get("order_no")
                    c["total_likes"] = int(c.get("total_likes", 0) or 0) + j
                    c.setdefault("memberships", []).append({
                        "uid": g,
                        "package_id": str(d.get("package_id", "")),
                        "order_no": i.get("order_no"),
                        "created": int(time.time()),
                    })
                    save_users()
                try:
                    maybe_credit_referral(int(b))
                except Exception:
                    pass
                log("reconcile: order for UID %s resolved as done "
                    "(%d likes)." % (g, j))
                continue
            if f > 24 * 3600:
                with STORE_LOCK:
                    if d.get("status") not in ("pending", "unknown", "processing"):
                        continue
                    k = refund_order(c, d,
                                        "delivery never confirmed")
                    save_users()
                try:
                    bot.send_message(int(b), _bold(k), parse_mode="HTML")
                except Exception:
                    pass
                log("reconcile: order for UID %s refunded after 24h "
                    "with no delivery evidence." % g)


def _next_daily_log_time(a=None):
    a = a or datetime.now(BD_TZ)
    b = a.replace(hour=5, minute=0, second=0, microsecond=0)
    if b <= a:
        b = b + timedelta(days=1)
    return b


def _format_admin_daily_log(a):
    b = {"completed", "finished", "cancelled", "expired"}
    c = [a for a in a
              if a["uid"]
              and str(a.get("status") or "").strip().lower() not in b]
    if not c:
        return []
    d = {}
    e = []
    for f in c:
        if f["uid"] not in d:
            d[f["uid"]] = []
            e.append(f["uid"])
        d[f["uid"]].append(f)
    g = sum(int(a["delivered"]) for a in c)
    h = sum(int(a["remaining"]) for a in c)
    i = ("<b>Daily Like Log \u2014 %s</b>\n"
              "Active packages: %d | UIDs: %d\n"
              "Delivered total: %d | Remaining total: %d"
              % (datetime.now(BD_TZ).strftime("%d %b %Y"),
                 len(c), len(e), g, h))
    j = []
    for k in e:
        l = ["<b>UID: %s</b>" % k]
        for f in d[k]:
            m = html_lib.escape(f["nickname"])
            l.append(
                "%s \u2014 %s\n"
                "Delivered: %d/%d | Left: %d\n"
                "Progress: %s%% | Days left: ~%s\n"
                "Next batch: 04:30 AM (Dhaka) | Status: %s" % (
                    m, f["package"], f["delivered"], f["total"],
                    f["remaining"],
                    f["progress"] if f["progress"] is not None else "-",
                    f["days_left"] if f["days_left"] is not None else "-",
                    f["status"]))
        j.append("\n".join(l))
    n = j[:50]
    o = []
    for p in range(0, len(n), 2):
        q = i if p == 0 else "<b>Daily Like Log (cont.)</b>"
        o.append(q + "\n\n" + "\n\n".join(n[p:p + 2]))
    if len(j) > 50:
        o.append("...and %d more UIDs." % (len(j) - 50))
    return o


_GROUP_CHAT_ID = [None]


def _group_username():
    return (GROUP_USERNAME or "").strip().lstrip("@")


def _resolve_group_chat():
    if not _group_username():
        return None
    if _GROUP_CHAT_ID[0]:
        return _GROUP_CHAT_ID[0]
    try:
        a = bot.get_chat("@" + _group_username())
        _GROUP_CHAT_ID[0] = int(a.id)
        return _GROUP_CHAT_ID[0]
    except Exception as e:
        log("group log: cannot resolve @%s: %s" % (_group_username(), e))
        return None


def _post_group_daily_log(a):
    if not _group_username():
        return False
    b = _resolve_group_chat()
    if not b:
        if GROUP_ADMIN:
            try:
                bot.send_message(GROUP_ADMIN, _bold(
                    "<b>Group log failed</b>\n\nCould not find @%s — check "
                    "GROUP_USERNAME in fuhx.txt and add the bot to the group."
                    % _group_username()), parse_mode="HTML")
            except Exception:
                pass
        return False
    try:
        for c in a:
            bot.send_message(b, _bold(c), parse_mode="HTML")
            time.sleep(0.3)
        return True
    except Exception as e:
        _GROUP_CHAT_ID[0] = None
        log("group log: send failed: %s" % e)
        if GROUP_ADMIN:
            try:
                bot.send_message(GROUP_ADMIN, _bold(
                    "<b>Group log failed</b>\n\nCould not post to @%s (%s) — "
                    "is the bot still in the group?"
                    % (_group_username(), e)), parse_mode="HTML")
            except Exception:
                pass
        return False


def _send_daily_like_log():
    try:
        a = call_membership(b=True)
    except Exception as e:
        log("daily log: membership call failed: %s" % e)
        return False
    b = parse_memberships(a)
    c = _format_admin_daily_log(b)
    if not c:
        d = ("<b>Daily Like Log \u2014 %s</b>\n\nNo active memberships."
                % datetime.now(BD_TZ).strftime("%d %b %Y"))
        for f in ADMIN_IDS:
            try:
                bot.send_message(f, _bold(d), parse_mode="HTML")
            except Exception:
                pass
        _post_group_daily_log([d])
        return True
    for g in c:
        for f in ADMIN_IDS:
            try:
                bot.send_message(f, _bold(g), parse_mode="HTML")
            except Exception:
                pass
        time.sleep(0.3)
    _post_group_daily_log(c)
    return True


def _daily_log_thread():
    while True:
        try:
            a = _next_daily_log_time()
            while True:
                b = (a - datetime.now(BD_TZ)).total_seconds()
                if b <= 0:
                    break
                time.sleep(min(3600, b))
            if not _send_daily_like_log():
                time.sleep(60)
                _send_daily_like_log()
        except Exception as e:
            log("daily log error: %s" % e)
            time.sleep(3600)


def _reconciler_thread():
    while True:
        time.sleep(300)
        try:
            _reconcile_pending_orders_once()
        except Exception as e:
            log("reconciler error: %s" % e)


def main():
    global BOT_ID
    if not BOT_TOKEN:
        print("SETUP: paste your bot token in fuhx.txt (BOT_TOKEN=), "
              "then run again.")
        return
    if not FUHX_API_KEY:
        log("WARNING: FUHX_API_KEY is empty — like orders will fail "
            "until you paste your fuhx.shop key (or set it in the "
            "top of the file).")
    try:
        BOT_ID = bot.get_me().id
    except Exception:
        BOT_ID = 0
    if aiohttp is not None:
        threading.Thread(target=_np_server_thread, daemon=True).start()
        threading.Thread(target=_np_poller_thread, daemon=True).start()
    elif aiohttp is None:
        log("aiohttp not installed — payments disabled. "
            "pip install aiohttp")
    threading.Thread(target=_reconciler_thread, daemon=True).start()
    threading.Thread(target=_daily_log_thread, daemon=True).start()
    log("Reseller LikeBot v2.1 starting... (220 Like price: ৳%d)"
        % instant_price())
    bot.infinity_polling()


if __name__ == "__main__":
    main()
