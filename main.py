import sys

from PySide6.QtWidgets import QApplication, QMessageBox

import config
import dbconnect
from core import i18n, logs
from gui import theme

def main():
    logs.setup()
    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    i18n.set_language(config.DEFAULT_LANGUAGE)
    theme.apply(app)
    try:
        dbconnect.one("SELECT 1 AS ok")
    except Exception as e:                              
        logs.get("start").error("Нет подключения к БД: %s", e)
        QMessageBox.critical(None, config.APP_NAME,
                             f"Не удалось подключиться к MySQL ({config.DB['host']}:{config.DB['port']}, БД {config.DB['database']}).\n\n{e}\n\n"
                             "Проверьте, что MySQL запущен, база создана из sever_ural.sql и параметры указаны в config.ini.")
        return 1
    try:                                                
        from core import migrations
        applied = migrations.apply_pending()
        if applied:
            logs.get("start").info("Применены миграции: %s", applied)
    except Exception as e:                               
        logs.get("start").error("Миграции: %s", e)
        QMessageBox.critical(None, config.APP_NAME, f"Не удалось обновить структуру базы данных:\n\n{e}\n\nСделайте резервную копию и обратитесь к администратору.")
        return 1
    from gui.main_window import Window
    w = Window()
    w.show()
    code = app.exec()
    from PySide6.QtCore import QThreadPool
    QThreadPool.globalInstance().waitForDone(3000)       
    dbconnect.close()
    return code

if __name__ == "__main__":
    sys.exit(main())
