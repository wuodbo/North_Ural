import pymysql

import dbconnect as db
from core import audit, auth, notify, rbac
from core.repo import ConflictError, Repo

TRANSITIONS = {
    "tour": {"Новый": ["В работе", "Отменён"], "В работе": ["Завершён", "Отменён"]},
    "booking": {"Новый": ["В работе", "Отменён"], "В работе": ["Завершён", "Отменён"]},
    "review": {"Новый": ["В работе"], "В работе": ["Завершён"]},
    "import_job": {"Новый": ["В работе", "Отменён"], "В работе": ["Завершён", "Отменён"]},
}


class StateError(Exception):
    def __init__(self, key, **params):
        super().__init__(key)
        self.key, self.params = key, params


def next_states(entity: str, current: str) -> list:
    return TRANSITIONS.get(entity, {}).get(current, [])


def _free_seats(cur, tour_id):
    cur.execute("SELECT total_seats, status, is_published FROM tour WHERE id=%s AND deleted_at IS NULL FOR UPDATE", (tour_id,))
    t = cur.fetchone()
    if not t:
        raise StateError("err_not_found")
    cur.execute("SELECT COALESCE(SUM(people_count),0) AS n FROM booking WHERE tour_id=%s AND deleted_at IS NULL AND status<>'Отменён'", (tour_id,))
    return t, t["total_seats"] - int(cur.fetchone()["n"])


def _tourist_id_of(user):
    r = db.one("SELECT id FROM tourist WHERE user_id=%s AND deleted_at IS NULL", (user["id"],))
    return r["id"] if r else None


def _guide_user_of_tour(cur, tour_id):
    cur.execute("SELECT g.user_id, t.name FROM tour t JOIN guide g ON g.id=t.guide_id WHERE t.id=%s", (tour_id,))
    return cur.fetchone()


# бронирование
def create_booking(user, tour_id: int, people: int, tourist_id: int = None) -> int:
    rbac.require(user["role"], "booking", "create")
    if people < 1:
        raise StateError("err_range")
    if user["role"] == "tourist":
        tourist_id = _tourist_id_of(user)
    if user["role"] == "guide" and not db.one("SELECT 1 FROM tour t JOIN guide g ON g.id=t.guide_id WHERE t.id=%s AND g.user_id=%s AND t.deleted_at IS NULL",
                                              (tour_id, user["id"])):
        raise rbac.PermissionDenied("Гид оформляет бронирования только на свои туры")
    if not tourist_id:
        raise StateError("err_required")
    if user["role"] == "guide" and not db.one(                      # гид бронирует только за туристов, уже записанных на его туры
            "SELECT 1 FROM booking b JOIN tour t ON t.id=b.tour_id JOIN guide g ON g.id=t.guide_id "
            "WHERE b.tourist_id=%s AND b.deleted_at IS NULL AND g.user_id=%s", (tourist_id, user["id"])):
        raise rbac.PermissionDenied("Гид оформляет бронирования только для туристов своих туров")
    with db.transaction("SERIALIZABLE") as cur:       # строгая изоляция: места не «перепродаются» параллельными бронированиями
        t, free = _free_seats(cur, tour_id)
        if not t["is_published"] or t["status"] not in ("Новый", "В работе"):
            raise StateError("err_tour_unavailable")
        if people > free:
            raise StateError("err_no_seats", free=free)
        cur.execute("INSERT INTO booking(status, people_count, tour_id, tourist_id, created_by) VALUES ('Новый',%s,%s,%s,%s)",
                    (people, tour_id, tourist_id, user["id"]))
        bid = cur.lastrowid
        audit.log(auth.actor(user), "create", "booking", bid, new={"tour_id": tour_id, "people": people}, cur=cur)
        g = _guide_user_of_tour(cur, tour_id)
        notify.send(g["user_id"], "booking", "Новое бронирование", f"Тур «{g['name']}»: {people} чел.", cur)
    return bid


def change_booking(user, booking_id: int, new: str):
    b = Repo("booking", user)               # проверит видимость строки (ограничение по роли)
    row = b.get(booking_id)
    if not row:
        raise StateError("err_not_found")
    if user["role"] == "tourist":
        if new != "Отменён":
            raise rbac.PermissionDenied("Турист может только отменить своё бронирование")
    else:
        rbac.require(user["role"], "booking", "state")
    _transition(user, "booking", booking_id, row["status"], new, "booking")
    t = db.one("SELECT u.id FROM booking b JOIN tourist ts ON ts.id=b.tourist_id JOIN app_user u ON u.id=ts.user_id WHERE b.id=%s", (booking_id,))
    if t and t["id"] != user["id"]:
        notify.send(t["id"], "booking", f"Бронирование №{booking_id}: {new}", "")


