"""Qt fonts and styling, matching the existing wx desktop palette."""
from functools import lru_cache
from PySide6.QtGui import QColor, QFont
from src.palette import C


@lru_cache(maxsize=32)
def font(size=9, bold=False, mono=False):
    result = QFont('Consolas' if mono else 'Microsoft JhengHei UI', size)
    result.setBold(bold)
    return result


@lru_cache(maxsize=32)
def colour(key):
    return QColor(C[key])


STYLE = '''
QWidget { color: %(text)s; }
QMainWindow, QWidget#root { background: %(bg)s; }
QFrame#panel, QListView { background: %(panel)s; border: 0; }
QFrame#toolbar, QFrame#bar { background: %(header_bg)s; border: 0; }
QLabel { background: transparent; }
QLineEdit { background: %(panel)s; border: 1px solid %(border)s; padding: 4px 8px; }
QLineEdit:focus { border: 1px solid %(primary)s; }
QPushButton { background: %(panel)s; border: 1px solid %(border)s; padding: 4px 8px; min-height: 20px; }
QPushButton:hover { background: %(active)s; border-color: %(primary)s; }
QPushButton:pressed { background: %(group_bg)s; }
QPushButton:disabled { color: %(sub)s; background: %(group_bg)s; }
QPushButton[kind="primary"] { background: %(primary)s; color: white; border-color: %(primary)s; }
QPushButton[kind="primary"]:hover { background: %(primary_hover)s; }
QPushButton[kind="success"] { background: %(success)s; color: white; border-color: %(success)s; }
QPushButton[kind="danger"] { color: %(danger)s; }
QPushButton[kind]:disabled { color: %(sub)s; background: %(group_bg)s; border-color: %(border)s; }
QScrollBar:vertical { background: %(header_bg)s; width: 12px; margin: 0; }
QScrollBar::handle:vertical { background: %(border)s; min-height: 30px; border-radius: 5px; margin: 2px; }
QScrollBar::handle:vertical:hover { background: %(sub)s; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QToolTip { color: %(text)s; background: %(panel)s; border: 1px solid %(border)s; }
QSpinBox { background: %(panel)s; border: 1px solid %(primary)s; }
''' % C
