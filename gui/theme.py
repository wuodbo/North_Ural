GRADIENT = ("qlineargradient(spread:pad, x1:1, y1:1, x2:0, y2:0, stop:0 rgba(20, 65, 30, 255), "
            "stop:0.427447 rgba(35, 95, 55, 235), stop:1 rgba(110, 160, 90, 255))")
TEXT = "rgb(235, 245, 235)"
GLASS = "rgba(255, 255, 255, 0.15)"
BORDER = "1px solid rgba(255, 255, 255, 0.35)"

QSS = f"""
QMainWindow, QDialog {{ background: {GRADIENT}; }}
QWidget {{ color: {TEXT}; font-size: 14px; }}
QWidget#Transparent, QLabel, QCheckBox, QRadioButton, QStackedWidget, QTabWidget::pane, QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QLabel {{ border: none; }}
QLabel#title {{ font-size: 20px; }}
QLabel#hint {{ color: rgba(235,245,235,0.7); font-size: 12px; }}
QLabel#error {{ color: #ffb4a8; font-size: 12px; }}
QLabel#avatar {{ background-color: white; border-radius: 8px; border: none; }}

QFrame#glass, QFrame[glass="true"] {{ background-color: {GLASS}; border: {BORDER}; border-radius: 8px; }}
QFrame#glass QLabel, QFrame[glass="true"] QLabel {{ background: transparent; }}
QFrame#glass QLabel#avatar {{ background-color: white; border-radius: 8px; }}

QPushButton {{ background-color: {GLASS}; border: {BORDER}; border-radius: 8px; padding: 6px 14px; min-height: 20px; }}
QPushButton:hover {{ background-color: rgba(255,255,255,0.28); }}
QPushButton:pressed {{ background-color: rgba(255,255,255,0.38); }}
QPushButton:disabled {{ color: rgba(235,245,235,0.4); background-color: rgba(255,255,255,0.07); }}
QPushButton:checked {{ background-color: rgba(255,255,255,0.40); }}
QPushButton[compact="true"] {{ padding: 5px 10px; }}
QPushButton#nav {{ text-align: left; padding: 7px 12px; }}
QPushButton#nav:checked {{ background-color: rgba(255,255,255,0.40); }}
QPushButton#primary {{ background-color: rgba(255,255,255,0.30); }}
QPushButton#danger {{ background-color: rgba(220,90,70,0.35); }}
QPushButton#link {{ background: transparent; border: none; color: rgba(235,245,235,0.8); }}
QPushButton#link:hover {{ color: white; text-decoration: underline; }}

QLineEdit, QComboBox, QDateEdit, QSpinBox, QPlainTextEdit, QTextEdit, QDateTimeEdit {{
    background-color: {GLASS}; border: {BORDER}; border-radius: 8px; padding: 5px 8px;
    selection-background-color: rgba(255,255,255,0.45); selection-color: white; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QPlainTextEdit:focus {{ border: 1px solid rgba(255,255,255,0.8); }}
QLineEdit::placeholder {{ color: rgba(235,245,235,0.55); }}
*[error="true"] {{ border: 1px solid #ff9a8a; background-color: rgba(255,110,90,0.25); }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background-color: rgb(38, 100, 58); border: {BORDER}; selection-background-color: rgba(255,255,255,0.35); outline: none; }}
QCalendarWidget QWidget {{ background-color: rgb(38,100,58); }}
QCalendarWidget QAbstractItemView {{ selection-background-color: rgba(255,255,255,0.4); }}

QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; border: {BORDER}; border-radius: 4px; background: {GLASS}; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background: rgba(255,255,255,0.85); }}

QTableView, QListWidget, QTreeWidget {{ background-color: rgba(255,255,255,0.12); alternate-background-color: rgba(255,255,255,0.06);
    border: {BORDER}; border-radius: 8px; gridline-color: rgba(255,255,255,0.15); selection-background-color: rgba(255,255,255,0.38); selection-color: white; outline: none; }}
QTableView::item {{ padding: 3px 6px; }}
QTableView#frozen {{ border-right: 2px solid rgba(255,255,255,0.55); border-top-right-radius: 0; border-bottom-right-radius: 0; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background-color: rgba(255,255,255,0.22); color: {TEXT}; border: none; border-right: 1px solid rgba(255,255,255,0.15); padding: 6px; }}
QTableCornerButton::section {{ background: transparent; border: none; }}

QTabBar::tab {{ background: {GLASS}; border: {BORDER}; border-bottom: none; border-top-left-radius: 8px; border-top-right-radius: 8px; padding: 6px 10px; margin-right: 2px; }}
QTabBar::tab:selected {{ background: rgba(255,255,255,0.38); }}
QTabWidget::pane {{ border: {BORDER}; border-radius: 8px; top: -1px; }}

QProgressBar {{ background: {GLASS}; border: {BORDER}; border-radius: 8px; text-align: center; height: 18px; }}
QProgressBar::chunk {{ background: rgba(255,255,255,0.65); border-radius: 7px; }}

QScrollBar:vertical {{ background: rgba(255,255,255,0.10); width: 12px; margin: 0; border-radius: 6px; }}
QScrollBar::handle:vertical {{ background: rgba(255,255,255,0.45); min-height: 24px; border-radius: 6px; }}
QScrollBar:horizontal {{ background: rgba(255,255,255,0.10); height: 12px; border-radius: 6px; }}
QScrollBar::handle:horizontal {{ background: rgba(255,255,255,0.45); min-width: 24px; border-radius: 6px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QMenu {{ background-color: rgb(38, 100, 58); border: {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 6px 22px; border-radius: 6px; }}
QMenu::item:selected {{ background-color: rgba(255,255,255,0.30); }}
QMenu::item:disabled {{ color: rgba(235,245,235,0.4); }}
QToolTip {{ background-color: rgb(30, 80, 48); color: {TEXT}; border: {BORDER}; padding: 4px; }}
QStatusBar {{ background: transparent; color: rgba(235,245,235,0.75); }}
QGroupBox {{ border: {BORDER}; border-radius: 8px; margin-top: 12px; padding-top: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
"""


def apply(app):
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
