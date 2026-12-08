from dataclasses import dataclass, field
from typing import Optional

STATUSES = ("Новый", "В работе", "Завершён", "Отменён")
REVIEW_STATUSES = ("Новый", "В работе", "Завершён")


@dataclass
class F:
    name: str                       # ключ поля (в форме/фильтре/импорте)
    ru: str
    en: str
    kind: str = "text"              # text int dec date datetime enum fk bool textarea email phone password
    required: bool = False
    edit: bool = True               # есть ли в форме создания/редактирования
    listed: bool = True             # колонка в таблице
    alias: Optional[str] = None     # имя колонки в списке (для fk — отображаемое значение)
    expr: Optional[str] = None      # SQL-выражение для списка/сортировки
    fexpr: Optional[str] = None     # SQL-выражение для фильтра (для fk — t.route_id)
    table: str = "main"             # main | user (поле хранится в app_user)
    enum: tuple = ()
    fk: Optional[str] = None        # ключ справочника в LOOKUPS
    min: Optional[float] = None
    max: Optional[float] = None
    maxlen: Optional[int] = None
    create_only: bool = False       # только при создании (логин, пароль)
    importable: bool = True

    @property
    def column(self):
        return self.alias or self.name


@dataclass
class Entity:
    key: str
    ru: str
    en: str
    table: str
    joins: str
    fields: list
    search: list                    # выражения для быстрого поиска
    default_sort: tuple = ("id", "desc")
    soft: bool = True
    scope: object = None            # функция (user) -> (sql, params) — какие строки видны роли
    has_publish: bool = False
    related_sql: dict = field(default_factory=dict)   # дополнительные колонки для «связанных» при экспорте
    creator: str = "default"        # default | person (user+профиль) | user

    def f(self, name):
        for x in self.fields:
            if x.name == name or x.column == name:
                return x
        raise KeyError(name)

    def listed(self):
        return [f for f in self.fields if f.listed]

    def editable(self, creating=False):
        return [f for f in self.fields if f.edit and (creating or not f.create_only)]


# справочники для выпадающих списков
LOOKUPS = {
    "route": "SELECT id, name AS label FROM route WHERE deleted_at IS NULL ORDER BY name",
    "guide": ("SELECT g.id, CONCAT(u.last_name,' ',u.first_name) AS label FROM guide g JOIN app_user u ON u.id=g.user_id "
              "WHERE g.deleted_at IS NULL AND g.status='Активен' ORDER BY u.last_name"),
    "tourist": ("SELECT t.id, CONCAT(u.last_name,' ',u.first_name) AS label FROM tourist t JOIN app_user u ON u.id=t.user_id "
                "WHERE t.deleted_at IS NULL ORDER BY u.last_name"),
    "tour": "SELECT id, name AS label FROM tour WHERE deleted_at IS NULL ORDER BY start_date DESC",
    "booking": ("SELECT b.id, CONCAT('№',b.id,' · ',tr.name,' · ',u.last_name) AS label FROM booking b "
                "JOIN tour tr ON tr.id=b.tour_id JOIN tourist ts ON ts.id=b.tourist_id JOIN app_user u ON u.id=ts.user_id "
                "WHERE b.deleted_at IS NULL AND NOT EXISTS (SELECT 1 FROM review r WHERE r.booking_id=b.id) ORDER BY b.id DESC"),
    "qualification": "SELECT id, name AS label FROM qualification ORDER BY name",
    "equipment_category": "SELECT id, name AS label FROM equipment_category ORDER BY name",
    "river": "SELECT id, name AS label FROM river WHERE deleted_at IS NULL ORDER BY name",
    "equipment": "SELECT id, name AS label FROM equipment WHERE deleted_at IS NULL ORDER BY name",
}

_FREE = ("t.total_seats - COALESCE((SELECT SUM(b.people_count) FROM booking b WHERE b.tour_id=t.id "
         "AND b.deleted_at IS NULL AND b.status <> 'Отменён'),0)")


