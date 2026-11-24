import dbconnect as db


def counts():
    return {t: db.one(f"SELECT COUNT(*) n FROM `{t}`" + (" WHERE deleted_at IS NULL" if t in ("tour", "booking", "review", "route", "equipment", "guide", "tourist") else ""))["n"]
            for t in ("tour", "booking", "review", "route", "equipment", "guide", "tourist", "app_user")}


def imports_by_day(days=14):
    return db.query("SELECT DATE(created_at) d, COUNT(*) n FROM import_job WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL %s DAY) "
                    "GROUP BY d ORDER BY d", (days,))


def api_errors_by_day(days=14):
    return db.query("SELECT DATE(created_at) d, SUM(status_code IS NULL OR status_code>=400) errors, COUNT(*) total FROM api_request_log "
                    "WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL %s DAY) GROUP BY d ORDER BY d", (days,))


def users_by_role():
    return db.query("SELECT role, COUNT(*) n FROM app_user WHERE deleted_at IS NULL GROUP BY role ORDER BY n DESC")


def bookings_by_status():
    return db.query("SELECT status, COUNT(*) n FROM booking WHERE deleted_at IS NULL GROUP BY status ORDER BY n DESC")


def logins_by_day(days=14):
    return db.query("SELECT DATE(attempted_at) d, SUM(success) ok, SUM(1-success) failed FROM login_attempt "
                    "WHERE attempted_at >= DATE_SUB(CURDATE(), INTERVAL %s DAY) GROUP BY d ORDER BY d", (days,))
