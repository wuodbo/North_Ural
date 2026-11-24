import re
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta

import requests

import config
import dbconnect as db
from core import audit, cache, crypto, logs, notify

log = logs.get("api")
_lock = threading.Lock()
_windows = defaultdict(deque)          # source_id → метки времени запросов (скользящее окно 60 с)
_tokens = {}                           # source_id → (access_token, expires_at)
_URL_SECRET = re.compile(r"([?&](?:appid|key|api_key|access_token|token)=)[^&]+", re.I)


USER_AGENT = "NorthUral/1.2 (desktop tourism app)"   # только ASCII: HTTP-заголовки не принимают кириллицу   # OSM и другие провайдеры требуют опознаваемый User-Agent


class ApiError(Exception):
    pass


class RateLimited(ApiError):
    pass


def _clean_url(url: str) -> str:
    return _URL_SECRET.sub(r"\1***", url)[:500]


def list_sources():
    return db.query("SELECT * FROM api_source ORDER BY id")


def save_source(by, source_id, **f):
    secret = f.pop("secret", None)
    allowed = {"title", "base_url", "auth_type", "api_key_param", "oauth_token_url", "client_id", "timeout_s", "max_retries",
               "rate_limit_per_min", "cache_ttl_s", "sync_every_min", "enabled"}
    data = {k: v for k, v in f.items() if k in allowed}
    if secret:
        data["secret_enc"] = crypto.encrypt(secret)
    sets = ", ".join(f"`{k}`=%s" for k in data)
    with db.transaction() as cur:
        cur.execute(f"UPDATE api_source SET {sets} WHERE id=%s", (*data.values(), source_id))
        audit.log(by and {"id": by["id"], "login": by["login"]}, "admin", "api", source_id,
                  new={k: ("***" if k == "secret_enc" else v) for k, v in data.items()}, cur=cur)


class ApiClient:
    def __init__(self, source: dict):
        self.s = source
        self.id = source["id"]
        self._session = None                                  # requests.Session для пакетной загрузки (плитки): общие соединения

    # служебное
    def _secret(self):
        return crypto.decrypt(self.s["secret_enc"]) if self.s.get("secret_enc") else None

    def _throttle(self):
        limit = self.s["rate_limit_per_min"]
        with _lock:
            w = _windows[self.id]
            now = time.monotonic()
            while w and now - w[0] > 60:
                w.popleft()
            if len(w) >= limit:
                raise RateLimited(f"Локальный лимит {limit} запросов/мин для {self.s['code']}")
            w.append(now)

    def _http(self, url, params, headers, timeout):          # единая точка HTTP — удобно подменять в тестах
        return (self._session or requests).get(url, params=params, headers=headers, timeout=timeout)

    def _auth(self, params, headers):
        t = self.s["auth_type"]
        if t == "api_key":
            key = self._secret()
            if not key:
                raise ApiError("Не задан ключ API")
            name = self.s["api_key_param"]
            if name.lower().startswith("header:"):
                headers[name[7:]] = key
            else:
                params[name] = key
        elif t == "oauth2":
            headers["Authorization"] = "Bearer " + self._oauth_token()

    def _oauth_token(self):
        tok = _tokens.get(self.id)
        if tok and tok[1] > datetime.now() + timedelta(seconds=30):
            return tok[0]
        if not self.s.get("oauth_token_url") or not self.s.get("client_id"):
            raise ApiError("OAuth2: не заданы token URL или client_id")
        r = requests.post(self.s["oauth_token_url"], data={"grant_type": "client_credentials", "client_id": self.s["client_id"],
                                                           "client_secret": self._secret() or ""}, timeout=self.s["timeout_s"])
        if r.status_code != 200:
            raise ApiError(f"OAuth2: код {r.status_code}")
        j = r.json()
        _tokens[self.id] = (j["access_token"], datetime.now() + timedelta(seconds=int(j.get("expires_in", 3600))))
        return j["access_token"]

    def _logreq(self, url, code, ms, attempt, err=None):
        db.execute("INSERT INTO api_request_log(source_id, url, status_code, duration_ms, attempt, error) VALUES (%s,%s,%s,%s,%s,%s)",
                   (self.id, _clean_url(url), code, ms, attempt, (err or "")[:300] or None))

    # запрос
    def request(self, path, params=None, sleep=time.sleep, raw=False, log=True, retries=None, timeout=None):
        maxr = self.s["max_retries"] if retries is None else retries
        if not self.s["enabled"]:
            raise ApiError("Источник отключён")
        url = self.s["base_url"].rstrip("/") + "/" + path.lstrip("/")
        last = None
        for attempt in range(1, maxr + 2):
            params2, headers = dict(params or {}), {"User-Agent": USER_AGENT}
            self._auth(params2, headers)
            self._throttle()
            t0 = time.monotonic()
            try:
                r = self._http(url, params2, headers, timeout or self.s["timeout_s"])
                ms = int((time.monotonic() - t0) * 1000)
                log and self._logreq(url, r.status_code, ms, attempt)
                if r.status_code == 429:
                    wait = min(int(r.headers.get("Retry-After", 2)), 30)
                    last = RateLimited(f"429 от {self.s['code']}")
                    if attempt <= maxr:
                        sleep(wait)
                        continue
                    raise last
                if 500 <= r.status_code < 600:
                    last = ApiError(f"Сервер ответил {r.status_code}")
                    if attempt <= maxr:
                        sleep(min(2 ** attempt, 10))
                        continue
                    raise last
                if r.status_code >= 400:
                    raise ApiError(f"Ошибка {r.status_code}")
                return (r.content if raw else r.json()), r.status_code
            except (requests.Timeout, requests.ConnectionError) as e:
                log and self._logreq(url, None, int((time.monotonic() - t0) * 1000), attempt, type(e).__name__)
                last = ApiError(f"Сеть: {type(e).__name__}")
                if attempt <= maxr:
                    sleep(min(2 ** attempt, 10))
                    continue
                raise last
        raise last or ApiError("Не удалось выполнить запрос")

    def cached(self, path, params=None, key=None, force=False, sleep=time.sleep):
        key = key or path + "?" + "&".join(f"{k}={v}" for k, v in sorted((params or {}).items()))
        if not force:
            c = cache.get(self.id, key)
            if c:
                return c["data"], "cache"
        try:
            data, code = self.request(path, params, sleep=sleep)
        except ApiError as e:
            stale = cache.get(self.id, key, allow_stale=True)
            if stale:
                log.warning("API %s недоступен, отдан устаревший кеш: %s", self.s["code"], e)
                return stale["data"], "stale"
            raise
        cache.put(self.id, key, data, self.s["cache_ttl_s"], "ok", code)
        return data, "network"

    def test(self):
        t0 = time.monotonic()
        try:
            url = self.s["base_url"]
            self._auth({}, {})
            r = self._http(url, {}, {}, self.s["timeout_s"])
            ms = int((time.monotonic() - t0) * 1000)
            self._logreq(url, r.status_code, ms, 1)
            return (r.status_code < 500), f"HTTP {r.status_code}", ms
        except Exception as e:
            return False, f"{type(e).__name__}: {e}", int((time.monotonic() - t0) * 1000)


