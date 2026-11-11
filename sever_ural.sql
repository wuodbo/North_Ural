-- =====================================================================
--  «Северный Урал» — схема БД
--  3НФ, FK (CASCADE / SET NULL / RESTRICT), CHECK, UNIQUE, ENUM,
--  индексы, мягкое удаление (deleted_at), триггеры допустимых переходов.
-- =====================================================================
CREATE DATABASE IF NOT EXISTS sever_ural CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE sever_ural;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS route_point, tour_photo, guide_photo, import_mapping, schema_migration, api_request_log, api_cache, api_source, app_setting, saved_filter, audit_log,
  notification_setting, notification, import_job, guest_guide_view, guest_tour_view, guest, review,
  booking, tour_equipment, tour, equipment, equipment_category, route_river, river, route, tourist,
  guide, qualification, login_attempt, user_session, backup_code, app_user;
SET FOREIGN_KEY_CHECKS = 1;

-- ---------------------------------------------------------------- Пользователи и безопасность
CREATE TABLE app_user (
  id                   INT AUTO_INCREMENT PRIMARY KEY,
  login                VARCHAR(50)  NOT NULL,
  password_hash        VARCHAR(100) NOT NULL COMMENT 'bcrypt',
  role                 ENUM('tourist','guide','admin') NOT NULL COMMENT 'tourist=турист, guide=гид, admin=администратор',
  first_name           VARCHAR(100) NOT NULL,
  last_name            VARCHAR(100) NOT NULL,
  email                VARCHAR(100) NOT NULL,
  phone                VARCHAR(20)  NULL,
  is_blocked           TINYINT(1)   NOT NULL DEFAULT 0,
  failed_attempts      SMALLINT     NOT NULL DEFAULT 0,
  locked_until         DATETIME     NULL,
  totp_secret          VARCHAR(255) NULL COMMENT 'секрет TOTP, зашифрован Fernet',
  totp_enabled         TINYINT(1)   NOT NULL DEFAULT 0,
  must_change_password TINYINT(1)   NOT NULL DEFAULT 0,
  language             ENUM('ru','en') NOT NULL DEFAULT 'ru',
  last_login_at        DATETIME     NULL,
  created_at           DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at           DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  deleted_at           DATETIME     NULL,
  CONSTRAINT uq_user_login UNIQUE (login),
  CONSTRAINT uq_user_email UNIQUE (email),
  CONSTRAINT ck_user_login CHECK (CHAR_LENGTH(login) >= 3),
  CONSTRAINT ck_user_email CHECK (email LIKE '%@%'),
  CONSTRAINT ck_user_attempts CHECK (failed_attempts >= 0),
  INDEX ix_user_role (role),
  INDEX ix_user_deleted (deleted_at),
  INDEX ix_user_name (last_name, first_name)
) ENGINE=InnoDB COMMENT='Учётные записи (все роли)';

CREATE TABLE backup_code (
  id        INT AUTO_INCREMENT PRIMARY KEY,
  user_id   INT NOT NULL,
  code_hash VARCHAR(100) NOT NULL,
  used_at   DATETIME NULL,
  CONSTRAINT fk_backup_user FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE,
  INDEX ix_backup_user (user_id)
) ENGINE=InnoDB COMMENT='Резервные коды 2FA (хранятся только хэши)';

CREATE TABLE user_session (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  user_id      INT NOT NULL,
  token_hash   CHAR(64) NOT NULL,
  client_info  VARCHAR(200) NULL,
  second_factor_ok TINYINT(1) NOT NULL DEFAULT 0,
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_seen_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  expires_at   DATETIME NOT NULL,
  revoked_at   DATETIME NULL,
  CONSTRAINT fk_session_user FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE,
  CONSTRAINT uq_session_token UNIQUE (token_hash),
  INDEX ix_session_user (user_id, revoked_at)
) ENGINE=InnoDB COMMENT='Сессии пользователей';

CREATE TABLE login_attempt (
  id           BIGINT AUTO_INCREMENT PRIMARY KEY,
  login        VARCHAR(50) NOT NULL,
  success      TINYINT(1) NOT NULL,
  client_info  VARCHAR(200) NULL,
  attempted_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX ix_attempt_login (login, attempted_at)
) ENGINE=InnoDB COMMENT='Попытки входа (ограничение перебора)';

-- ---------------------------------------------------------------- Справочники
CREATE TABLE qualification (
  id   INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  CONSTRAINT uq_qualification UNIQUE (name)
) ENGINE=InnoDB COMMENT='Справочник квалификаций гидов';

CREATE TABLE equipment_category (
  id   INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  CONSTRAINT uq_equipment_category UNIQUE (name)
) ENGINE=InnoDB COMMENT='Справочник категорий снаряжения';

