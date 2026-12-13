"""Desktop palette and control sizing for the CAN workbench."""
from pathlib import Path
from string import Template
from PySide6.QtGui import QColor, QPalette

STYLE = Template("""
QWidget { color: $text; font-size: 13px; }
QWidget#workspace { background: $workspace; }
QWidget#sidebar { background: $sidebar; border-right: 1px solid $grid; }
QFrame#mast { background: $surface; border-bottom: 1px solid $grid; }
#mast QLabel#brand { color: $text; font-size: 19px; font-weight: 700; }
#mast QLabel#online { color: $online; font-weight: 600; }
#mast QLabel#offline { color: $muted; }
QGroupBox { font-size: 14px; font-weight: 600; background: $surface;
    border: 1px solid $edge; border-radius: 5px; padding: 30px 9px 9px 9px; }
QGroupBox::title { subcontrol-origin: margin; left: 11px; top: 7px; color: $text; }
QLabel#muted { color: $muted; }
QLabel#metric { color: $text; font-weight: 600; }
QLabel#empty { color: $hint; font-size: 14px; }
QPushButton, QComboBox, QLineEdit, QAbstractSpinBox {
    background: $surface; border: 1px solid $edge; border-radius: 4px;
    padding: 4px 9px; min-height: 20px; }
QComboBox { padding-right: 18px; }
QComboBox::down-arrow { image: url("CHEVRON"); width: 10px; height: 7px; }
QComboBox::drop-down { border: none; width: 22px; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: $hint; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QRadioButton::indicator { border: 1px solid $hint; width: 12px; height: 12px; border-radius: 7px; }
QRadioButton::indicator:checked { border: 4px solid $text; background: $surface; width: 6px; height: 6px; }
#mast QPushButton { border: none; background: transparent; padding: 5px 12px; }
#mast QPushButton:hover { background: $hover; }
#mast QPushButton::menu-indicator { image: none; }
QMenu { color: $text; background: $surface; border: 1px solid $edge; padding: 5px; }
QMenu::item { padding: 7px 22px; }
QMenu::item:selected { background: $selection; }
QMenu::item:disabled { color: $disabled; }
QComboBox QAbstractItemView { background: $surface; selection-background-color: $selection; selection-color: $text; }
QPushButton:hover, QComboBox:hover, QLineEdit:focus, QAbstractSpinBox:focus {
    background: $hover; border-color: $focus; }
QPushButton#primary, QPushButton:checked { background: $text; color: $inverse; border-color: $text; font-weight: 600; }
QPushButton#primary:hover, QPushButton:checked:hover { background: $pressed; border-color: $pressed; }
QPushButton:pressed { background: $selection; }
QPushButton:disabled, QPushButton:checked:disabled, QPushButton#primary:disabled {
    color: $disabled; background: $hover; border-color: $grid; }
QTableView, QTextBrowser { background: $surface; border: 1px solid $edge; border-radius: 2px;
    gridline-color: $grid;
    alternate-background-color: $stripe; selection-background-color: $selection; selection-color: $text; }
QTextBrowser { padding: 5px; font-size: 12px; background: $sidebar; }
QHeaderView::section { background: $hover; color: $muted; border: 0;
    border-right: 1px solid $edge; border-bottom: 1px solid $edge; padding: 7px 3px; font-weight: 600; }
QTableWidget QPushButton { min-height: 16px; padding: 2px; }

QTabBar::tab { padding: 18px 15px; font-weight: 600; color: $muted; border-bottom: 3px solid transparent; }
QTabBar::tab:selected { color: $text; border-bottom-color: $text; }
QTabBar::tab:hover { color: $text; }
QProgressBar { color: $text; border: 0; background: $hover; text-align: center; min-height: 24px; }
QProgressBar::chunk { background: $selection; }
QSplitter::handle { background: $edge; }
QSplitter::handle:hover { background: $text; }
QTabWidget::pane { background: $surface; border: 1px solid $edge; }
QTabWidget QTabBar::tab { padding: 8px 18px; background: $hover; }
QTabWidget QTabBar::tab:selected { background: $surface; border-bottom: 2px solid $text; }
QPushButton#flat { border: none; color: $muted; background: transparent; padding: 4px 8px; }
QPushButton#flat:hover { background: $hover; }
QToolTip { background: $surface; color: $text; border: 1px solid $edge; padding: 4px; }
QComboBox:disabled { color: $muted; background: $stripe; }
""")

# Shared by QSS and native Qt controls. Keep colour for status and data.
LIGHT = dict(
    text="#202020", inverse="#ffffff", muted="#606060", hint="#757575", online="#147347",
    surface="#ffffff", workspace="#fafafa", sidebar="#f4f4f4", edge="#cdcdcd",
    grid="#e2e2e2", stripe="#fafafa", hover="#efefef", selection="#dedede",
    focus="#777777", pressed="#393939", disabled="#929292",
)
DARK = dict(
    text="#eeeeee", inverse="#191919", muted="#bdbdbd", hint="#a0a0a0", online="#77d5a1",
    surface="#232323", workspace="#1c1c1c", sidebar="#181818", edge="#505050",
    grid="#393939", stripe="#272727", hover="#303030", selection="#464646",
    focus="#aaaaaa", pressed="#d5d5d5", disabled="#878787",
)


def stylesheet(dark):
    return STYLE.substitute(DARK if dark else LIGHT).replace(
        "CHEVRON", Path(__file__).with_name("chevron.svg").as_posix())


def palette(dark):
    colors = DARK if dark else LIGHT
    result = QPalette()
    roles = dict(Window="surface", Base="surface", AlternateBase="stripe", Button="surface",
                 Text="text", ButtonText="text", WindowText="text", PlaceholderText="hint",
                 Highlight="selection", HighlightedText="text", ToolTipBase="surface",
                 ToolTipText="text", Mid="edge", Accent="text")
    for role, key in roles.items():
        result.setColor(QPalette.ColorRole[role], QColor(colors[key]))
    return result
