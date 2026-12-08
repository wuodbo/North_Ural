-- Роль «Модератор» упразднена: модерацию отзывов и контроль туров выполняет администратор.
-- Старые учётные записи модераторов НЕ удаляются (на них ссылаются tour.created_by и review.moderated_by):
-- они блокируются, помечаются удалёнными, их сессии закрываются. Роль у таких строк — «tourist» (как нейтральная).
-- migrate:up
UPDATE user_session SET revoked_at = NOW() WHERE revoked_at IS NULL AND user_id IN (SELECT id FROM (SELECT id FROM app_user WHERE role='moderator') m);
UPDATE app_user SET role='tourist', is_blocked=1, deleted_at=COALESCE(deleted_at, NOW()) WHERE role='moderator';
ALTER TABLE app_user MODIFY role ENUM('tourist','guide','admin') NOT NULL COMMENT 'tourist=турист, guide=гид, admin=администратор';
-- migrate:down
ALTER TABLE app_user MODIFY role ENUM('tourist','guide','moderator','admin') NOT NULL COMMENT 'tourist=турист, guide=гид, moderator=модератор, admin=администратор';
-- Восстановление приблизительное: модераторами снова становятся заблокированные удалённые «туристы» без профиля туриста.
UPDATE app_user SET role='moderator' WHERE role='tourist' AND is_blocked=1 AND deleted_at IS NOT NULL AND id NOT IN (SELECT user_id FROM tourist);
