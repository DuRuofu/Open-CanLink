"""Desktop palette and control sizing for the CAN workbench."""
from pathlib import Path
from PySide6.QtGui import QColor, QPalette

STYLE = """
QWidget { color: #20354b; font-size: 13px; }
QWidget#workspace { background: #eff3f8; }
QWidget#sidebar { background: #f7f9fc; border-right: 1px solid #dbe3ed; }
QFrame#mast { background: #fff; border-bottom: 1px solid #dbe3ed; }
#mast QLabel#brand { color: #20354b; font-size: 19px; font-weight: 700; }
#mast QLabel#online { color: #08766f; font-weight: 600; }
#mast QLabel#offline { color: #64778d; }
QGroupBox { font-size: 14px; font-weight: 600; background: #fff;
    border: 1px solid #b7c6d6; border-radius: 5px; padding: 30px 9px 9px 9px; }
QGroupBox::title { subcontrol-origin: margin; left: 11px; top: 7px; color: #20354b; }
QLabel#muted { color: #64778d; }
QLabel#metric { color: #08766f; font-weight: 600; }
QLabel#empty { color: #8294a8; font-size: 14px; }
QPushButton, QComboBox, QLineEdit, QSpinBox {
    background: #fff; border: 1px solid #ccd8e4; border-radius: 4px;
    padding: 4px 9px; min-height: 20px; }
QComboBox { padding-right: 18px; }
QComboBox::down-arrow { image: url("CHEVRON"); width: 10px; height: 7px; }
QComboBox::drop-down { border: none; width: 22px; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: #8294a8; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QRadioButton::indicator { border: 1px solid #8294a8; width: 12px; height: 12px; border-radius: 7px; }
QRadioButton::indicator:checked { border: 4px solid #0b998b; background: #fff; width: 6px; height: 6px; }
#mast QPushButton { border: none; background: transparent; padding: 5px 12px; }
#mast QPushButton:hover { background: #eaf0f6; }
#mast QPushButton::menu-indicator { image: none; }
QMenu { color: #20354b; background: #fff; border: 1px solid #ccd8e4; padding: 5px; }
QMenu::item { padding: 7px 22px; }
QMenu::item:selected { background: #d8f4ee; }
QMenu::item:disabled { color: #8c9caf; }
QComboBox QAbstractItemView { background: white; selection-background-color: #d8f4ee; selection-color: #12364a; }
QPushButton:hover, QComboBox:hover, QLineEdit:focus, QSpinBox:focus {
    background: #f1fbfa; border-color: #0e9387; }
QPushButton#primary, QPushButton:checked { background: #087f76; color: white; border-color: #087f76; font-weight: 600; }
QPushButton#primary:hover { background: #08695f; }
QPushButton:pressed { background: #cdebe7; }
QPushButton:disabled, QPushButton#primary:disabled {
    color: #8c9caf; background: #f3f6fa; border-color: #e1e8f0; }
QTableView, QTextBrowser { background: #fff; border: 1px solid #b7c6d6; border-radius: 2px;
    gridline-color: #d5dfe9;
    alternate-background-color: #f6f9fc; selection-background-color: #d6f3ee; selection-color: #0b504c; }
QTextBrowser { padding: 5px; font-size: 12px; background: #f7f9fc; }
QHeaderView::section { background: #eaf0f6; color: #486077; border: 0;
    border-right: 1px solid #b7c6d6; border-bottom: 1px solid #b7c6d6; padding: 7px 3px; font-weight: 600; }
QTableWidget QPushButton { min-height: 16px; padding: 2px; }

QTabBar::tab { padding: 18px 15px; font-weight: 600; color: #637790; border-bottom: 3px solid transparent; }
QTabBar::tab:selected { color: #07756b; border-bottom-color: #0b998b; }
QTabBar::tab:hover { color: #07756b; }
QProgressBar { color: #20354b; border: 0; background: #eaf0f6; text-align: center; min-height: 24px; }
QProgressBar::chunk { background: #8fe0ce; }
QSplitter::handle { background: #ccd8e4; }
QSplitter::handle:hover { background: #0b998b; }
QTabWidget::pane { background: #fff; border: 1px solid #b7c6d6; }
QTabWidget QTabBar::tab { padding: 8px 18px; background: #eaf0f6; }
QTabWidget QTabBar::tab:selected { background: #fff; border-bottom: 2px solid #0b998b; }
QPushButton#flat { border: none; color: #486077; background: transparent; padding: 4px 8px; }
QPushButton#flat:hover { background: #eaf0f6; }
""".replace("CHEVRON", Path(__file__).with_name("chevron.svg").as_posix())

DARK = {
    "#b7c6d6": "#52677f", "#d5dfe9": "#384b61",
    "#8fe0ce": "#21625c", "#20354b": "#dce6f1", "#eff3f8": "#101823", "#12283f": "#192b3f",
    "#dbe3ed": "#354459", "#64778d": "#a5b6ca", "#08766f": "#57d5be",
    "#8294a8": "#97a9bf", "#ccd8e4": "#42546a", "#fff": "#1c2838",
    "#d8f4ee": "#21574f", "#12364a": "#dbfff8", "#f1fbfa": "#22384a",
    "#cdebe7": "#21574f", "#8c9caf": "#899cb1", "#f3f6fa": "#243143",
    "#e1e8f0": "#344254", "#f6f9fc": "#202e40", "#d6f3ee": "#255951",
    "#0b504c": "#ddfffa", "#f7f9fc": "#131f2d", "#eaf0f6": "#29394c",
    "#486077": "#bbccdd", "#637790": "#98acc4", "#07756b": "#5ad6bf",
}


def stylesheet(dark):
    if not dark:
        return STYLE
    result = STYLE.replace("background: white;", "background: #fff;")
    for light, night in DARK.items():
        result = result.replace(light + ";", night + ";")
    return result

def palette(dark):
    palette = QPalette()
    for role, light, night in (
        ("Window", "#ffffff", "#1c2838"), ("Base", "#ffffff", "#1c2838"),
        ("Button", "#ffffff", "#29394c"), ("Text", "#20354b", "#dce6f1"),
        ("ButtonText", "#20354b", "#dce6f1"), ("WindowText", "#20354b", "#dce6f1"),
        ("PlaceholderText", "#64778d", "#a5b6ca"), ("Highlight", "#087f76", "#087f76"),
        ("HighlightedText", "#ffffff", "#ffffff"),
    ):
        palette.setColor(QPalette.ColorRole[role], QColor(night if dark else light))
    return palette