# видимость строк по ролям
def _tour_scope(user):
    role = (user or {}).get("role", "guest")
    if role in ("guest", "tourist"):
        return "t.is_published=1", []
    if role == "guide":
        return "gu.id=%s", [user["id"]]
    return "1=1", []


def _booking_scope(user):
    role = (user or {}).get("role", "guest")
    if role == "tourist":
        return "tsu.id=%s", [user["id"]]
    if role == "guide":
        return "gu.id=%s", [user["id"]]
    if role == "guest":
        return "1=0", []
    return "1=1", []


def _tourist_scope(user):
    role = (user or {}).get("role", "guest")
    if role == "tourist":
        return "t.user_id=%s", [user["id"]]
    if role == "guide":
        return ("EXISTS (SELECT 1 FROM booking sb JOIN tour st ON st.id=sb.tour_id JOIN guide sg ON sg.id=st.guide_id "
                "WHERE sb.tourist_id=t.id AND sb.deleted_at IS NULL AND sg.user_id=%s)"), [user["id"]]
    if role == "guest":
        return "1=0", []
    return "1=1", []


def _review_scope(user):
    role = (user or {}).get("role", "guest")
    if role in ("guest", "tourist"):
        return "t.is_published=1", []
    if role == "guide":
        return "(t.is_published=1 OR gu.id=%s)", [user["id"]]
    return "1=1", []


def _route_scope(user):
    return ("t.is_published=1", []) if (user or {}).get("role", "guest") in ("guest", "tourist", "guide") else ("1=1", [])


def _guide_scope(user):
    return ("t.status='Активен'", []) if (user or {}).get("role", "guest") in ("guest", "tourist", "guide") else ("1=1", [])


TOUR = Entity(
    "tour", "Туры", "Tours", "tour",
    "JOIN route r ON r.id=t.route_id JOIN guide g ON g.id=t.guide_id JOIN app_user gu ON gu.id=g.user_id",
    [
        F("id", "№", "ID", "int", edit=False),
        F("name", "Название", "Name", required=True, maxlen=100),
        F("status", "Статус", "Status", "enum", enum=STATUSES, edit=False),
        F("is_published", "Опубликован", "Published", "bool", edit=False),
        F("total_seats", "Мест", "Seats", "int", required=True, min=1, max=500),
        F("free_seats", "Свободно", "Free", "int", edit=False, expr=_FREE, importable=False),
        F("start_date", "Начало", "Start", "date", required=True),
        F("end_date", "Окончание", "End", "date", required=True),
        F("route_id", "Маршрут", "Route", "fk", required=True, fk="route", alias="route", expr="r.name", fexpr="t.route_id"),
        F("guide_id", "Гид", "Guide", "fk", required=True, fk="guide", alias="guide",
          expr="CONCAT(gu.last_name,' ',gu.first_name)", fexpr="t.guide_id"),
        F("difficulty", "Сложность", "Difficulty", "enum", enum=("Низкая", "Средняя", "Высокая", "Очень высокая"), edit=False,
          expr="r.difficulty", fexpr="r.difficulty", importable=False),
        F("guide_rating", "Рейтинг гида", "Guide rating", "dec", edit=False, expr="g.rating", importable=False),
    ],
    ["t.name", "r.name", "gu.last_name"], ("start_date", "desc"), scope=_tour_scope, has_publish=True,
    related_sql={
        "equipment": "(SELECT GROUP_CONCAT(e.name ORDER BY e.name SEPARATOR '; ') FROM tour_equipment te JOIN equipment e ON e.id=te.equipment_id WHERE te.tour_id=t.id)",
        "bookings_count": "(SELECT COUNT(*) FROM booking b WHERE b.tour_id=t.id AND b.deleted_at IS NULL)",
    })