CREATE TABLE river (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  name         VARCHAR(100) NOT NULL,
  length_km    DECIMAL(7,2) NOT NULL,
  hydropost_code VARCHAR(30) NULL COMMENT 'код гидропоста для API уровней воды',
  deleted_at   DATETIME NULL,
  CONSTRAINT uq_river_name UNIQUE (name),
  CONSTRAINT ck_river_length CHECK (length_km > 0)
) ENGINE=InnoDB COMMENT='Справочник рек';

-- ---------------------------------------------------------------- Профили
CREATE TABLE guide (
  id               INT AUTO_INCREMENT PRIMARY KEY,
  user_id          INT NOT NULL,
  qualification_id INT NOT NULL,
  rating           DECIMAL(3,2) NOT NULL DEFAULT 0,
  status           ENUM('Активен','Неактивен') NOT NULL DEFAULT 'Активен',
  deleted_at       DATETIME NULL,
  CONSTRAINT uq_guide_user UNIQUE (user_id),
  CONSTRAINT fk_guide_user FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE,
  CONSTRAINT fk_guide_qual FOREIGN KEY (qualification_id) REFERENCES qualification(id) ON DELETE RESTRICT,
  CONSTRAINT ck_guide_rating CHECK (rating BETWEEN 0 AND 5),
  INDEX ix_guide_qual (qualification_id),
  INDEX ix_guide_status (status),
  INDEX ix_guide_rating (rating)
) ENGINE=InnoDB COMMENT='Профиль гида (1:1 с app_user)';

