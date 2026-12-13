"""Log Manager - 统一日志格式管理，支持彩色输出"""
from datetime import datetime
from html import escape


class LogManager:
    """日志管理器，提供统一的日志格式和彩色输出"""

    LIGHT = dict(INFO="#516479", SEND="#155bbe", RECV="#08766f", ERROR="#bf3445", WARNING="#93570b")
    DARK = dict(INFO="#acbfd2", SEND="#79baff", RECV="#61dbc1", ERROR="#ff929e", WARNING="#ffcc80")

    def set_dark(self, dark):
        colors = self.DARK if dark else self.LIGHT
        if self._text_browser and colors != self.colors:
            bar = self._text_browser.verticalScrollBar()
            position = bar.value()
            tail = position >= bar.maximum() - 1
            html = self._text_browser.toHtml()
            for key, color in self.colors.items():
                html = html.replace("color:" + color, "color:" + colors[key])
            self._text_browser.setHtml(html)
            bar.setValue(bar.maximum() if tail else position)
        self.colors = colors

    def __init__(self, text_browser=None):
        self.colors = self.LIGHT
        self._text_browser = text_browser

    def set_text_browser(self, text_browser):
        """设置日志显示组件"""
        self._text_browser = text_browser

    def log(self, message, msg_type="INFO"):
        """添加日志"""
        if self._text_browser is None:
            return

        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        color = self.colors.get(msg_type, "black")
        formatted_msg = f'<span style="color: {color}">[{timestamp}] [{msg_type}] {escape(message)}</span>'

        self._text_browser.append(formatted_msg)

        # Trim old lines to prevent memory bloat (batch remove)
        doc = self._text_browser.document()
        max_blocks = 5000
        while doc.blockCount() > max_blocks:
            cursor = self._text_browser.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start)
            cursor.select(cursor.SelectionType.BlockUnderCursor)
            cursor.removeSelectedText()
            cursor.deleteChar()

        # 自动滚动到底部
        cursor = self._text_browser.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self._text_browser.setTextCursor(cursor)

    def info(self, message):
        self.log(message, "INFO")

    def send(self, message):
        self.log(message, "SEND")

    def recv(self, message):
        self.log(message, "RECV")

    def error(self, message):
        self.log(message, "ERROR")

    def warning(self, message):
        self.log(message, "WARNING")

    def clear(self):
        """清空日志"""
        if self._text_browser:
            self._text_browser.clear()

    def save_to_file(self, filepath):
        """保存日志到文件"""
        if self._text_browser is None:
            return False
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(self._text_browser.toPlainText())
            return True
        except Exception:
            return False