BOOKING = Entity(
    "booking", "Бронирования", "Bookings", "booking",
    ("JOIN tour tr ON tr.id=t.tour_id JOIN guide g ON g.id=tr.guide_id JOIN app_user gu ON gu.id=g.user_id "
     "JOIN tourist ts ON ts.id=t.tourist_id JOIN app_user tsu ON tsu.id=ts.user_id"),
    [
        F("id", "№", "ID", "int", edit=False),
        F("booking_date", "Дата", "Date", "datetime", edit=False),
        F("status", "Статус", "Status", "enum", enum=STATUSES, edit=False),
        F("people_count", "Человек", "People", "int", required=True, min=1, max=100),
        F("tour_id", "Тур", "Tour", "fk", required=True, fk="tour", alias="tour", expr="tr.name", fexpr="t.tour_id"),
        F("tourist_id", "Турист", "Tourist", "fk", required=True, fk="tourist", alias="tourist",
          expr="CONCAT(tsu.last_name,' ',tsu.first_name)", fexpr="t.tourist_id"),
    ],
    ["tr.name", "tsu.last_name", "t.id"], ("booking_date", "desc"), scope=_booking_scope,
    related_sql={"tour_dates": "CONCAT(tr.start_date,' – ',tr.end_date)", "guide": "CONCAT(gu.last_name,' ',gu.first_name)"})

REVIEW = Entity(
    "review", "Отзывы", "Reviews", "review",
    ("JOIN booking b ON b.id=t.booking_id JOIN tour tr ON tr.id=b.tour_id JOIN guide g ON g.id=tr.guide_id "
     "JOIN app_user gu ON gu.id=g.user_id JOIN tourist ts ON ts.id=b.tourist_id JOIN app_user tsu ON tsu.id=ts.user_id"),
    [
        F("id", "№", "ID", "int", edit=False),
        F("booking_id", "Бронирование", "Booking", "fk", required=True, fk="booking", alias="tour", expr="tr.name", fexpr="t.booking_id"),
        F("tourist", "Турист", "Tourist", edit=False, expr="CONCAT(tsu.last_name,' ',tsu.first_name)", importable=False),
        F("guide", "Гид", "Guide", edit=False, expr="CONCAT(gu.last_name,' ',gu.first_name)", importable=False),
        F("rating", "Оценка", "Rating", "int", required=True, min=1, max=5),
        F("comment", "Комментарий", "Comment", "textarea", required=True, maxlen=2000),
        F("review_date", "Дата", "Date", "date", required=True),
        F("status", "Модерация", "Moderation", "enum", enum=REVIEW_STATUSES, edit=False),
        F("is_published", "Опубликован", "Published", "bool", edit=False),
    ],
    ["t.comment", "tr.name", "tsu.last_name"], ("review_date", "desc"), scope=_review_scope)

ROUTE = Entity(
    "route", "Маршруты", "Routes", "route", "",
    [
        F("id", "№", "ID", "int", edit=False),
        F("name", "Название", "Name", required=True, maxlen=255),
        F("type", "Тип", "Type", "enum", required=True, enum=("Линейный", "Радиальный", "Кольцевой")),
        F("difficulty", "Сложность", "Difficulty", "enum", required=True, enum=("Низкая", "Средняя", "Высокая", "Очень высокая")),
        F("length_km", "Длина, км", "Length, km", "dec", required=True, min=0.01, max=99999),
        F("is_published", "Опубликован", "Published", "bool", edit=False),
        F("rivers", "Реки", "Rivers", edit=False, importable=False,
          expr="(SELECT GROUP_CONCAT(rv.name ORDER BY rv.name SEPARATOR ', ') FROM route_river rr JOIN river rv ON rv.id=rr.river_id WHERE rr.route_id=t.id)"),
    ],
    ["t.name"], ("id", "desc"), scope=_route_scope, has_publish=True)