def client(code: str) -> ApiClient:
    s = db.one("SELECT * FROM api_source WHERE code=%s", (code,))
    if not s:
        raise ApiError("Неизвестный источник " + code)
    return ApiClient(s)


# конкретные источники
def weather(lat, lon, force=False, c=None, lang="ru"):
    return (c or client("openweather")).cached("weather", {"lat": lat, "lon": lon, "units": "metric", "lang": lang}, force=force)


def forecast(lat, lon, force=False, c=None, lang="ru"):
    return (c or client("openweather")).cached("forecast", {"lat": lat, "lon": lon, "units": "metric", "lang": lang}, force=force)


def tile(z, x, y, c=None, fast=False):
    import time as _t
    c = c or client("osm")
    path = config.TILE_DIR / str(z) / f"{x}_{y}.png"
    ttl = int(c.s["cache_ttl_s"])
    if path.exists() and _t.time() - path.stat().st_mtime < ttl:
        return path.read_bytes(), "cache"
    try:
        if fast:                                           # пакетная загрузка: без журнала на каждую плитку, 1 повтор, короткий таймаут
            data, _ = c.request(f"{z}/{x}/{y}.png", raw=True, log=False, retries=1, timeout=min(8, int(c.s["timeout_s"])))
        else:
            data, _ = c.request(f"{z}/{x}/{y}.png", raw=True)
    except ApiError:
        if path.exists():                                  # сеть недоступна — устаревшая плитка лучше пустого места
            return path.read_bytes(), "cache"
        raise
    if not data[:8].startswith(b"\x89PNG") and not data[:3] == b"\xff\xd8\xff":
        raise ApiError("Сервер карты вернул не изображение")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data, "network"


def _setting(key, default):
    r = db.one("SELECT value FROM app_setting WHERE `key`=%s", (key,))
    return r["value"] if r else default


def sync_all(user=None, force=True, sleep=time.sleep, progress=None):
    tasks = []
    for pair in _setting("weather_points", "Ивдель:60.69,60.43;Североуральск:60.15,59.96").split(";"):
        if ":" in pair:
            name, ll = pair.split(":"); lat, lon = ll.split(",")
            tasks.append(("openweather", f"погода {name}", lambda c, lat=lat, lon=lon: weather(lat, lon, True, c)))
    results, clients = [], {}
    for i, (code, title, fn) in enumerate(tasks):
        try:
            c = clients.setdefault(code, client(code))
            if not c.s["enabled"]:
                results.append((code, title, "skipped", "источник отключён")); continue
            c.request  
            _, src = fn(c)
            results.append((code, title, "ok", src))
        except Exception as e:
            results.append((code, title, "error", str(e)))
            log.error("Синхронизация %s: %s", title, e)
        if progress:
            progress(int((i + 1) * 100 / max(len(tasks), 1)))
    errs = [r for r in results if r[2] == "error"]
    for code in {r[0] for r in results}:
        mine = [r for r in results if r[0] == code]
        bad = [r for r in mine if r[2] == "error"]
        db.execute("UPDATE api_source SET last_sync_at=NOW(), last_status=%s WHERE code=%s",
                   (f"ошибок: {len(bad)} из {len(mine)}" if bad else f"ок ({len(mine)})", code))
    if errs:
        notify.send_to_roles(["admin"], "api", "Ошибки синхронизации API", f"{len(errs)} из {len(results)} запросов завершились ошибкой")
    audit.log({"id": (user or {}).get("id"), "login": (user or {}).get("login", "scheduler")}, "admin", "api",
              new={"sync": len(results), "errors": len(errs)})
    return results


def due_sources():
    return db.query("SELECT code FROM api_source WHERE enabled=1 AND sync_every_min>0 AND "
                    "(last_sync_at IS NULL OR last_sync_at < DATE_SUB(NOW(), INTERVAL sync_every_min MINUTE))")
