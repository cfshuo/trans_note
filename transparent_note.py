#!/usr/bin/env python3
import sys
import ctypes
import winreg
import os
import json
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QTextEdit, QWidget, QHBoxLayout,
    QPushButton, QVBoxLayout, QSizeGrip, QColorDialog, QMenu
)
from PySide6.QtCore import Qt, Signal, QRect
from PySide6.QtGui import (
    QShortcut, QKeySequence, QTextCharFormat, QColor, QFont, QAction
)

# 配置文件存储路径
CONFIG_PATH = os.path.join(os.path.expanduser("~"), "tasknote_config.json")
SAVE_PATH = os.path.join(os.path.expanduser("~"), "tasknote_data.html")


# ---------------------------------------------------------------------------
# Windows 系统功能
# ---------------------------------------------------------------------------
def get_app_path():
    if getattr(sys, 'frozen', False):
        return sys.executable
    return os.path.abspath(sys.argv[0])


def set_window_click_through(hwnd: int, enabled: bool) -> None:
    GWL_EXSTYLE = -20
    WS_EX_TRANSPARENT = 0x00000020
    WS_EX_LAYERED = 0x00080000
    style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    if enabled:
        style |= (WS_EX_TRANSPARENT | WS_EX_LAYERED)
    else:
        style &= ~WS_EX_TRANSPARENT
        style |= WS_EX_LAYERED
    ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0037)


REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_NAME = "TaskNoteApp"


def set_auto_start(enabled: bool) -> None:
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY, 0, winreg.KEY_SET_VALUE)
        if enabled:
            path = get_app_path()
            cmd = f'"{path}"' if path.endswith(".exe") else f'pythonw "{path}"'
            winreg.SetValueEx(key, REG_NAME, 0, winreg.REG_SZ, cmd)
        else:
            winreg.DeleteValue(key, REG_NAME)
        winreg.CloseKey(key)
    except:
        pass


def is_auto_start_enabled() -> bool:
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY, 0, winreg.KEY_READ)
        winreg.QueryValueEx(key, REG_NAME)
        winreg.CloseKey(key)
        return True
    except:
        return False


# ---------------------------------------------------------------------------
# 样式
# ---------------------------------------------------------------------------
COLOR_ULTRA_LIGHT = "rgba(245, 245, 245, 0.15)"
BUTTON_STYLE = """
    QPushButton { background: transparent; color: #333; border: none; padding: 4px 6px; font-size: 14px; }
    QPushButton:hover { background: rgba(0, 0, 0, 25); border-radius: 4px; }
    QPushButton:disabled { color: rgba(0, 0, 0, 40); }
"""
GLOBAL_STYLE = """
    QToolTip { color: white; background-color: transparent; border: none; }
    QMenu { background-color: #1a1a1a; color: white; border: 1px solid #333; padding: 5px; }
    QMenu::item { padding: 5px 25px; }
    QMenu::item:selected { background-color: #444; border-radius: 3px; }
"""


class ChineseTextEdit(QTextEdit):
    def contextMenuEvent(self, event):
        menu = QMenu(self)
        actions = [
            ("撤销", self.undo, "Ctrl+Z", self.document().isUndoAvailable()),
            ("重做", self.redo, "Ctrl+Y", self.document().isRedoAvailable()),
            (None, None, None, True),
            ("剪切", self.cut, "Ctrl+X", self.textCursor().hasSelection() and not self.isReadOnly()),
            ("复制", self.copy, "Ctrl+C", self.textCursor().hasSelection()),
            ("粘贴", self.paste, "Ctrl+V", self.canPaste() and not self.isReadOnly()),
            (None, None, None, True),
            ("全选", self.selectAll, "Ctrl+A", True)
        ]
        for name, slot, sc, en in actions:
            if name is None:
                menu.addSeparator()
            else:
                a = QAction(name, self, triggered=slot, shortcut=sc)
                a.setEnabled(en);
                menu.addAction(a)
        menu.exec(event.globalPos())


