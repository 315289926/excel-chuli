from PySide6.QtWidgets import QPlainTextEdit


class LogPanel(QPlainTextEdit):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("logPanel")
        self.setReadOnly(True)
        self.setMaximumBlockCount(1000)
        self.setPlaceholderText("执行日志")

    def write(self, message: str) -> None:
        self.appendPlainText(message)
