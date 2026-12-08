from datetime import date, datetime

_lang = "ru"

TEXT = {
    # общие
    "app_title": ("Северный Урал", "North Ural"), "ok": ("ОК", "OK"), "cancel": ("Отмена", "Cancel"),
    "save": ("Сохранить", "Save"), "close": ("Закрыть", "Close"), "yes": ("Да", "Yes"), "no": ("Нет", "No"),
    "search": ("Поиск", "Search"), "find": ("Найти", "Find"), "filters": ("Фильтры", "Filters"),
    "reset": ("Сбросить", "Reset"), "apply": ("Применить", "Apply"), "create": ("Создать", "Create"),
    "edit": ("Редактировать", "Edit"), "delete": ("Удалить", "Delete"), "restore": ("Восстановить", "Restore"),
    "purge": ("Удалить навсегда", "Delete forever"), "refresh": ("Обновить", "Refresh"),
    "import": ("Импорт", "Import"), "export": ("Экспорт", "Export"), "details": ("Подробнее", "Details"),
    "back": ("Назад", "Back"), "forward": ("Вперёд", "Forward"), "logout": ("Выход", "Log out"),
    "list": ("Список", "List"), "trash": ("Корзина", "Trash"), "publish": ("Опубликовать", "Publish"),
    "unpublish": ("Снять с публикации", "Unpublish"), "page": ("Страница", "Page"), "of": ("из", "of"),
    "total": ("Всего", "Total"), "per_page": ("На странице", "Per page"), "columns": ("Колонки", "Columns"),
    "pin": ("Закрепить колонку", "Pin column"), "unpin": ("Открепить колонки", "Unpin columns"),
    "selected_only": ("Только выбранные строки", "Selected rows only"), "with_related": ("Со связанными данными", "Include related data"),
    "format": ("Формат", "Format"), "language": ("Язык", "Language"), "all": ("Все", "All"),
    # вход
    "login_title": ("Вход", "Sign in"), "login_ph": ("Введите логин:", "Login:"), "login_lbl": ("Логин", "Login"),
    "enable_2fa": ("Включить 2FA", "Enable 2FA"), "disable_2fa": ("Отключить 2FA", "Disable 2FA"),
    "2fa_enabled": ("Двухфакторная защита включена", "Two-factor protection enabled"), "2fa_disabled": ("Двухфакторная защита отключена", "Two-factor protection disabled"),
    "disable_2fa_pwd": ("Для отключения введите пароль", "Enter your password to disable"), "err_password": ("Неверный пароль", "Wrong password"), "password_ph": ("Введите пароль:", "Password:"),
    "sign_in": ("Войти", "Sign in"), "register": ("Регистрация", "Register"), "forgot": ("Забыли пароль", "Forgot password"),
    "as_guest": ("Продолжить как гость", "Continue as guest"),
    "forgot_text": ("Пароль сбрасывает администратор. Обратитесь к нему — вы получите временный пароль и смените его при входе.",
                    "Passwords are reset by an administrator. Contact them to get a temporary password, then change it at sign-in."),
    "totp_title": ("Двухфакторная аутентификация", "Two-factor authentication"),
    "totp_prompt": ("Введите 6-значный код из приложения-аутентификатора или резервный код:",
                    "Enter the 6-digit code from your authenticator app or a backup code:"),
    "totp_setup": ("Подключите приложение (Google Authenticator, Aegis, 2FAS): отсканируйте QR-код или введите ключ вручную, затем введите код.",
                   "Connect an authenticator app (Google Authenticator, Aegis, 2FAS): scan the QR code or enter the key manually, then type the code."),
    "totp_secret": ("Ключ", "Key"), "backup_codes": ("Резервные коды", "Backup codes"),
    "backup_hint": ("Сохраните эти коды в надёжном месте. Каждый подходит один раз.", "Store these codes safely. Each works once."),
    "admin_2fa_required": ("Для администратора вход с двухфакторной аутентификацией обязателен.", "Two-factor authentication is mandatory for administrators."),
    "change_password": ("Смена пароля", "Change password"), "old_password": ("Текущий пароль", "Current password"),
    "new_password": ("Новый пароль", "New password"), "must_change": ("Администратор сбросил пароль — задайте новый.", "An administrator reset your password — set a new one."),
    # ошибки
    "err_login": ("Неверный логин или пароль", "Wrong login or password"), "err_blocked": ("Учётная запись заблокирована", "Account is blocked"),
    "err_locked": ("Слишком много попыток. Повторите через {minutes} мин.", "Too many attempts. Try again in {minutes} min."),
    "err_totp": ("Неверный код", "Wrong code"), "err_required": ("Обязательное поле", "Required field"),
    "err_range": ("Допустимо от {min} до {max}", "Allowed from {min} to {max}"), "err_format": ("Неверный формат", "Invalid format"),
    "err_enum": ("Допустимые значения: {values}", "Allowed values: {values}"), "err_email": ("Введите корректную почту", "Enter a valid e-mail"),
    "err_phone": ("Телефон: 10–15 цифр, можно с +", "Phone: 10–15 digits, optional +"), "err_maxlen": ("Не длиннее {n} символов", "At most {n} characters"),
    "err_dates": ("Окончание раньше начала", "End is before start"), "err_duplicate": ("Такая запись уже существует", "Such a record already exists"),
    "err_check": ("Значение нарушает ограничение базы данных", "Value violates a database constraint"),
    "err_fk_restrict": ("Нельзя удалить: на запись ссылаются другие данные", "Cannot delete: other data refers to this record"),
    "err_fk_missing": ("Связанная запись не найдена", "Related record not found"), "err_state": ("Недопустимый переход состояния", "Illegal state transition"),
    "err_not_found": ("Запись не найдена", "Record not found"), "err_no_seats": ("Свободных мест: {free}", "Free seats: {free}"),
    "err_tour_unavailable": ("Тур недоступен для бронирования", "Tour is not available"),
    "err_transition": ("Переход «{current}» → «{new}» запрещён", "Transition “{current}” → “{new}” is not allowed"),
    "err_review_not_completed": ("Отзыв можно оставить только на завершённое бронирование", "A review needs a completed booking"),
    "err_review_exists": ("Отзыв на это бронирование уже есть", "A review for this booking already exists"),
    "err_reason_required": ("Укажите причину отклонения", "Specify a rejection reason"),
    "err_old_password": ("Текущий пароль неверный", "Current password is wrong"),
    "err_login_short": ("Логин — не короче 3 символов", "Login must be at least 3 characters"), "err_name": ("Укажите имя и фамилию", "Enter first and last name"),
    "pwd_len": ("Пароль — не короче 8 символов", "Password must be at least 8 characters"), "pwd_letter": ("Нужна хотя бы одна буква", "At least one letter required"),
    "pwd_digit": ("Нужна хотя бы одна цифра", "At least one digit required"),
    "err_denied": ("Недостаточно прав", "Access denied"), "err_db": ("Ошибка базы данных: {e}", "Database error: {e}"),
    "err_offline": ("Нет связи с базой данных", "No database connection"),
    # меню
    "nav_home": ("Главная", "Home"), "nav_tour": ("Туры", "Tours"), "nav_booking": ("Бронирования", "Bookings"),
    "nav_review": ("Отзывы", "Reviews"), "nav_route": ("Маршруты", "Routes"), "nav_equipment": ("Снаряжение", "Equipment"),
    "nav_river": ("Реки", "Rivers"), "nav_guide": ("Гиды", "Guides"), "nav_tourist": ("Туристы", "Tourists"),
    "nav_notifications": ("Уведомления", "Notifications"), "nav_admin": ("Администрирование", "Administration"),
    "nav_profile": ("Профиль", "Profile"),
    # админка
    "adm_users": ("Пользователи", "Users"), "adm_api": ("Внешние API", "External APIs"), "adm_cache": ("Кеш", "Cache"),
    "adm_stats": ("Статистика", "Statistics"), "adm_audit": ("Журнал аудита", "Audit log"), "adm_logs": ("Логи", "Logs"),
    "adm_imports": ("Импорты", "Imports"), "set_role": ("Назначить роль", "Set role"), "block": ("Заблокировать", "Block"),
    "unblock": ("Разблокировать", "Unblock"), "reset_pwd": ("Сбросить пароль", "Reset password"), "reset_2fa": ("Сбросить 2FA", "Reset 2FA"),
    "end_sessions": ("Завершить сессии", "End sessions"), "temp_password": ("Временный пароль (покажите пользователю один раз):", "Temporary password (show it to the user once):"),
    "test_conn": ("Проверить соединение", "Test connection"), "sync_now": ("Синхронизировать", "Sync now"),
    "clear_expired": ("Очистить устаревшее", "Clear expired"), "clear_all": ("Очистить всё", "Clear all"),
    "rotate_logs": ("Ротация логов", "Rotate logs"), "log_level": ("Уровень логирования", "Log level"),
    # уведомления
    "notif_types": ("Типы уведомлений", "Notification types"), "popup": ("Всплывающие", "Pop-up"), "os_notify": ("Системные", "System"),
    "mark_read": ("Отметить прочитанными", "Mark as read"), "t_booking": ("Бронирования", "Bookings"), "t_tour": ("Туры", "Tours"),
    "t_review": ("Отзывы", "Reviews"), "t_system": ("Системные", "System"), "t_import": ("Импорт", "Import"), "t_api": ("Внешние API", "External APIs"),
    # турист
    "nav_trips": ("Мои бронирования", "My bookings"), "nav_find": ("Найти тур", "Find a tour"), "nav_backup": ("Резервные копии", "Backups"),
    "hello": ("Здравствуйте, {name}!", "Hello, {name}!"), "hello_sub": ("Выберите приключение на Северном Урале", "Pick an adventure in the Northern Urals"),
    "any": ("Любая", "Any"), "book": ("Забронировать", "Book"), "cancel_booking": ("Отменить бронь", "Cancel booking"),
    "write_review": ("Оставить отзыв", "Write a review"), "review_sent": ("Отзыв отправлен", "Review sent"), "free_seats": ("Свободно мест: {n}", "Seats left: {n}"),
    "difficulty": ("Сложность", "Difficulty"), "people": ("Количество человек", "Number of people"), "upcoming": ("Ближайшие", "Upcoming"),
    "past": ("Прошедшие", "Past"), "cancelled": ("Отменённые", "Cancelled"), "no_trips": ("Пока нет поездок. Выберите тур на главной странице.", "No trips yet. Pick a tour on the main page."),
    "booking_created": ("Бронирование создано. Гид подтвердит его в ближайшее время.", "Booking created. The guide will confirm it soon."),
    "no_results": ("Ничего не найдено", "Nothing found"), "your_rating": ("Ваша оценка", "Your rating"), "your_comment": ("Ваш комментарий", "Your comment"),
    "st_new": ("Ожидает подтверждения", "Waiting for confirmation"), "st_work": ("Подтверждено", "Confirmed"), "st_done": ("Поездка состоялась", "Completed"),
    "st_cancel": ("Отменено", "Cancelled"), "tour_details": ("О туре", "About the tour"), "rivers": ("Реки", "Rivers"), "equipment": ("Снаряжение", "Equipment"),
    "guide_lbl": ("Гид", "Guide"), "route_lbl": ("Маршрут", "Route"), "dates_lbl": ("Даты", "Dates"),
    # админка: резервные копии, мастер импорта
    "backup_create": ("Создать копию", "Create backup"), "backup_restore": ("Восстановить", "Restore"), "backup_verify": ("Проверить", "Verify"),
    "backup_folder": ("Папка копий", "Backup folder"), "backup_every": ("Автокопия каждые, ч (0 — выкл.)", "Auto-backup every, h (0 = off)"),
    "backup_keep": ("Хранить копий", "Keep backups"), "backup_confirm": ("Все текущие данные будут заменены данными из копии. Продолжить?", "All current data will be replaced by the backup. Continue?"),
    "step_file": ("Файл", "File"), "step_map": ("Сопоставление", "Mapping"), "step_preview": ("Предпросмотр", "Preview"), "step_result": ("Результат", "Result"),
    "next": ("Далее", "Next"), "download_template": ("Скачать шаблон", "Download template"), "encoding": ("Кодировка", "Encoding"), "delimiter": ("Разделитель", "Delimiter"),
    "auto": ("Авто", "Auto"), "skip_col": ("— пропустить —", "— skip —"), "file_column": ("Колонка файла", "File column"), "example": ("Пример", "Example"),
    "target_field": ("Поле в программе", "Target field"), "save_mapping": ("Сохранить сопоставление", "Save mapping"), "saved_mappings": ("Сохранённые сопоставления", "Saved mappings"),
    "missing_required": ("Не сопоставлены обязательные поля: {fields}", "Required fields not mapped: {fields}"), "rows_with_errors": ("Строк в файле: {total}, с ошибками: {bad}", "Rows in file: {total}, with errors: {bad}"),
    "save_error_report": ("Сохранить отчёт об ошибках", "Save error report"),
    # прочее
    "saved_filters": ("Сохранённые фильтры", "Saved filters"), "save_filter": ("Сохранить фильтр", "Save filter"),
    "filter_name": ("Название фильтра", "Filter name"), "import_done": ("Импорт завершён: принято {ok}, ошибок {err}", "Import finished: {ok} accepted, {err} errors"),
    "import_rolled_back": ("Импорт отменён, данные не изменены (ошибок: {err})", "Import cancelled, no data changed ({err} errors)"),
    "mode_all": ("Всё или ничего (откат при ошибке)", "All or nothing (rollback on error)"), "mode_skip": ("Пропускать строки с ошибками", "Skip rows with errors"),
    "exported": ("Файл сохранён: {path}", "File saved: {path}"), "online": ("онлайн", "online"), "offline": ("офлайн", "offline"),
    "role": ("Роль", "Role"), "confirm_delete": ("Переместить запись в корзину?", "Move the record to the trash?"),
    "confirm_purge": ("Удалить навсегда? Это нельзя отменить.", "Delete forever? This cannot be undone."),
    # гид и гость в стиле туриста, фото, карта, погода
    "nav_mytours": ("Мои туры", "My tours"), "nav_tables": ("Таблицы", "Data tables"), "sign_in_short": ("Войти", "Sign in"),
    "hello_guest": ("Добро пожаловать!", "Welcome!"),
    "hello_guest_sub": ("Смотрите туры, гидов и отзывы. Чтобы забронировать, войдите в аккаунт.", "Browse tours, guides and reviews. Sign in to book."),
    "hello_guide": ("Здравствуйте, {name}!", "Hello, {name}!"), "hello_guide_sub": ("Ваши туры, заявки и отзывы — в одном месте", "Your tours, requests and reviews in one place"),
    "login_to_book": ("Чтобы забронировать тур, войдите в аккаунт туриста.", "Sign in with a tourist account to book a tour."),
    "photo_upload": ("Загрузить фото", "Upload photo"), "photo_remove": ("Удалить фото", "Remove photo"), "photo_btn": ("Фото…", "Photo…"),
    "photo_saved": ("Фото сохранено", "Photo saved"), "photo_removed": ("Фото удалено", "Photo removed"), "photo_pick": ("Выберите фото", "Choose a photo"),
    "photo_err_empty": ("Файл пустой", "The file is empty"), "photo_err_big": ("Файл больше {mb} МБ", "The file is larger than {mb} MB"),
    "photo_err_format": ("Это не изображение или формат не поддерживается (JPEG, PNG, WebP, BMP, GIF)", "Not an image, or the format is not supported (JPEG, PNG, WebP, BMP, GIF)"),
    "my_photo": ("Моё фото", "My photo"),
    "weather": ("Погода", "Weather"), "weather_loading": ("Загружаем погоду…", "Loading weather…"),
    "weather_now": ("Сейчас в районе старта", "Now near the start"), "weather_feels": ("ощущается как", "feels like"),
    "weather_wind": ("ветер", "wind"), "weather_humidity": ("влажность", "humidity"), "wind_unit": ("м/с", "m/s"),
    "weather_forecast": ("Прогноз на даты тура", "Forecast for the tour dates"),
    "weather_later": ("Прогноз на даты тура появится за 5 суток до начала.", "The forecast for the tour dates will appear 5 days before it starts."),
    "weather_past": ("Тур уже завершён.", "The tour is over."), "weather_noforecast": ("Прогноз на даты тура сейчас недоступен.", "The forecast is unavailable right now."),
    "weather_stale": ("данные могут быть устаревшими", "data may be outdated"),
    "weather_err_nokey": ("Погода недоступна: в разделе «Внешние API» не задан ключ OpenWeather.", "Weather unavailable: no OpenWeather key is set in External APIs."),
    "weather_err_disabled": ("Погода недоступна: источник OpenWeather отключён.", "Weather unavailable: the OpenWeather source is disabled."),
    "weather_err_network": ("Погода недоступна: нет связи с сервисом.", "Weather unavailable: cannot reach the service."),
    "weather_err_nopoints": ("Погода недоступна: у маршрута нет координат.", "Weather unavailable: the route has no coordinates."),
    "map": ("Карта маршрута", "Route map"), "map_expand": ("Развернуть карту", "Expand map"), "map_fit": ("Весь маршрут", "Fit route"),
    "map_help": ("Колесо мыши — масштаб, перетаскивание — перемещение", "Mouse wheel — zoom, drag — move"), "map_loading": ("Загружаем карту…", "Loading map…"),
    "map_no_points": ("Для этого маршрута не заданы координаты — карта недоступна.", "This route has no coordinates, so the map is unavailable."),
    "map_err": ("Карта недоступна: {e}", "Map unavailable: {e}"), "map_attr": ("© участники OpenStreetMap", "© OpenStreetMap contributors"),
    "qualification": ("Квалификация", "Qualification"), "rating": ("Рейтинг", "Rating"), "no_rating": ("оценок пока нет", "no ratings yet"),
    "guide_tours": ("Ближайшие туры", "Upcoming tours"), "no_tours": ("Ближайших туров нет", "No upcoming tours"),
    "contacts": ("Контакты", "Contacts"), "contacts_login": ("Контакты гида доступны после входа в аккаунт.", "Guide contacts are available after you sign in."),
    "start_tour": ("Начать тур", "Start tour"), "finish_tour": ("Завершить тур", "Finish tour"), "cancel_tour": ("Отменить тур", "Cancel tour"),
    "confirm_cancel_tour": ("Отменить тур? Активные бронирования тоже будут отменены.", "Cancel the tour? Active bookings will be cancelled too."),
    "new_tour": ("Новый тур", "New tour"), "change": ("Изменить", "Edit"), "seats_taken": ("Занято мест: {taken} из {total}", "Seats taken: {taken} of {total}"),
    "st_published": ("Опубликован", "Published"), "st_draft": ("Черновик", "Draft"), "reload": ("Обновить", "Refresh"),
    "confirm_booking": ("Подтвердить", "Confirm"), "finish_booking": ("Завершить", "Complete"), "new_booking": ("Новое бронирование", "New booking"),
    "tourist_lbl": ("Турист", "Tourist"), "booked_on": ("Оформлено", "Booked"), "no_bookings": ("Бронирований нет", "No bookings"),
    "bk_new": ("Ожидают", "Pending"), "bk_work": ("Подтверждены", "Confirmed"), "bk_done": ("Завершены", "Completed"), "bk_cancel": ("Отменены", "Cancelled"),
    "mod_pending": ("На модерации", "Under moderation"), "mod_published": ("Опубликован", "Published"), "mod_rejected": ("Отклонён", "Rejected"),
    "reason": ("Причина", "Reason"), "reviews_empty_guide": ("Отзывов о ваших турах пока нет", "No reviews of your tours yet"),
    "route_points": ("Точки маршрута", "Route points"), "pt_title": ("Название", "Title"), "pt_lat": ("Широта", "Latitude"), "pt_lon": ("Долгота", "Longitude"),
    "pt_add": ("Добавить точку", "Add point"), "pt_del": ("Удалить точку", "Remove point"), "pt_up": ("Выше", "Up"), "pt_down": ("Ниже", "Down"),
    "pt_hint": ("Точки — в порядке следования по маршруту. Первая точка — старт: по ней берётся погода. Координаты в градусах, например 60.69 и 60.43.",
                "Points follow the route order. The first point is the start and is used for the weather. Coordinates in degrees, e.g. 60.69 and 60.43."),
    "geo_err_coords": ("Точка {n}: неверные координаты (широта −90…90, долгота −180…180)", "Point {n}: invalid coordinates (latitude −90…90, longitude −180…180)"),
}

