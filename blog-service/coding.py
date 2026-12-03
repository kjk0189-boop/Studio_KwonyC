"""Record accounts and deterministic, registered-answer practice scoring."""
import hashlib
import io
import ipaddress
import json
import os
import re
import secrets
import sqlite3
import time
import tokenize
import unicodedata
from contextlib import closing
from functools import lru_cache
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from threading import Lock

from account import matches, password_hash

COOKIE = "kw_coding_session"
DAYS = 30 * 24 * 60 * 60
MAX_BODY = 16_384
BUCKETS = {}
BUCKET_LOCK = Lock()
BANK_PATH = Path(os.environ.get("KWONYC_CODING_BANK", Path(__file__).with_name("coding-bank.json")))
SAMPLE = re.compile(r"def solution\(scores, cutoff\):\s*return (?:(sorted)\(\s*)?\[score for score in scores if score (>=|>) cutoff\](\s*\))?")


@lru_cache(maxsize=1)
def bank():
    data = json.loads(BANK_PATH.read_text(encoding="utf-8"))
    return data["policy"], {problem["id"]: problem for problem in data["problems"]}


def connect(blog_database):
    db = sqlite3.connect(blog_database.with_name("coding.sqlite3"), timeout=8)
    db.row_factory = sqlite3.Row
    return db


