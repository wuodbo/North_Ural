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
