-- Роли: operator → guide (Гид), manager → moderator (Модератор). Данные пользователей сохраняются.
-- migrate:up
ALTER TABLE app_user MODIFY role ENUM('tourist','operator','manager','admin','guide','moderator') NOT NULL;
UPDATE app_user SET role='guide' WHERE role='operator';
UPDATE app_user SET role='moderator' WHERE role='manager';
UPDATE app_user SET login='moderator' WHERE login='manager' AND NOT EXISTS (SELECT 1 FROM (SELECT 1 FROM app_user WHERE login='moderator') x);
ALTER TABLE app_user MODIFY role ENUM('tourist','guide','moderator','admin') NOT NULL
  COMMENT 'tourist=турист, guide=гид, moderator=модератор, admin=администратор';
-- migrate:down
ALTER TABLE app_user MODIFY role ENUM('tourist','operator','manager','admin','guide','moderator') NOT NULL;
UPDATE app_user SET role='operator' WHERE role='guide';
UPDATE app_user SET role='manager' WHERE role='moderator';
UPDATE app_user SET login='manager' WHERE login='moderator' AND NOT EXISTS (SELECT 1 FROM (SELECT 1 FROM app_user WHERE login='manager') x);
ALTER TABLE app_user MODIFY role ENUM('tourist','operator','manager','admin') NOT NULL;