class ToolbarWindow(QWidget):
    lock_clicked = Signal();
    font_inc_clicked = Signal();
    font_dec_clicked = Signal()
    format_bold = Signal();
    format_underline = Signal();
    format_wavy = Signal()
    format_color = Signal();
    auto_start_clicked = Signal();
    exit_clicked = Signal()

    def __init__(self, editor) -> None:
        super().__init__()
        self.editor_ref = editor
        self._drag_pos = None
        # 使用 Qt.Tool 隐藏任务栏图标，同时不设置顶以便被其他程序覆盖
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedHeight(36)
        self.container = QWidget(self)
        main_lay = QHBoxLayout(self);
        main_lay.setContentsMargins(0, 0, 0, 0);
        main_lay.addWidget(self.container)
        lay = QHBoxLayout(self.container);
        lay.setContentsMargins(8, 0, 8, 0);
        lay.setSpacing(2)

        self.btn_lock = QPushButton();
        self.btn_lock.setStyleSheet(BUTTON_STYLE)
        self.btn_lock.clicked.connect(self.lock_clicked.emit);
        lay.addWidget(self.btn_lock)
        self.btn_inc = QPushButton("A⁺");
        self.btn_inc.setStyleSheet(BUTTON_STYLE)
        self.btn_inc.clicked.connect(self.font_inc_clicked.emit);
        lay.addWidget(self.btn_inc)
        self.btn_dec = QPushButton("A⁻");
        self.btn_dec.setStyleSheet(BUTTON_STYLE)
        self.btn_dec.clicked.connect(self.font_dec_clicked.emit);
        lay.addWidget(self.btn_dec)

        lay.addSpacing(10)
        self.btns = []
        for t, tip, sig in [("B", "加粗", self.format_bold), ("U", "下划线", self.format_underline),
                            ("〰", "波浪线", self.format_wavy), ("🎨", "颜色", self.format_color)]:
            b = QPushButton(t);
            b.setToolTip(tip);
            b.setStyleSheet(BUTTON_STYLE)
            b.clicked.connect(sig.emit);
            lay.addWidget(b);
            self.btns.append(b)

        lay.addStretch()
        self.btn_auto = QPushButton();
        self.btn_auto.setStyleSheet(BUTTON_STYLE)
        self.btn_auto.clicked.connect(self.auto_start_clicked.emit);
        lay.addWidget(self.btn_auto)

        self.btn_close = QPushButton("✕");
        self.btn_close.setStyleSheet(BUTTON_STYLE)
        self.btn_close.clicked.connect(self.exit_clicked.emit);
        lay.addWidget(self.btn_close)

    def refresh(self, locked):
        self.container.setStyleSheet(f"background: {COLOR_ULTRA_LIGHT}; border-radius: 4px 4px 0 0;")
        self.btn_lock.setText("🔒" if locked else "🔓")
        for b in self.btns + [self.btn_inc, self.btn_dec]: b.setEnabled(not locked)
        self.btn_auto.setText("⚡" if is_auto_start_enabled() else "○")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and not self.editor_ref.locked:
            self._drag_pos = e.globalPosition().toPoint();
            e.accept()

    def mouseMoveEvent(self, e):
        if self._drag_pos and not self.editor_ref.locked:
            delta = e.globalPosition().toPoint() - self._drag_pos
            self.editor_ref.move(self.editor_ref.pos() + delta)
            self._drag_pos = e.globalPosition().toPoint();
            self.editor_ref.sync_pos();
            e.accept()


class EditorWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.locked = False
        self.font_size = 18
        self._first_show = True

        # 使用 Qt.Tool 隐藏任务栏图标
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)

        cw = QWidget();
        self.setCentralWidget(cw)
        self.main_layout = QVBoxLayout(cw);
        self.main_layout.setContentsMargins(0, 0, 0, 0);
        self.main_layout.setSpacing(0)

        self.editor = ChineseTextEdit();
        self.editor.setFrameStyle(0)
        self.editor.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.main_layout.addWidget(self.editor)

        self.resizer_bar = QWidget();
        self.resizer_bar.setFixedHeight(14)
        res_lay = QHBoxLayout(self.resizer_bar);
        res_lay.setContentsMargins(0, 0, 2, 2);
        res_lay.addStretch()
        res_lay.addWidget(QSizeGrip(self.resizer_bar));
        self.main_layout.addWidget(self.resizer_bar)

        self.toolbar = ToolbarWindow(self)
        self.toolbar.lock_clicked.connect(self.toggle_lock)
        self.toolbar.font_inc_clicked.connect(self.change_font_inc)
        self.toolbar.font_dec_clicked.connect(self.change_font_dec)
        self.toolbar.format_bold.connect(self.toggle_bold)
        self.toolbar.format_underline.connect(self.toggle_underline)
        self.toolbar.format_wavy.connect(self.toggle_wavy)
        self.toolbar.format_color.connect(self.pick_color)
        self.toolbar.auto_start_clicked.connect(self.toggle_auto)
        self.toolbar.exit_clicked.connect(self.safe_exit)

        QShortcut(QKeySequence("Ctrl+L"), self).activated.connect(self.toggle_lock)

        if os.path.exists(SAVE_PATH):
            with open(SAVE_PATH, "r", encoding="utf-8") as f:
                self.editor.setHtml(f.read())

    def safe_exit(self):
        try:
            with open(SAVE_PATH, "w", encoding="utf-8") as f:
                f.write(self.editor.toHtml())
            config = {
                "x": self.x(), "y": self.y(), "width": self.width(), "height": self.height(),
                "locked": self.locked, "font_size": self.font_size
            }
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(config, f)
        except:
            pass
        finally:
            QApplication.instance().quit()
            os._exit(0)

    def sync_pos(self):
        self.toolbar.setGeometry(self.x(), self.y() - 36, self.width(), 36)

    def toggle_lock(self):
        self.locked = not self.locked;
        self.editor.setReadOnly(self.locked)
        set_window_click_through(int(self.winId()), self.locked);
        self.refresh_ui()

    def toggle_auto(self):
        set_auto_start(not is_auto_start_enabled()); self.toolbar.refresh(self.locked)

    def toggle_bold(self):
        fmt = self.editor.currentCharFormat();
        fmt.setFontWeight(QFont.Normal if fmt.fontWeight() == QFont.Bold else QFont.Bold)
        self.editor.mergeCurrentCharFormat(fmt)

    def toggle_underline(self):
        fmt = self.editor.currentCharFormat();
        is_u = fmt.fontUnderline() and fmt.underlineStyle() == QTextCharFormat.SingleUnderline
        fmt.setFontUnderline(not is_u);
        fmt.setUnderlineStyle(QTextCharFormat.SingleUnderline);
        self.editor.mergeCurrentCharFormat(fmt)

    def toggle_wavy(self):
        fmt = self.editor.currentCharFormat();
        is_w = fmt.fontUnderline() and fmt.underlineStyle() == QTextCharFormat.WaveUnderline
        fmt.setFontUnderline(not is_w);
        fmt.setUnderlineColor(QColor("#FF4444"));
        fmt.setUnderlineStyle(QTextCharFormat.WaveUnderline);
        self.editor.mergeCurrentCharFormat(fmt)

    def pick_color(self):
        c = QColorDialog.getColor(self.editor.textColor(), self, "颜色")
        if c.isValid(): self.editor.setTextColor(c)

    def refresh_ui(self):
        bg = "transparent" if self.locked else COLOR_ULTRA_LIGHT
        self.editor.viewport().setStyleSheet("background: transparent;");
        self.editor.setStyleSheet(f"background: {bg}; border: none;")
        self.resizer_bar.setVisible(not self.locked)
        if not self.locked: self.resizer_bar.setStyleSheet(
            f"background: {COLOR_ULTRA_LIGHT}; border-radius: 0 0 4px 4px;")
        if self.locked: set_window_click_through(int(self.winId()), True)
        self.toolbar.refresh(self.locked);
        self.editor.setCursor(Qt.ArrowCursor if self.locked else Qt.IBeamCursor)

    def change_font_inc(self):
        self.font_size += 2;
        self.editor.selectAll();
        self.editor.setFontPointSize(self.font_size)
        c = self.editor.textCursor();
        c.clearSelection();
        self.editor.setTextCursor(c)

    def change_font_dec(self):
        self.font_size = max(8, self.font_size - 2);
        self.editor.selectAll();
        self.editor.setFontPointSize(self.font_size)
        c = self.editor.textCursor();
        c.clearSelection();
        self.editor.setTextCursor(c)

    def moveEvent(self, e):
        self.sync_pos(); super().moveEvent(e)

    def resizeEvent(self, e):
        self.sync_pos(); super().resizeEvent(e)

    def showEvent(self, e):
        if self._first_show:
            if os.path.exists(CONFIG_PATH):
                try:
                    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                        cfg = json.load(f)
                        self.setGeometry(cfg.get("x", 500), cfg.get("y", 400), cfg.get("width", 480),
                                         cfg.get("height", 280))
                        self.font_size = cfg.get("font_size", 18)
                        self.locked = cfg.get("locked", False)
                        if self.locked:
                            self.editor.setReadOnly(True)
                            set_window_click_through(int(self.winId()), True)
                except:
                    pass
            else:
                self.resize(480, 280);
                self.move(500, 400)
            self._first_show = False
            self.refresh_ui()
            self.sync_pos()
            self.toolbar.show()
        super().showEvent(e)


if __name__ == "__main__":
    app = QApplication(sys.argv);
    app.setStyleSheet(GLOBAL_STYLE)
    if sys.platform == "win32": ctypes.windll.shcore.SetProcessDpiAwareness(1)
    win = EditorWindow()
    win.show()
    sys.exit(app.exec())