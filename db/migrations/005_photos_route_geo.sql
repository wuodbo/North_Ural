-- Фото гидов и туров (хранятся в БД, переносятся вместе с ней и резервными копиями), точки маршрутов для карты,
-- источник внешнего API «плитки карты» (OpenStreetMap). Миграция идемпотентна (IF NOT EXISTS / INSERT IGNORE).
-- migrate:up
CREATE TABLE IF NOT EXISTS guide_photo (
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
CREATE TABLE IF NOT EXISTS tour_photo (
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
CREATE TABLE IF NOT EXISTS route_point (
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
INSERT IGNORE INTO api_source (code, title, base_url, auth_type, api_key_param, timeout_s, max_retries, rate_limit_per_min, cache_ttl_s, sync_every_min, enabled)
VALUES ('osm', 'Плитки карты (OpenStreetMap)', 'https://tile.openstreetmap.org', 'none', 'key', 10, 2, 300, 604800, 0, 1);
-- migrate:down
DELETE FROM api_source WHERE code='osm';
DROP TABLE IF EXISTS route_point;
DROP TABLE IF EXISTS tour_photo;
DROP TABLE IF EXISTS guide_photo;
