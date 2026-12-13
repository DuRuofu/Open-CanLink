"""CAN workspaces with navigation in the main toolbar."""
from PySide6.QtWidgets import QStackedWidget, QTabBar


class TabWidget(QStackedWidget):
    def __init__(self):
        super().__init__()
        self.bar = QTabBar()
        self.bar.setDrawBase(False)
        self.bar.setExpanding(False)
        self.bar.currentChanged.connect(self.setCurrentIndex)
        self.currentChanged.connect(self.bar.setCurrentIndex)

    def add_tab(self, widget, title):
        self.addWidget(widget)
        self.bar.addTab(title)