ENUM_EN = {
    "Новый": "New", "В работе": "In progress", "Завершён": "Completed", "Отменён": "Cancelled", "Активен": "Active", "Неактивен": "Inactive",
    "Линейный": "Linear", "Радиальный": "Radial", "Кольцевой": "Circular", "Низкая": "Low", "Средняя": "Medium", "Высокая": "High",
    "Очень высокая": "Very high", "tourist": "Tourist", "guide": "Guide", "admin": "Administrator",
    "guest": "Guest", "Личное": "Personal", "Бивачное": "Bivouac", "Общегрупповое": "Group", "Специальное": "Special",
}


def set_language(lang: str):
    global _lang
    _lang = lang if lang in ("ru", "en") else "ru"


def language() -> str:
    return _lang


def tr(key: str, **kw) -> str:
    pair = TEXT.get(key)
    s = pair[0 if _lang == "ru" else 1] if pair else key
    return s.format(**kw) if kw else s


def tr_value(v):
    if v is None:
        return ""
    if _lang == "en" and isinstance(v, str):
        return ENUM_EN.get(v, v)
    if _lang == "ru" and v in ("tourist", "guide", "admin", "guest"):
        return {"tourist": "Турист", "guide": "Гид", "admin": "Администратор", "guest": "Гость"}[v]
    return v


