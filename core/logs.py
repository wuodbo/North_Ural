import json
import logging
import re
from logging.handlers import RotatingFileHandler

import config

LOG_FILE = config.LOG_DIR / "app.log"
_EMAIL = re.compile(r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*(@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")
_PHONE = re.compile(r"(\+?\d)[\d\s()-]{6,}(\d{2})")
_SECRET = re.compile(r"(?i)(password|passwd|pwd|token|secret|api[_-]?key|appid|key)(['\"]?\s*[:=]\s*['\"]?)([^\s,'\"&}]+)")


def mask(text: str) -> str:
    text = _SECRET.sub(lambda m: f"{m.group(1)}{m.group(2)}***", text)
    text = _EMAIL.sub(lambda m: f"{m.group(1)}***{m.group(2)}", text)
    text = _PHONE.sub(lambda m: f"{m.group(1)}*******{m.group(2)}", text)
    return text


class MaskFilter(logging.Filter):
    def filter(self, record):
        record.msg = mask(record.getMessage())
        record.args = ()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record):
        data = {
            "ts": self.formatTime(record, "%Y-%m-%d %H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        extra = getattr(record, "ctx", None)
        if extra:
            data["ctx"] = extra
        if record.exc_info:
            data["exc"] = mask(self.formatException(record.exc_info))
        return json.dumps(data, ensure_ascii=False)


_handler = None


def setup(level: str = None, max_bytes: int = 1_000_000, backups: int = 5):
    global _handler
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    log = logging.getLogger("nu")
    log.setLevel((level or config.LOG_LEVEL))
    if _handler is None:
        _handler = RotatingFileHandler(LOG_FILE, maxBytes=max_bytes, backupCount=backups, encoding="utf-8")
        _handler.setFormatter(JsonFormatter())
        _handler.addFilter(MaskFilter())
        log.addHandler(_handler)
        log.propagate = False
    return log


def set_level(level: str):
    logging.getLogger("nu").setLevel(level.upper())


def rotate_now():
    if _handler:
        _handler.doRollover()


def get(name: str):
    return logging.getLogger("nu." + name)


def read(level: str = None, text: str = None, limit: int = 1000):
    if not LOG_FILE.exists():
        return []
    out = []
    for line in LOG_FILE.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if level and rec["level"] != level:
            continue
        if text and text.lower() not in line.lower():
            continue
        out.append(rec)
    return out[::-1][:limit]