EQUIPMENT = Entity(
    "equipment", "Снаряжение", "Equipment", "equipment", "JOIN equipment_category c ON c.id=t.category_id",
    [
        F("id", "№", "ID", "int", edit=False),
        F("name", "Название", "Name", required=True, maxlen=100),
        F("category_id", "Категория", "Category", "fk", required=True, fk="equipment_category", alias="category", expr="c.name", fexpr="t.category_id"),
    ],
    ["t.name", "c.name"], ("name", "asc"))

RIVER = Entity(
    "river", "Реки", "Rivers", "river", "",
    [
        F("id", "№", "ID", "int", edit=False),
        F("name", "Название", "Name", required=True, maxlen=100),
        F("length_km", "Длина, км", "Length, km", "dec", required=True, min=0.01, max=99999),
        F("hydropost_code", "Код гидропоста", "Hydropost code", maxlen=30),
    ],
    ["t.name"], ("name", "asc"))

_PERSON = [
    F("first_name", "Имя", "First name", required=True, maxlen=100, table="user", expr="u.first_name"),
    F("last_name", "Фамилия", "Last name", required=True, maxlen=100, table="user", expr="u.last_name"),
    F("phone", "Телефон", "Phone", "phone", table="user", expr="u.phone"),
    F("email", "Почта", "E-mail", "email", required=True, maxlen=100, table="user", expr="u.email"),
    F("login", "Логин", "Login", required=True, maxlen=50, table="user", expr="u.login", create_only=True),
    F("password", "Пароль", "Password", "password", required=True, table="user", listed=False, create_only=True, importable=False),
]

GUIDE = Entity(
    "guide", "Гиды", "Guides", "guide", "JOIN app_user u ON u.id=t.user_id JOIN qualification q ON q.id=t.qualification_id",
    [F("id", "№", "ID", "int", edit=False)] + _PERSON + [
        F("qualification_id", "Квалификация", "Qualification", "fk", required=True, fk="qualification",
          alias="qualification", expr="q.name", fexpr="t.qualification_id"),
        F("rating", "Рейтинг", "Rating", "dec", edit=False, importable=False),
        F("status", "Статус", "Status", "enum", enum=("Активен", "Неактивен")),
    ],
    ["u.last_name", "u.first_name", "u.email", "q.name"], ("rating", "desc"), scope=_guide_scope, creator="person")

TOURIST = Entity(
    "tourist", "Туристы", "Tourists", "tourist", "JOIN app_user u ON u.id=t.user_id",
    [F("id", "№", "ID", "int", edit=False)] + _PERSON + [
        F("emergency_phone", "Экстренный телефон", "Emergency phone", "phone", maxlen=20),
    ],
    ["u.last_name", "u.first_name", "u.email"], ("id", "desc"), scope=_tourist_scope, creator="person")

USER = Entity(
    "user", "Пользователи", "Users", "app_user", "",
    [
        F("id", "№", "ID", "int", edit=False),
        F("login", "Логин", "Login", required=True, maxlen=50, create_only=True),
        F("role", "Роль", "Role", "enum", required=True, enum=("tourist", "guide", "admin"), create_only=True),
        F("first_name", "Имя", "First name", required=True, maxlen=100),
        F("last_name", "Фамилия", "Last name", required=True, maxlen=100),
        F("email", "Почта", "E-mail", "email", required=True, maxlen=100),
        F("phone", "Телефон", "Phone", "phone"),
        F("password", "Пароль", "Password", "password", required=True, listed=False, create_only=True, importable=False),
        F("is_blocked", "Заблокирован", "Blocked", "bool", edit=False),
        F("totp_enabled", "2FA", "2FA", "bool", edit=False, importable=False),
        F("last_login_at", "Последний вход", "Last login", "datetime", edit=False, importable=False),
    ],
    ["t.login", "t.last_name", "t.email"], ("id", "desc"), creator="user")

ENTITIES = {e.key: e for e in (TOUR, BOOKING, REVIEW, ROUTE, EQUIPMENT, RIVER, GUIDE, TOURIST, USER)}
