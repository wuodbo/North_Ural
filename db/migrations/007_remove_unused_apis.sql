-- Внешние API «2GIS» и «Гидропосты» не используются: удаляются из настроек (кеш — каскадно, журнал запросов остаётся без источника).
-- Остаются OpenWeather (погода) и плитки карты OpenStreetMap.
-- migrate:up
DELETE FROM api_source WHERE code IN ('hydro', '2gis');
DELETE FROM app_setting WHERE `key` = 'places_queries';
-- migrate:down
INSERT IGNORE INTO api_source (code, title, base_url, auth_type, api_key_param, timeout_s, max_retries, rate_limit_per_min, cache_ttl_s, sync_every_min, enabled)
VALUES ('hydro', 'Гидропосты (уровни воды)', 'https://hydro.example.org/api', 'oauth2', 'access_token', 15, 2, 30, 3600, 0, 0),
       ('2gis', '2GIS (инфраструктура)', 'https://catalog.api.2gis.com/3.0', 'api_key', 'key', 10, 2, 60, 86400, 0, 1);
INSERT IGNORE INTO app_setting (`key`, value, is_secret) VALUES ('places_queries', 'туристическая база Североуральск;гостиница Ивдель', 0);
