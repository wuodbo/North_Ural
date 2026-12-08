-- Защита журнала аудита от изменения и удаления (удалять можно только через audit.purge_older_than).
-- migrate:up
DELIMITER $$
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
-- migrate:down
DROP TRIGGER IF EXISTS trg_audit_no_update;
DROP TRIGGER IF EXISTS trg_audit_no_delete;