def initialize(blog_database):
    if not BANK_PATH.is_file():
        return
    bank()
    with closing(connect(blog_database)) as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS coding_users (
                id TEXT PRIMARY KEY, password TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS coding_sessions (
                token TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS coding_scores (
                user_id TEXT NOT NULL, problem TEXT NOT NULL, last INTEGER NOT NULL,
                best INTEGER NOT NULL, attempts INTEGER NOT NULL, complete INTEGER NOT NULL,
                updated INTEGER NOT NULL, version TEXT NOT NULL, PRIMARY KEY (user_id, problem)
            );
            CREATE TABLE IF NOT EXISTS coding_submission_events (
                user_id TEXT NOT NULL, problem TEXT NOT NULL, score INTEGER NOT NULL,
                uploaded INTEGER NOT NULL, ip TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS coding_events_uploaded ON coding_submission_events(uploaded);
        """)


def cookie(token="", age=0):
    return f"{COOKIE}={token}; Path=/coding/; Max-Age={age}; HttpOnly; Secure; SameSite=Lax"


def token_key(headers):
    try:
        item = SimpleCookie(headers.get("Cookie", "")).get(COOKIE)
    except CookieError:
        return None
    if not item or not re.fullmatch(r"[A-Za-z0-9_-]{43}", item.value):
        return None
    return hashlib.sha256(item.value.encode()).hexdigest()


def current_user(db, headers):
    key = token_key(headers)
    if not key:
        return None
    row = db.execute("SELECT user_id FROM coding_sessions WHERE token=? AND expires>?", (key, int(time.time()))).fetchone()
    return row["user_id"] if row else None


def progress(db, user):
    if not user:
        return {}
    rows = db.execute("SELECT problem, last, best, attempts, complete FROM coding_scores WHERE user_id=?", (user,))
    return {r["problem"]: {"last": r["last"], "best": r["best"], "attempts": r["attempts"], "complete": bool(r["complete"])} for r in rows}


def client_ip(handler):
    try:
        return str(ipaddress.ip_address(handler.headers.get("X-Kwonyc-Coding-IP", handler.client_address[0])))
    except ValueError:
        return handler.client_address[0]


def allow_attempt(ip, endpoint):
    now = time.monotonic()
    interval = 60
    limit = 8 if endpoint == "auth" else 45
    key = ip, endpoint
    with BUCKET_LOCK:
        for item, value in list(BUCKETS.items()):
            if now - value[0] >= interval:
                del BUCKETS[item]
        start, count = BUCKETS.get(key, (now, 0))
        if count >= limit or (key not in BUCKETS and len(BUCKETS) >= 2048):
            return False
        BUCKETS[key] = (start, count + 1)
        return True


def login(db, data):
    raw_id, password, mode = data.get("id"), data.get("password"), data.get("mode")
    if not isinstance(raw_id, str) or not isinstance(password, str) or mode not in ("create", "resume"):
        raise ValueError("기록 ID와 비밀번호를 입력해 주세요.")
    user = unicodedata.normalize("NFKC", raw_id.strip()).casefold()
    if not 3 <= len(user) <= 32 or not all(ch.isalnum() or ch in "_-" for ch in user) or not 8 <= len(password) <= 128:
        raise ValueError("ID는 문자·숫자·밑줄·하이픈 3~32자, 비밀번호는 8~128자를 사용해 주세요.")
    row = db.execute("SELECT password FROM coding_users WHERE id=?", (user,)).fetchone()
    if mode == "create":
        if row:
            return 409, {"error": "이미 사용 중인 ID예요. 기존 기록 열기를 사용해 주세요."}, None
        inserted = db.execute("INSERT OR IGNORE INTO coding_users VALUES (?,?)", (user, password_hash(password)))
        if inserted.rowcount != 1:
            return 409, {"error": "이미 사용 중인 ID예요. 기존 기록 열기를 사용해 주세요."}, None
    elif not row or not matches(password, row["password"]):
        return 401, {"error": "ID 또는 비밀번호를 확인해 주세요."}, None
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute("DELETE FROM coding_sessions WHERE expires<=?", (now,))
    db.execute("INSERT INTO coding_sessions VALUES (?,?,?)", (hashlib.sha256(token.encode()).hexdigest(), user, now + DAYS))
    return 200, {"user": user, "progress": progress(db, user)}, cookie(token, DAYS)


def normalize(answer, kind):
    text = answer.replace("\r\n", "\n").strip()
    if kind == "빈칸 채우기":
        try:
            ignored = {tokenize.ENDMARKER, tokenize.NEWLINE, tokenize.NL}
            return tuple(t.string for t in tokenize.generate_tokens(io.StringIO(text).readline) if t.type not in ignored)
        except (tokenize.TokenError, IndentationError):
            return None
    return "\n".join(line.rstrip() for line in text.split("\n"))


def configured_grade(problem, answer, policy):
    kind = problem["kind"]
    compared = normalize(answer, kind)
    equivalent = compared is not None and any(normalize(value, kind) == compared for value in problem["accepted"])
    if kind in ("객관식", "빈칸 채우기"):
        return {"score": policy["objective"] if equivalent else 0, "complete": equivalent, "parts": [], "cap": None}
    tests = problem["tests"]
    if problem["id"] == "score":
        signature = SAMPLE.fullmatch(compared)
        if not signature or bool(signature[1]) != bool(signature[3]):
            return None
        sorted_output = bool(signature[1])
        inclusive = signature[2] == ">="
        def result(test):
            values, minimum = test["args"]
            found = [v for v in values if v >= minimum] if inclusive else [v for v in values if v > minimum]
            return sorted(found) if sorted_output else found
        passed = [result(test) == test["expected"] for test in tests]
        cap = policy["requiredViolationCap"] if sorted_output else None
    elif equivalent:
        passed = [True] * len(tests)
        cap = None
    else:
        return None
    group_labels = {"normal": "일반 테스트", "boundary": "경계값 테스트"}
    profile = policy["profiles"][problem["profile"]]
    parts = []
    for group, label in group_labels.items():
        checks = [ok for test, ok in zip(tests, passed) if test["group"] == group]
        maximum = profile[group]
        parts.append({"label": label, "earned": maximum * sum(checks) / len(checks), "max": maximum})
    quality = sum(policy["quality"].values())
    parts.append({"label": "코드 정리", "earned": quality if any(passed) else 0, "max": quality})
    subtotal = int(sum(part["earned"] for part in parts) + 0.5)
    return {"score": min(subtotal, cap) if cap is not None else subtotal, "complete": all(passed) and cap is None, "parts": parts, "cap": cap}


def save_grade(db, user, problem, result, ip, version):
    now = int(time.time())
    score, complete = result["score"], int(result["complete"])
    db.execute("""INSERT INTO coding_scores VALUES (?, ?, ?, ?, 1, ?, ?, ?)
        ON CONFLICT(user_id, problem) DO UPDATE SET last=excluded.last,
        best=MAX(best, excluded.best), attempts=attempts+1,
        complete=MAX(complete, excluded.complete), updated=excluded.updated, version=excluded.version""",
        (user, problem, score, score, complete, now, version))
    db.execute("DELETE FROM coding_submission_events WHERE uploaded<?", (now - DAYS,))
    db.execute("INSERT INTO coding_submission_events VALUES (?, ?, ?, ?, ?)", (user, problem, score, now, ip))


def handle(handler, method, path, database, origin):
    if not path.startswith("/coding/api/"):
        return False
    action = path.removeprefix("/coding/api/")
    if (method, action) not in (("GET", "session"), ("POST", "auth"), ("POST", "logout"), ("POST", "grade")):
        handler.json(404, {"error": "코딩 페이지에서 요청을 다시 확인해 주세요."})
        return True
    if not BANK_PATH.is_file():
        handler.json(503, {"error": "시범 채점 자료를 준비하고 있어요."})
        return True
    if method == "POST":
        if handler.headers.get("Origin") != origin or handler.headers.get("X-Kwonyc-Coding") != "1" or handler.headers.get_content_type() != "application/json":
            handler.json(403, {"error": "코딩 페이지에서 다시 시도해 주세요."})
            return True
        ip = client_ip(handler)
        if not allow_attempt(ip, action):
            handler.json(429, {"error": "요청이 많아요. 잠시 후 다시 시도해 주세요."})
            return True
    try:
        data = {}
        if method == "POST":
            size = int(handler.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY:
                handler.json(413, {"error": "답안이 너무 길거나 비어 있어요."})
                return True
            handler.connection.settimeout(8)
            data = json.loads(handler.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("요청을 확인해 주세요.")
        with closing(connect(database)) as db, db:
            if action == "auth":
                result = login(db, data)
            else:
                user = current_user(db, handler.headers)
                if action == "session":
                    result = 200, {"user": user, "progress": progress(db, user)}, None
                elif action == "logout":
                    db.execute("DELETE FROM coding_sessions WHERE token=?", (token_key(handler.headers),))
                    result = 200, {"ok": True}, cookie()
                elif not user:
                    result = 401, {"error": "기록 ID를 먼저 열어 주세요."}, None
                else:
                    problem_id, answer = data.get("problem"), data.get("answer")
                    policy, problems = bank()
                    if not isinstance(problem_id, str) or problem_id not in problems or not isinstance(answer, str) or not answer.strip():
                        raise ValueError("문제와 답안을 확인해 주세요.")
                    grade = configured_grade(problems[problem_id], answer, policy)
                    if grade is None:
                        result = 422, {"error": "이 답안은 Python 실행 채점이 필요해요. 시범 채점에서는 점수를 기록하지 않았어요."}, None
                    else:
                        save_grade(db, user, problem_id, grade, ip, policy["version"])
                        result = 200, {"grade": grade, "progress": progress(db, user)}, None
        handler.json(*result)
    except (ValueError, UnicodeError):
        handler.json(400, {"error": "입력값을 확인해 주세요. ID는 3~32자, 비밀번호는 8~128자예요."})
    except (OSError, sqlite3.Error):
        handler.json(503, {"error": "기록 서비스가 일시적으로 응답하지 않아요."})
    return True