CREATE TABLE tourist (
  id              INT AUTO_INCREMENT PRIMARY KEY,
  user_id         INT NOT NULL,
  emergency_phone VARCHAR(20) NULL,
  deleted_at      DATETIME NULL,
  CONSTRAINT uq_tourist_user UNIQUE (user_id),
  CONSTRAINT fk_tourist_user FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='Профиль туриста (1:1 с app_user)';

-- ---------------------------------------------------------------- Маршруты, реки, снаряжение
CREATE TABLE route (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  name         VARCHAR(255) NOT NULL,
  type         ENUM('Линейный','Радиальный','Кольцевой') NOT NULL,
  difficulty   ENUM('Низкая','Средняя','Высокая','Очень высокая') NOT NULL,
  length_km    DECIMAL(6,2) NOT NULL,
  is_published TINYINT(1) NOT NULL DEFAULT 1,
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  deleted_at   DATETIME NULL,
  CONSTRAINT ck_route_length CHECK (length_km > 0),
  INDEX ix_route_name (name),
  INDEX ix_route_difficulty (difficulty),
  INDEX ix_route_pub (is_published, deleted_at)
) ENGINE=InnoDB COMMENT='Маршруты';

CREATE TABLE route_river (
  route_id INT NOT NULL,
  river_id INT NOT NULL,
  PRIMARY KEY (route_id, river_id),
  CONSTRAINT fk_rr_route FOREIGN KEY (route_id) REFERENCES route(id) ON DELETE CASCADE,
  CONSTRAINT fk_rr_river FOREIGN KEY (river_id) REFERENCES river(id) ON DELETE RESTRICT,
  INDEX ix_rr_river (river_id)
) ENGINE=InnoDB COMMENT='M:N маршрут — река';

CREATE TABLE equipment (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  name        VARCHAR(100) NOT NULL,
  category_id INT NOT NULL,
  deleted_at  DATETIME NULL,
  CONSTRAINT fk_equipment_cat FOREIGN KEY (category_id) REFERENCES equipment_category(id) ON DELETE RESTRICT,
  INDEX ix_equipment_cat (category_id),
  INDEX ix_equipment_name (name)
) ENGINE=InnoDB COMMENT='Снаряжение';

-- ---------------------------------------------------------------- Туры и бронирования
CREATE TABLE tour (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  name         VARCHAR(100) NOT NULL,
  status       ENUM('Новый','В работе','Завершён','Отменён') NOT NULL DEFAULT 'Новый',
  is_published TINYINT(1) NOT NULL DEFAULT 0,
  total_seats  INT NOT NULL,
  start_date   DATE NOT NULL,
  end_date     DATE NOT NULL,
  route_id     INT NOT NULL,
  guide_id     INT NOT NULL,
  created_by   INT NULL,
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  deleted_at   DATETIME NULL,
  CONSTRAINT fk_tour_route FOREIGN KEY (route_id) REFERENCES route(id) ON DELETE RESTRICT,
  CONSTRAINT fk_tour_guide FOREIGN KEY (guide_id) REFERENCES guide(id) ON DELETE RESTRICT,
  CONSTRAINT fk_tour_creator FOREIGN KEY (created_by) REFERENCES app_user(id) ON DELETE SET NULL,
  CONSTRAINT ck_tour_seats CHECK (total_seats > 0),
  CONSTRAINT ck_tour_dates CHECK (end_date >= start_date),
  CONSTRAINT ck_tour_publish CHECK (NOT (is_published = 1 AND status = 'Отменён')),
  INDEX ix_tour_name (name),
  INDEX ix_tour_status (status),
  INDEX ix_tour_start (start_date),
  INDEX ix_tour_route (route_id),
  INDEX ix_tour_guide (guide_id),
  INDEX ix_tour_list (deleted_at, is_published, status, start_date)
) ENGINE=InnoDB COMMENT='Туры';

CREATE TABLE tour_equipment (
  tour_id      INT NOT NULL,
  equipment_id INT NOT NULL,
  quantity     SMALLINT NOT NULL DEFAULT 1,
  PRIMARY KEY (tour_id, equipment_id),
  CONSTRAINT fk_te_tour FOREIGN KEY (tour_id) REFERENCES tour(id) ON DELETE CASCADE,
  CONSTRAINT fk_te_equipment FOREIGN KEY (equipment_id) REFERENCES equipment(id) ON DELETE RESTRICT,
  CONSTRAINT ck_te_qty CHECK (quantity > 0),
  INDEX ix_te_equipment (equipment_id)
) ENGINE=InnoDB COMMENT='M:N тур — снаряжение';

CREATE TABLE booking (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  booking_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  status       ENUM('Новый','В работе','Завершён','Отменён') NOT NULL DEFAULT 'Новый',
  people_count INT NOT NULL,
  tour_id      INT NOT NULL,
  tourist_id   INT NOT NULL,
  created_by   INT NULL,
  updated_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  deleted_at   DATETIME NULL,
  CONSTRAINT fk_booking_tour FOREIGN KEY (tour_id) REFERENCES tour(id) ON DELETE RESTRICT,
  CONSTRAINT fk_booking_tourist FOREIGN KEY (tourist_id) REFERENCES tourist(id) ON DELETE RESTRICT,
  CONSTRAINT fk_booking_creator FOREIGN KEY (created_by) REFERENCES app_user(id) ON DELETE SET NULL,
  CONSTRAINT ck_booking_people CHECK (people_count > 0),
  INDEX ix_booking_tour (tour_id, status),
  INDEX ix_booking_tourist (tourist_id, booking_date),
  INDEX ix_booking_date (booking_date),
  INDEX ix_booking_status (status)
) ENGINE=InnoDB COMMENT='Бронирования';

CREATE TABLE review (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  booking_id    INT NOT NULL,
  rating        TINYINT NOT NULL,
  comment       TEXT NOT NULL,
  review_date   DATE NOT NULL,
  status        ENUM('Новый','В работе','Завершён') NOT NULL DEFAULT 'Новый' COMMENT 'модерация',
  is_published  TINYINT(1) NOT NULL DEFAULT 0,
  reject_reason VARCHAR(255) NULL,
  moderated_by  INT NULL,
  created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  deleted_at    DATETIME NULL,
  CONSTRAINT uq_review_booking UNIQUE (booking_id),
  CONSTRAINT fk_review_booking FOREIGN KEY (booking_id) REFERENCES booking(id) ON DELETE CASCADE,
  CONSTRAINT fk_review_moderator FOREIGN KEY (moderated_by) REFERENCES app_user(id) ON DELETE SET NULL,
  CONSTRAINT ck_review_rating CHECK (rating BETWEEN 1 AND 5),
  CONSTRAINT ck_review_publish CHECK (is_published = 0 OR status = 'Завершён'),
  INDEX ix_review_status (status, is_published),
  INDEX ix_review_date (review_date)
) ENGINE=InnoDB COMMENT='Отзывы (тур и гид определяются через booking)';

-- ---------------------------------------------------------------- Фото и точки маршрутов
CREATE TABLE guide_photo (
  guide_id   INT PRIMARY KEY,
  mime       VARCHAR(30)  NOT NULL DEFAULT 'image/jpeg',
  data       MEDIUMBLOB   NOT NULL,
  size_bytes INT          NOT NULL,
  updated_by INT          NULL,
  updated_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_gphoto_guide FOREIGN KEY (guide_id) REFERENCES guide(id) ON DELETE CASCADE,
  CONSTRAINT fk_gphoto_user FOREIGN KEY (updated_by) REFERENCES app_user(id) ON DELETE SET NULL,
  CONSTRAINT ck_gphoto_size CHECK (size_bytes > 0)
) ENGINE=InnoDB COMMENT='Фото гида (1:0..1)';
CREATE TABLE tour_photo (
  tour_id    INT PRIMARY KEY,
  mime       VARCHAR(30)  NOT NULL DEFAULT 'image/jpeg',
  data       MEDIUMBLOB   NOT NULL,
  size_bytes INT          NOT NULL,
  updated_by INT          NULL,
  updated_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_tphoto_tour FOREIGN KEY (tour_id) REFERENCES tour(id) ON DELETE CASCADE,
  CONSTRAINT fk_tphoto_user FOREIGN KEY (updated_by) REFERENCES app_user(id) ON DELETE SET NULL,
  CONSTRAINT ck_tphoto_size CHECK (size_bytes > 0)
) ENGINE=InnoDB COMMENT='Фото тура / экскурсии (1:0..1)';
CREATE TABLE route_point (
  id       INT AUTO_INCREMENT PRIMARY KEY,
  route_id INT NOT NULL,
  seq      SMALLINT NOT NULL COMMENT 'порядок точки на маршруте (1, 2, 3 …)',
  title    VARCHAR(100) NOT NULL DEFAULT '',
  lat      DECIMAL(9,6) NOT NULL,
  lon      DECIMAL(9,6) NOT NULL,
  CONSTRAINT uq_route_point_seq UNIQUE (route_id, seq),
  CONSTRAINT fk_rp_route FOREIGN KEY (route_id) REFERENCES route(id) ON DELETE CASCADE,
  CONSTRAINT ck_rp_lat CHECK (lat BETWEEN -90 AND 90),
  CONSTRAINT ck_rp_lon CHECK (lon BETWEEN -180 AND 180)
) ENGINE=InnoDB COMMENT='Точки маршрута: по ним строится карта и берётся погода';

-- ---------------------------------------------------------------- Гости
CREATE TABLE guest (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  visit_date DATETIME NOT NULL,
  INDEX ix_guest_visit (visit_date)
) ENGINE=InnoDB COMMENT='Визиты гостей';

CREATE TABLE guest_tour_view (
  guest_id INT NOT NULL,
  tour_id  INT NOT NULL,
  PRIMARY KEY (guest_id, tour_id),
  CONSTRAINT fk_gtv_guest FOREIGN KEY (guest_id) REFERENCES guest(id) ON DELETE CASCADE,
  CONSTRAINT fk_gtv_tour FOREIGN KEY (tour_id) REFERENCES tour(id) ON DELETE CASCADE,
  INDEX ix_gtv_tour (tour_id)
) ENGINE=InnoDB COMMENT='M:N гость — тур';

CREATE TABLE guest_guide_view (
  guest_id INT NOT NULL,
  guide_id INT NOT NULL,
  PRIMARY KEY (guest_id, guide_id),
  CONSTRAINT fk_ggv_guest FOREIGN KEY (guest_id) REFERENCES guest(id) ON DELETE CASCADE,
  CONSTRAINT fk_ggv_guide FOREIGN KEY (guide_id) REFERENCES guide(id) ON DELETE CASCADE,
  INDEX ix_ggv_guide (guide_id)
) ENGINE=InnoDB COMMENT='M:N гость — гид';

-- ---------------------------------------------------------------- Импорт, уведомления, аудит, фильтры, настройки
CREATE TABLE import_job (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  user_id     INT NULL,
  entity      VARCHAR(30) NOT NULL,
  file_format ENUM('csv','xlsx','json') NOT NULL,
  filename    VARCHAR(255) NOT NULL,
  status      ENUM('Новый','В работе','Завершён','Отменён') NOT NULL DEFAULT 'Новый',
  total_rows  INT NOT NULL DEFAULT 0,
  ok_rows     INT NOT NULL DEFAULT 0,
  error_rows  INT NOT NULL DEFAULT 0,
  error_text  TEXT NULL,
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  finished_at DATETIME NULL,
  CONSTRAINT fk_import_user FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE SET NULL,
  CONSTRAINT ck_import_rows CHECK (ok_rows + error_rows <= total_rows),
  INDEX ix_import_status (status),
  INDEX ix_import_created (created_at)
) ENGINE=InnoDB COMMENT='Задания импорта';

CREATE TABLE notification (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id    INT NOT NULL,
  type       ENUM('booking','tour','review','system','import','api') NOT NULL,
  title      VARCHAR(150) NOT NULL,
  body       VARCHAR(500) NOT NULL DEFAULT '',
  is_read    TINYINT(1) NOT NULL DEFAULT 0,
  shown      TINYINT(1) NOT NULL DEFAULT 0 COMMENT 'уже показано всплывающим окном',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_notif_user FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE,
  INDEX ix_notif_user (user_id, is_read, shown),
  INDEX ix_notif_created (created_at)
) ENGINE=InnoDB COMMENT='Журнал уведомлений';

CREATE TABLE notification_setting (
  user_id INT NOT NULL,
  type    ENUM('booking','tour','review','system','import','api') NOT NULL,
  popup   TINYINT(1) NOT NULL DEFAULT 1 COMMENT 'всплывающее (toast)',
  os_notify TINYINT(1) NOT NULL DEFAULT 0 COMMENT 'системное (трей ОС)',
  PRIMARY KEY (user_id, type),
  CONSTRAINT fk_ns_user FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='Настройки типов уведомлений';

CREATE TABLE audit_log (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id    INT NULL,
  user_login VARCHAR(50) NOT NULL COMMENT 'снимок логина (на случай удаления пользователя)',
  action     ENUM('create','update','delete','restore','purge','login','logout','login_failed','export','import','state','admin','publish') NOT NULL,
  entity     VARCHAR(30) NOT NULL,
  entity_id  INT NULL,
  old_data   JSON NULL,
  new_data   JSON NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_audit_user FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE SET NULL,
  INDEX ix_audit_created (created_at),
  INDEX ix_audit_user (user_id, created_at),
  INDEX ix_audit_entity (entity, entity_id),
  INDEX ix_audit_action (action)
) ENGINE=InnoDB COMMENT='Журнал аудита: кто, что и когда изменил';

CREATE TABLE saved_filter (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  user_id     INT NOT NULL,
  entity      VARCHAR(30) NOT NULL,
  name        VARCHAR(80) NOT NULL,
  filter_json JSON NOT NULL,
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uq_saved_filter UNIQUE (user_id, entity, name),
  CONSTRAINT fk_sf_user FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='Сохранённые фильтры пользователя';

CREATE TABLE app_setting (
  `key`      VARCHAR(60) PRIMARY KEY,
  value      TEXT NOT NULL,
  is_secret  TINYINT(1) NOT NULL DEFAULT 0,
  updated_by INT NULL,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_setting_user FOREIGN KEY (updated_by) REFERENCES app_user(id) ON DELETE SET NULL
) ENGINE=InnoDB COMMENT='Настройки приложения';

-- ---------------------------------------------------------------- Внешние API и кеш
CREATE TABLE api_source (
  id               INT AUTO_INCREMENT PRIMARY KEY,
  code             VARCHAR(30) NOT NULL,
  title            VARCHAR(100) NOT NULL,
  base_url         VARCHAR(255) NOT NULL,
  auth_type        ENUM('none','api_key','oauth2') NOT NULL DEFAULT 'api_key',
  api_key_param    VARCHAR(40) NOT NULL DEFAULT 'appid' COMMENT 'имя параметра/заголовка с ключом',
  oauth_token_url  VARCHAR(255) NULL,
  client_id        VARCHAR(100) NULL,
  secret_enc       TEXT NULL COMMENT 'ключ / client_secret, зашифрован Fernet',
  timeout_s        SMALLINT NOT NULL DEFAULT 10,
  max_retries      TINYINT NOT NULL DEFAULT 2,
  rate_limit_per_min SMALLINT NOT NULL DEFAULT 60,
  cache_ttl_s      INT NOT NULL DEFAULT 3600,
  sync_every_min   INT NOT NULL DEFAULT 0 COMMENT '0 — только вручную',
  enabled          TINYINT(1) NOT NULL DEFAULT 1,
  last_sync_at     DATETIME NULL,
  last_status      VARCHAR(100) NULL,
  CONSTRAINT uq_api_code UNIQUE (code),
  CONSTRAINT ck_api_timeout CHECK (timeout_s BETWEEN 1 AND 120),
  CONSTRAINT ck_api_retries CHECK (max_retries BETWEEN 0 AND 10),
  CONSTRAINT ck_api_ttl CHECK (cache_ttl_s > 0)
) ENGINE=InnoDB COMMENT='Внешние API (OpenWeather, гидропосты, 2GIS)';

CREATE TABLE api_cache (
  id           BIGINT AUTO_INCREMENT PRIMARY KEY,
  source_id    INT NOT NULL,
  cache_key    VARCHAR(200) NOT NULL,
  payload      MEDIUMTEXT NOT NULL,
  status       ENUM('ok','stale','error') NOT NULL DEFAULT 'ok',
  http_status  SMALLINT NULL,
  size_bytes   INT NOT NULL DEFAULT 0,
  ttl_seconds  INT NOT NULL,
  fetched_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  expires_at   DATETIME NOT NULL,
  CONSTRAINT uq_cache_key UNIQUE (source_id, cache_key),
  CONSTRAINT fk_cache_source FOREIGN KEY (source_id) REFERENCES api_source(id) ON DELETE CASCADE,
  CONSTRAINT ck_cache_ttl CHECK (ttl_seconds > 0),
  INDEX ix_cache_expires (expires_at),
  INDEX ix_cache_status (status)
) ENGINE=InnoDB COMMENT='Кеш ответов API с TTL';

CREATE TABLE api_request_log (
  id          BIGINT AUTO_INCREMENT PRIMARY KEY,
  source_id   INT NULL,
  url         VARCHAR(500) NOT NULL,
  status_code SMALLINT NULL,
  duration_ms INT NULL,
  attempt     TINYINT NOT NULL DEFAULT 1,
  error       VARCHAR(300) NULL,
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_arl_source FOREIGN KEY (source_id) REFERENCES api_source(id) ON DELETE SET NULL,
  INDEX ix_arl_created (created_at),
  INDEX ix_arl_source (source_id, created_at)
) ENGINE=InnoDB COMMENT='Журнал запросов к API';

CREATE TABLE import_mapping (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  user_id      INT NOT NULL,
  entity       VARCHAR(30) NOT NULL,
  name         VARCHAR(80) NOT NULL,
  mapping_json JSON NOT NULL,
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uq_import_mapping UNIQUE (user_id, entity, name),
  CONSTRAINT fk_im_user FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='Сохранённые сопоставления колонок импорта';

CREATE TABLE schema_migration (
  version    INT PRIMARY KEY,
  name       VARCHAR(100) NOT NULL,
  applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB COMMENT='Применённые миграции (см. db/migrations)';

-- ---------------------------------------------------------------- Триггеры допустимых переходов состояний
DELIMITER $$

CREATE TRIGGER trg_tour_state BEFORE UPDATE ON tour FOR EACH ROW
BEGIN
  IF NEW.status <> OLD.status AND NOT (
       (OLD.status = 'Новый'    AND NEW.status IN ('В работе','Отменён')) OR
       (OLD.status = 'В работе' AND NEW.status IN ('Завершён','Отменён'))) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Недопустимый переход состояния тура';
  END IF;
END$$

CREATE TRIGGER trg_booking_state BEFORE UPDATE ON booking FOR EACH ROW
BEGIN
  IF NEW.status <> OLD.status AND NOT (
       (OLD.status = 'Новый'    AND NEW.status IN ('В работе','Отменён')) OR
       (OLD.status = 'В работе' AND NEW.status IN ('Завершён','Отменён'))) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Недопустимый переход состояния бронирования';
  END IF;
END$$

CREATE TRIGGER trg_review_state BEFORE UPDATE ON review FOR EACH ROW
BEGIN
  IF NEW.status <> OLD.status AND NOT (
       (OLD.status = 'Новый'    AND NEW.status = 'В работе') OR
       (OLD.status = 'В работе' AND NEW.status = 'Завершён')) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Недопустимый переход состояния отзыва';
  END IF;
END$$

CREATE TRIGGER trg_import_state BEFORE UPDATE ON import_job FOR EACH ROW
BEGIN
  IF NEW.status <> OLD.status AND NOT (
       (OLD.status = 'Новый'    AND NEW.status IN ('В работе','Отменён')) OR
       (OLD.status = 'В работе' AND NEW.status IN ('Завершён','Отменён'))) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Недопустимый переход состояния импорта';
  END IF;
END$$

-- (миграция 002) журнал аудита нельзя менять и удалять
CREATE TRIGGER trg_audit_no_update BEFORE UPDATE ON audit_log FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Журнал аудита нельзя изменять';
END$$

CREATE TRIGGER trg_audit_no_delete BEFORE DELETE ON audit_log FOR EACH ROW
BEGIN
  IF @nu_audit_purge IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Журнал аудита нельзя удалять';
  END IF;
END$$

DELIMITER ;

-- ---------------------------------------------------------------- Тест-данные
USE sever_ural;
SET NAMES utf8mb4;

INSERT INTO app_user (id, login, password_hash, role, first_name, last_name, email, phone, language) VALUES
(1, 'admin', '$2b$10$zUNE.vmm5NtKU02FdjrxYeXwflL/fbFviSFniZbhuf5XIKYE8NxkC', 'admin', 'Иван', 'Иванов', 'ivanov@sever-tour.ru', '+79210000001', 'ru'),
(3, 'guide', '$2b$10$6JnRsH2mzcbMEtE.OUzBLOdDjhLbkH3SG3x4syl7K/QkWRsqHSddS', 'guide', 'Виктор', 'Мельник', 'melnik@sever-tour.ru', '+79211111101', 'ru'),
(4, 'krylova_o', '$2b$10$6JnRsH2mzcbMEtE.OUzBLOdDjhLbkH3SG3x4syl7K/QkWRsqHSddS', 'guide', 'Ольга', 'Крылова', 'krylova@sever-tour.ru', '+79211111102', 'ru'),
(5, 'gorny_s', '$2b$10$6JnRsH2mzcbMEtE.OUzBLOdDjhLbkH3SG3x4syl7K/QkWRsqHSddS', 'guide', 'Сергей', 'Горный', 'gorny@sever-tour.ru', '+79211111103', 'ru'),
(6, 'severova_a', '$2b$10$6JnRsH2mzcbMEtE.OUzBLOdDjhLbkH3SG3x4syl7K/QkWRsqHSddS', 'guide', 'Анна', 'Северова', 'severova@sever-tour.ru', '+79211111104', 'ru'),
(7, 'taigin_i', '$2b$10$6JnRsH2mzcbMEtE.OUzBLOdDjhLbkH3SG3x4syl7K/QkWRsqHSddS', 'guide', 'Игорь', 'Тайгин', 'taigin@sever-tour.ru', '+79211111105', 'ru'),
(8, 'tourist', '$2b$10$E1ViOvepV21lUKwG8j4.WOcxlCHn9Eb.HpI1fPFqOfosxi5pT7c82', 'tourist', 'Алексей', 'Сидоров', 'sidorov@mail.ru', '+79123456701', 'ru'),
(9, 'ivanova_m', '$2b$10$E1ViOvepV21lUKwG8j4.WOcxlCHn9Eb.HpI1fPFqOfosxi5pT7c82', 'tourist', 'Мария', 'Иванова', 'ivanova@mail.ru', '+79123456702', 'ru'),
(10, 'petrov_d', '$2b$10$E1ViOvepV21lUKwG8j4.WOcxlCHn9Eb.HpI1fPFqOfosxi5pT7c82', 'tourist', 'Дмитрий', 'Петров', 'petrov@mail.ru', '+79123456703', 'ru'),
(11, 'smirnova_e', '$2b$10$E1ViOvepV21lUKwG8j4.WOcxlCHn9Eb.HpI1fPFqOfosxi5pT7c82', 'tourist', 'Екатерина', 'Смирнова', 'smirnova@mail.ru', '+79123456704', 'ru'),
(12, 'orlov_n', '$2b$10$E1ViOvepV21lUKwG8j4.WOcxlCHn9Eb.HpI1fPFqOfosxi5pT7c82', 'tourist', 'Николай', 'Орлов', 'orlov@mail.ru', '+79123456705', 'ru');

INSERT INTO qualification (id, name) VALUES
(1, 'Экскурсовод'),
(2, 'Гид-переводчик'),
(3, 'Инструктор-проводник');

INSERT INTO equipment_category (id, name) VALUES
(1, 'Личное'),
(2, 'Бивачное'),
(3, 'Общегрупповое'),
(4, 'Специальное');

INSERT INTO river (id, name, length_km, hydropost_code) VALUES
(1, 'Вишера', 415, 'VISH01'),
(2, 'Печора', 1809, 'PECH01'),
(3, 'Лозьва', 637, 'LOZV01'),
(4, 'Щугор', 345, NULL);

INSERT INTO guide (id, user_id, qualification_id, rating, status) VALUES
(1, 3, 3, 5.0, 'Активен'),
(2, 4, 2, 4.0, 'Активен'),
(3, 5, 3, 5.0, 'Активен'),
(4, 6, 1, 0.0, 'Неактивен'),
(5, 7, 3, 3.0, 'Активен');

INSERT INTO tourist (id, user_id, emergency_phone) VALUES
(1, 8, '+79000000001'),
(2, 9, NULL),
(3, 10, NULL),
(4, 11, '+79000000004'),
(5, 12, NULL);

INSERT INTO route (id, name, type, difficulty, length_km, is_published) VALUES
(1, 'Восхождение на Конжаковский Камень', 'Радиальный', 'Высокая', 42.5, 1),
(2, 'Денежкин Камень: тропа заповедника', 'Кольцевой', 'Средняя', 38.0, 1),
(3, 'Сплав по реке Вишера', 'Линейный', 'Низкая', 95.0, 1),
(4, 'Хребет Кваркуш: Карстовые озера', 'Кольцевой', 'Средняя', 60.0, 1),
(5, 'Тропа Северного Урала: Ивдель–Оус', 'Линейный', 'Очень высокая', 120.0, 1);

INSERT INTO route_river (route_id, river_id) VALUES
(3, 1),
(4, 1),
(5, 3),
(2, 3),
(5, 2);

INSERT INTO route_point (route_id, seq, title, lat, lon) VALUES
(1, 1, 'Старт: Североуральск', 60.1536, 59.9573),
(1, 2, 'Конжаковский Камень', 59.5833, 59.1333),
(2, 1, 'Старт маршрута', 60.25, 59.8),
(2, 2, 'Денежкин Камень', 60.4333, 59.5833),
(2, 3, 'Финиш', 60.25, 59.8),
(3, 1, 'Старт сплава', 61.05, 58.95),
(3, 2, 'Финиш сплава', 60.7, 58.45),
(4, 1, 'Старт маршрута', 61.2, 59.15),
(4, 2, 'Карстовые озёра', 61.0, 59.0),
(5, 1, 'Старт: Ивдель', 60.69, 60.43),
(5, 2, 'Финиш экспедиции', 61.25, 59.55);

INSERT INTO equipment (id, name, category_id) VALUES
(1, 'Палатка 3-местная', 2),
(2, 'Спальник зимний -25°C', 1),
(3, 'Котелок 5л', 3),
(4, 'Ледоруб', 4),
(5, 'Аптечка групповая', 3),
(6, 'Спасательный жилет', 1);

INSERT INTO tour (id, name, status, is_published, total_seats, start_date, end_date, route_id, guide_id, created_by) VALUES
(1, 'Восхождение на Конжак', 'Завершён', 1, 12, '2026-06-15', '2026-06-21', 1, 1, 1),
(2, 'Заповедник Денежкин Камень', 'Завершён', 1, 10, '2026-07-01', '2026-07-05', 2, 2, 1),
(3, 'Сплав по Вишере', 'Завершён', 1, 15, '2026-07-20', '2026-07-23', 3, 3, 1),
(4, 'Кваркуш: озёра и карсты', 'Завершён', 1, 8, '2026-08-05', '2026-08-10', 4, 5, 1),
(5, 'Тропа Ивдель–Оус: экспедиция', 'Новый', 0, 6, '2027-09-01', '2027-09-10', 5, 1, 1),
(6, 'Сплав по Лозьве', 'В работе', 1, 10, '2027-07-10', '2027-07-20', 3, 3, 1),
(7, 'Зимний тур к Денежкину Камню', 'Новый', 1, 6, '2027-03-03', '2027-03-06', 2, 2, 1);

INSERT INTO tour_equipment (tour_id, equipment_id, quantity) VALUES
(1, 1, 4),
(1, 2, 12),
(1, 4, 2),
(1, 5, 1),
(2, 1, 3),
(2, 2, 10),
(2, 5, 1),
(3, 1, 5),
(3, 3, 2),
(3, 6, 15),
(4, 1, 3),
(4, 5, 1),
(5, 1, 2),
(5, 2, 6),
(5, 4, 2),
(6, 3, 2),
(6, 6, 10),
(7, 2, 6),
(7, 5, 1);

INSERT INTO booking (id, booking_date, status, people_count, tour_id, tourist_id, created_by) VALUES
(1, '2026-05-01 10:15:00', 'Завершён', 2, 1, 1, 1),
(2, '2026-05-10 14:30:00', 'Завершён', 3, 2, 2, 1),
(3, '2026-06-01 09:00:00', 'Завершён', 1, 3, 3, 1),
(4, '2026-07-05 16:45:00', 'Завершён', 4, 4, 4, 1),
(5, '2026-07-09 11:20:00', 'Завершён', 1, 4, 5, 1),
(6, '2026-11-01 12:00:00', 'В работе', 2, 6, 5, 1),
(7, '2026-11-05 13:00:00', 'Новый', 3, 6, 2, 1),
(8, '2026-11-10 09:30:00', 'Новый', 2, 7, 1, 1);

INSERT INTO review (id, booking_id, rating, comment, review_date, status, is_published, moderated_by) VALUES
(1, 1, 5, 'Незабываемое восхождение! Гид Виктор — профессионал.', '2026-06-25', 'Завершён', 1, 1),
(2, 2, 4, 'Красивая природа, но погода подвела. Всё понравилось.', '2026-07-10', 'Завершён', 1, 1),
(3, 3, 5, 'Сплав по Вишере — лучший отдых в жизни!', '2026-07-25', 'Завершён', 1, 1),
(4, 4, 3, 'Маршрут сложный, но интересный. Снаряжение частично старое.', '2026-08-15', 'Завершён', 1, 1),
(5, 5, 5, 'Отличная организация, спасибо команде!', '2026-08-20', 'Новый', 0, NULL);

INSERT INTO guest (id, visit_date) VALUES
(1, '2026-09-01 12:00:00'),
(2, '2026-09-05 15:30:00'),
(3, '2026-09-10 09:45:00'),
(4, '2026-09-14 18:20:00'),
(5, '2026-09-17 20:10:00');

INSERT INTO guest_tour_view (guest_id, tour_id) VALUES
(1, 1),
(1, 2),
(1, 3),
(2, 1),
(2, 4),
(3, 5),
(4, 2),
(4, 3),
(4, 4),
(5, 1);

INSERT INTO guest_guide_view (guest_id, guide_id) VALUES
(1, 1),
(1, 2),
(2, 1),
(3, 5),
(4, 3),
(4, 5),
(5, 1);

INSERT INTO api_source (id, code, title, base_url, auth_type, api_key_param, timeout_s, max_retries, rate_limit_per_min, cache_ttl_s, sync_every_min, enabled) VALUES
(1, 'openweather', 'OpenWeather (погода)', 'https://api.openweathermap.org/data/2.5', 'api_key', 'appid', 10, 2, 60, 1800, 0, 1),
(4, 'osm', 'Плитки карты (OpenStreetMap)', 'https://tile.openstreetmap.org', 'none', 'key', 10, 2, 300, 604800, 0, 1);

INSERT INTO app_setting (`key`, value, is_secret) VALUES
('log_level', 'INFO', 0),
('cache_cleanup_min', '30', 0),
('log_retention_days', '30', 0),
('weather_points', 'Ивдель:60.69,60.43;Североуральск:60.15,59.96', 0);

INSERT INTO schema_migration (version, name) VALUES
(1, 'baseline'),
(2, 'audit_immutable'),
(3, 'rename_roles'),
(4, 'import_mapping'),
(5, 'photos_route_geo'),
(6, 'remove_moderator'),
(7, 'remove_unused_apis');
