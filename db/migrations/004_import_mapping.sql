-- Сохранённые сопоставления колонок для мастера импорта.
-- migrate:up
CREATE TABLE IF NOT EXISTS import_mapping (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  user_id      INT NOT NULL,
  entity       VARCHAR(30) NOT NULL,
  name         VARCHAR(80) NOT NULL,
  mapping_json JSON NOT NULL,
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uq_import_mapping UNIQUE (user_id, entity, name),
  CONSTRAINT fk_im_user FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='Сохранённые сопоставления колонок импорта';
-- migrate:down
DROP TABLE IF EXISTS import_mapping;