# тур
def change_tour(user, tour_id: int, new: str):
    row = Repo("tour", user).get(tour_id)
    if not row:
        raise StateError("err_not_found")
    rbac.require(user["role"], "tour", "state")
    with db.transaction() as cur:
        cur.execute("SELECT status FROM tour WHERE id=%s FOR UPDATE", (tour_id,))
        cur_status = cur.fetchone()["status"]
        _check(cur_status, new, "tour")
        try:
            cur.execute("UPDATE tour SET status=%s, is_published=IF(%s='Отменён',0,is_published) WHERE id=%s", (new, new, tour_id))
        except pymysql.MySQLError as e:
            raise StateError("err_state") if e.args[0] == 1644 else e
        audit.log(auth.actor(user), "state", "tour", tour_id, {"status": cur_status}, {"status": new}, cur)
        if new == "Отменён":                                  # каскад: отменяем активные бронирования
            cur.execute("SELECT b.id, u.id AS uid FROM booking b JOIN tourist ts ON ts.id=b.tourist_id JOIN app_user u ON u.id=ts.user_id "
                        "WHERE b.tour_id=%s AND b.status IN ('Новый','В работе') AND b.deleted_at IS NULL", (tour_id,))
            for r in cur.fetchall():
                cur.execute("UPDATE booking SET status='Отменён' WHERE id=%s", (r["id"],))
                notify.send(r["uid"], "tour", "Тур отменён", f"Бронирование №{r['id']} отменено.", cur)


# отзыв
def create_review(user, booking_id: int, rating: int, comment: str) -> int:
    rbac.require(user["role"], "review", "create")
    b = db.one("SELECT b.status, b.tourist_id, tr.name FROM booking b JOIN tour tr ON tr.id=b.tour_id WHERE b.id=%s AND b.deleted_at IS NULL",
               (booking_id,))
    if not b:
        raise StateError("err_not_found")
    if user["role"] == "tourist" and b["tourist_id"] != _tourist_id_of(user):
        raise rbac.PermissionDenied("Можно оставить отзыв только на своё бронирование")
    if b["status"] != "Завершён":
        raise StateError("err_review_not_completed")
    if db.one("SELECT 1 FROM review WHERE booking_id=%s", (booking_id,)):
        raise StateError("err_review_exists")
    if not 1 <= rating <= 5 or len(comment.strip()) < 5:
        raise StateError("err_range")
    with db.transaction() as cur:
        cur.execute("INSERT INTO review(booking_id, rating, comment, review_date) VALUES (%s,%s,%s,CURDATE())",
                    (booking_id, rating, comment.strip()))
        rid = cur.lastrowid
        audit.log(auth.actor(user), "create", "review", rid, new={"booking_id": booking_id, "rating": rating}, cur=cur)
        notify.send_to_roles(["admin"], "review", "Новый отзыв на модерации", f"Тур «{b['name']}», оценка {rating}", cur)
    return rid


def review_take(user, review_id: int):
    rbac.require(user["role"], "review", "moderate")
    _transition(user, "review", review_id, None, "В работе", "review", moderator=user["id"])


def review_decide(user, review_id: int, approve: bool, reason: str = None):
    rbac.require(user["role"], "review", "moderate")
    if not approve and not (reason or "").strip():
        raise StateError("err_reason_required")
    with db.transaction() as cur:
        cur.execute("SELECT r.status, tr.guide_id, tr.name, tu.id AS tuid FROM review r JOIN booking b ON b.id=r.booking_id "
                    "JOIN tour tr ON tr.id=b.tour_id JOIN tourist ts ON ts.id=b.tourist_id JOIN app_user tu ON tu.id=ts.user_id "
                    "WHERE r.id=%s FOR UPDATE", (review_id,))
        r = cur.fetchone()
        if not r:
            raise StateError("err_not_found")
        _check(r["status"], "Завершён", "review")
        cur.execute("UPDATE review SET status='Завершён', is_published=%s, reject_reason=%s, moderated_by=%s WHERE id=%s",
                    (int(approve), None if approve else reason.strip(), user["id"], review_id))
        recompute_guide_rating(cur, r["guide_id"])
        audit.log(auth.actor(user), "state", "review", review_id, {"status": r["status"]},
                  {"status": "Завершён", "published": int(approve), "reason": reason}, cur)
        notify.send(r["tuid"], "review", "Отзыв опубликован" if approve else "Отзыв отклонён",
                    f"Тур «{r['name']}»" + ("" if approve else f": {reason}"), cur)


def recompute_guide_rating(cur, guide_id):
    cur.execute("UPDATE guide SET rating=COALESCE((SELECT ROUND(AVG(r.rating),2) FROM review r JOIN booking b ON b.id=r.booking_id "
                "JOIN tour t ON t.id=b.tour_id WHERE t.guide_id=%s AND r.is_published=1 AND r.deleted_at IS NULL),0) WHERE id=%s",
                (guide_id, guide_id))


# общее
def _check(current, new, entity):
    if new not in next_states(entity, current):
        raise StateError("err_transition", current=current, new=new)


def _transition(user, entity, id_, current, new, table, moderator=None):
    with db.transaction() as cur:
        cur.execute(f"SELECT status FROM `{table}` WHERE id=%s FOR UPDATE", (id_,))
        row = cur.fetchone()
        if not row:
            raise StateError("err_not_found")
        _check(row["status"], new, entity)
        extra = ", moderated_by=%s" if moderator else ""
        cur.execute(f"UPDATE `{table}` SET status=%s{extra} WHERE id=%s", (new, *( [moderator] if moderator else []), id_))
        audit.log(auth.actor(user), "state", entity, id_, {"status": row["status"]}, {"status": new}, cur)
