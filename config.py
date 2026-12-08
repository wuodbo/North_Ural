import configparser
import os
from pathlib import Path

import sys

if getattr(sys, "frozen", False):                   
    BASE_DIR = Path(sys.executable).resolve().parent      
    if sys.platform == "darwin" and ".app/Contents/MacOS" in str(BASE_DIR):    
        BASE_DIR = Path.home() / "Library" / "Application Support" / "NorthUral"  
        BASE_DIR.mkdir(parents=True, exist_ok=True)
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))   
else:
    BASE_DIR = Path(__file__).resolve().parent
    RESOURCE_DIR = BASE_DIR
LOG_DIR = BASE_DIR / "logs"
EXPORT_DIR = BASE_DIR / "exports"
TILE_DIR = BASE_DIR / "cache" / "tiles"      
KEY_FILE = BASE_DIR / "secret.key"          
APP_NAME = "Северный Урал"

_cfg = configparser.ConfigParser(inline_comment_prefixes=(";", "#"))
_cfg.read(BASE_DIR / "config.ini", encoding="utf-8")


def _get(section, key, default):
    env = os.environ.get(f"NU_{section}_{key}".upper())
    if env is not None:
        return env
    return _cfg.get(section, key, fallback=default)


DB = {
    "host": _get("database", "host", "localhost"),
    "port": int(_get("database", "port", "8889")),
    "user": _get("database", "user", "root"),
    "password": _get("database", "password", "root"),
    "database": _get("database", "name", "sever_ural"),
}
LOG_LEVEL = _get("app", "log_level", "INFO").upper()
DEFAULT_LANGUAGE = _get("app", "language", "ru")

# Безопасность входа
MAX_FAILED_ATTEMPTS = 5
LOCK_MINUTES = 15
SESSION_HOURS = 12
MIN_PASSWORD_LEN = 8

# Фото гидов и туров
PHOTO_MAX_SIDE = 1280                     
PHOTO_MAX_INPUT_MB = 15                   
PHOTO_MAX_STORED_KB = 900                 
