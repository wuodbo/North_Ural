ROLES = ("guest", "tourist", "guide", "admin")
ROLE_TITLES = {
    "ru": {"guest": "Гость", "tourist": "Турист", "guide": "Гид", "admin": "Администратор"},
    "en": {"guest": "Guest", "tourist": "Tourist", "guide": "Guide", "admin": "Administrator"},
}
CRUD = {"read", "create", "update", "delete", "restore"}
BUSINESS = ["tour", "booking", "review", "route", "equipment", "guide", "tourist", "river"]
EXTRA = {"import", "export", "publish", "state", "moderate", "purge"}

PERMS = {
    "guest": {"tour": {"read"}, "guide": {"read"}, "review": {"read"}, "route": {"read"}},
    "tourist": {
        "tour": {"read"}, "guide": {"read"}, "review": {"read", "create"}, "route": {"read"},
        "booking": {"read", "create", "state", "export"}, "tourist": {"read", "update"},
    },
    "guide": {      # CRUD по своим турам и бронированиям, экспорт, БЕЗ импорта
        "tour": CRUD | {"publish", "state", "export"}, "booking": CRUD | {"state", "export"},
        "review": {"read", "export"}, "route": {"read"}, "equipment": {"read"}, "guide": {"read"},
        "tourist": {"read"}, "river": {"read"},     # туристов гид только видит (своих) — аккаунты не создаёт
    },
    "admin": {},    # заполняется ниже: всё
}
PERMS["admin"] = {e: CRUD | EXTRA for e in BUSINESS}
for e in ("user", "audit", "api", "cache", "settings", "log", "import_job", "backup"):
    PERMS["admin"][e] = CRUD | EXTRA


class PermissionDenied(Exception):
    pass


def can(role: str, entity: str, action: str) -> bool:
    return action in PERMS.get(role or "guest", {}).get(entity, set())


def require(role: str, entity: str, action: str):
    if not can(role, entity, action):
        raise PermissionDenied(f"{role}: нет права «{action}» на «{entity}»")


def visible_entities(role: str) -> list:
    return [e for e, acts in PERMS.get(role, {}).items() if "read" in acts]


def is_admin_panel_allowed(role: str) -> bool:
    return role == "admin"