def label(f) -> str:
    return f.ru if _lang == "ru" else f.en


def fmt_date(d) -> str:
    if not d:
        return ""
    if isinstance(d, str):
        return d
    return d.strftime("%d.%m.%Y") if _lang == "ru" else d.strftime("%m/%d/%Y")


def fmt_datetime(d) -> str:
    if not d:
        return ""
    if isinstance(d, str):
        return d
    if not isinstance(d, datetime):
        return fmt_date(d)
    return d.strftime("%d.%m.%Y %H:%M") if _lang == "ru" else d.strftime("%m/%d/%Y %I:%M %p")


def fmt_number(n, decimals=2) -> str:
    """ru: 1 234,50 — en: 1,234.50."""
    if n is None or n == "":
        return ""
    s = f"{float(n):,.{decimals}f}"
    return s.replace(",", " ").replace(".", ",") if _lang == "ru" else s


def fmt_cell(f, v) -> str:
    if v is None:
        return ""
    if f.kind == "bool":
        return tr("yes") if v else tr("no")
    if f.kind == "date":
        return fmt_date(v)
    if f.kind == "datetime":
        return fmt_datetime(v)
    if f.kind == "dec":
        return fmt_number(v)
    if f.kind == "enum":
        return tr_value(v)
    if f.name == "status":
        return tr_value(v)
    return str(v)
