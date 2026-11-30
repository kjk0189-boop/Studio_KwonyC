"""Administrator credentials, sessions and aggregate Blog page views."""
import hashlib
import hmac
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from http.cookies import CookieError, SimpleCookie
from pathlib import Path

COOKIE = "__Host-kwonyc"
DURATION = 8 * 3600
SEOUL = timezone(timedelta(hours=9))


def password_hash(password):
    salt = secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return f"{salt}:{digest}"


def matches(password, encoded):
    salt, expected = encoded.split(":")
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return hmac.compare_digest(actual, expected)


def initialize(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS admin_account (id INTEGER PRIMARY KEY CHECK(id=1), password TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS admin_sessions (token TEXT PRIMARY KEY, expires INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS login_failures (attempt INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS blog_views (day TEXT NOT NULL, path TEXT NOT NULL, views INTEGER NOT NULL, PRIMARY KEY(day,path));
    """)
    if not db.execute("SELECT 1 FROM admin_account WHERE id=1").fetchone():
        credential = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "initial-password"
        value = credential.read_text(encoding="ascii").strip()
        salt, digest = value.split(":")
        if len(bytes.fromhex(salt)) != 16 or len(bytes.fromhex(digest)) != 64:
            raise ValueError("Invalid bootstrap credential")
        db.execute("INSERT INTO admin_account VALUES (1,?)", (value,))


def session_key(headers):
    try:
        parsed = SimpleCookie(headers.get("Cookie", ""))
        token = parsed[COOKIE].value
        if len(token) != 43:
            return ""
        return hashlib.sha256(token.encode()).hexdigest()
    except (CookieError, KeyError, ValueError):
        return ""


def authorized(db, headers):
    key = session_key(headers)
    return bool(key and db.execute("SELECT 1 FROM admin_sessions WHERE token=? AND expires>?", (key, int(time.time()))).fetchone())


def create_session(db, now):
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM admin_sessions WHERE expires<=?", (now,))
    db.execute("INSERT INTO admin_sessions VALUES (?,?)", (hashlib.sha256(token.encode()).hexdigest(), now + DURATION))
    return cookie(token, DURATION)


def cookie(token="", duration=0):
    return f"{COOKIE}={token}; Path=/; Max-Age={duration}; Secure; HttpOnly; SameSite=Strict"


def log_in(db, raw):
    username = raw.get("username")
    password = raw.get("password")
    if not isinstance(password, str) or not password:
        return 400, {"error": "로그인 정보를 확인해 주세요."}, None
    now = int(time.time())
    db.execute("DELETE FROM login_failures WHERE attempt<?", (now - 600,))
    if db.execute("SELECT count(*) FROM login_failures").fetchone()[0] >= 12:
        return 429, {"error": "로그인 시도가 많아요. 잠시 뒤 다시 시도해 주세요."}, None
    encoded = db.execute("SELECT password FROM admin_account WHERE id=1").fetchone()[0]
    if not matches(password, encoded) or username != "kwonyc":
        db.execute("INSERT INTO login_failures VALUES (?)", (now,))
        return 401, {"error": "아이디 또는 비밀번호를 확인해 주세요."}, None
    db.execute("DELETE FROM login_failures")
    return 200, {"ok": True}, create_session(db, now)


def change_password(db, raw):
    old, new = raw.get("current"), raw.get("new")
    if not isinstance(old, str) or not old or not isinstance(new, str) or not new or old == new:
        return 400, {"error": "현재와 다른 비밀번호를 입력해 주세요."}, None
    encoded = db.execute("SELECT password FROM admin_account WHERE id=1").fetchone()[0]
    if not matches(old, encoded):
        return 400, {"error": "현재 비밀번호가 맞지 않아요."}, None
    db.execute("UPDATE admin_account SET password=? WHERE id=1", (password_hash(new),))
    db.execute("DELETE FROM admin_sessions")
    return 200, {"ok": True}, create_session(db, int(time.time()))


def view(db, path):
    today = datetime.now(SEOUL).date().isoformat()
    db.execute("INSERT INTO blog_views VALUES (?,?,1) ON CONFLICT(day,path) DO UPDATE SET views=views+1", (today, path))


def traffic(db):
    today = datetime.now(SEOUL).date()
    days = {str(today - timedelta(days=offset)): 0 for offset in range(6, -1, -1)}
    for day, total in db.execute("SELECT day,sum(views) FROM blog_views WHERE day>=? GROUP BY day", (next(iter(days)),)):
        if day in days:
            days[day] = total
    posts = db.execute(
        "SELECT path,sum(views) AS total FROM blog_views WHERE day>=? GROUP BY path ORDER BY total DESC, path",
        (next(iter(days)),),
    )
    return {"days": days, "posts": [tuple(row) for row in posts]}