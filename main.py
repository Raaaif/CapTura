import sys
import os
import math

# IMPORTANTE: a consciencia de DPI precisa ser definida ANTES de importar Qt.
# Isso evita que o Windows virtualize coordenadas em notebooks com 125/150/200%
# enquanto outro monitor usa 100%.
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
os.environ.setdefault("QT_SCALE_FACTOR_ROUNDING_POLICY", "PassThrough")


def enable_windows_dpi_awareness():
    """Ativa Per-Monitor DPI Awareness V2 antes do carregamento do Qt."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        user32 = ctypes.windll.user32
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    try:
        import ctypes
        # PROCESS_PER_MONITOR_DPI_AWARE = 2
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


enable_windows_dpi_awareness()

from PySide6.QtCore import Qt, QPoint, QRect, QTimer, QAbstractNativeEventFilter
from PySide6.QtGui import (
    QPainter, QPen, QColor, QPixmap, QImage, QGuiApplication, QAction,
    QKeySequence, QIcon
)
from PySide6.QtWidgets import (
    QApplication, QWidget, QMainWindow, QToolBar, QFileDialog,
    QColorDialog, QInputDialog, QSystemTrayIcon, QMenu, QMessageBox
)

APP_NAME = "CapTura"
HOTKEY_TEXT = "Ctrl+Shift+S"
HOTKEY_ID = 0x4354  # "CT"


def resource_path(relative_path):
    """Retorna o caminho correto tanto no VS Code quanto no EXE do PyInstaller."""
    base_path = getattr(sys, "_MEIPASS", os.path.abspath(os.path.dirname(__file__)))
    return os.path.join(base_path, relative_path)


def app_icon():
    icon_path = resource_path(os.path.join("assets", "captura.ico"))
    icon = QIcon(icon_path)
    if icon.isNull():
        icon = QIcon(resource_path(os.path.join("assets", "captura_icon.png")))
    return icon


def _windows_monitor_map():
    r"""Retorna {\\.\DISPLAYx: (left, top, width, height)} em pixels fisicos."""
    if sys.platform != "win32":
        return {}
    try:
        import ctypes
        from ctypes import wintypes

        class RECT(ctypes.Structure):
            _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                        ("right", wintypes.LONG), ("bottom", wintypes.LONG)]

        class MONITORINFOEXW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("rcMonitor", RECT),
                ("rcWork", RECT),
                ("dwFlags", wintypes.DWORD),
                ("szDevice", wintypes.WCHAR * 32),
            ]

        result = {}
        MONITORENUMPROC = ctypes.WINFUNCTYPE(
            wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
            ctypes.POINTER(RECT), wintypes.LPARAM
        )

        def callback(hmon, hdc, lprc, data):
            info = MONITORINFOEXW()
            info.cbSize = ctypes.sizeof(MONITORINFOEXW)
            if ctypes.windll.user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
                r = info.rcMonitor
                result[str(info.szDevice)] = (
                    int(r.left), int(r.top), int(r.right-r.left), int(r.bottom-r.top)
                )
            return True

        cb = MONITORENUMPROC(callback)
        ctypes.windll.user32.EnumDisplayMonitors(None, None, cb, 0)
        return result
    except Exception:
        return {}


def _native_rect_for_screen(screen):
    """Localiza o retangulo fisico do QScreen; usa fallback seguro se necessario."""
    monitors = _windows_monitor_map()
    name = screen.name()
    if name in monitors:
        return monitors[name]
    # Alguns bindings retornam DISPLAY1 sem o prefixo \\.\
    for device, rect in monitors.items():
        if device.upper().endswith(name.upper()) or name.upper().endswith(device.upper().split('\\')[-1]):
            return rect
    g = screen.geometry()
    dpr = max(1.0, float(screen.devicePixelRatio()))
    return (
        int(round(g.x() * dpr)), int(round(g.y() * dpr)),
        int(round(g.width() * dpr)), int(round(g.height() * dpr))
    )


def _capture_native_rect(native_rect):
    """Captura pixels fisicos sem passar pelo redimensionamento do Qt."""
    left, top, width, height = native_rect
    try:
        import mss
        with mss.mss() as sct:
            shot = sct.grab({"left": left, "top": top, "width": width, "height": height})
            # mss entrega BGRA; ARGB32 em little-endian usa a mesma ordem em memoria.
            image = QImage(shot.bgra, shot.width, shot.height, shot.width * 4, QImage.Format_ARGB32)
            return image.copy()
    except Exception:
        # Fallback para Qt, preservando a resolucao retornada pelo monitor.
        screen = QGuiApplication.screenAt(QPoint(left, top)) or QGuiApplication.primaryScreen()
        return screen.grabWindow(0).toImage().copy()


class WindowsHotkeyFilter(QAbstractNativeEventFilter):
    """Recebe o WM_HOTKEY registrado pela API do Windows."""

    WM_HOTKEY = 0x0312

    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def nativeEventFilter(self, event_type, message):
        if sys.platform != "win32":
            return False, 0

        try:
            import ctypes
            from ctypes import wintypes

            msg = wintypes.MSG.from_address(int(message))
            if msg.message == self.WM_HOTKEY and msg.wParam == HOTKEY_ID:
                # Coloca a ação de captura na fila do Qt para evitar reentrância.
                QTimer.singleShot(0, self.callback)
                return True, 0
        except Exception:
            pass

        return False, 0


class GlobalHotkey:
    MOD_CONTROL = 0x0002
    MOD_SHIFT = 0x0004
    MOD_NOREPEAT = 0x4000

    def __init__(self, app, callback):
        self.app = app
        self.callback = callback
        self.registered = False
        self.filter = None

    def register(self):
        if sys.platform != "win32":
            return False, "Atalho global automático está disponível no Windows."

        import ctypes

        user32 = ctypes.windll.user32
        modifiers = self.MOD_CONTROL | self.MOD_SHIFT | self.MOD_NOREPEAT
        vk_s = ord("S")

        ok = bool(user32.RegisterHotKey(None, HOTKEY_ID, modifiers, vk_s))
        if not ok:
            return False, (
                f"Não foi possível registrar {HOTKEY_TEXT}. "
                "Provavelmente outro programa já está usando esse atalho."
            )

        self.filter = WindowsHotkeyFilter(self.callback)
        self.app.installNativeEventFilter(self.filter)
        self.registered = True
        return True, None

    def unregister(self):
        if not self.registered or sys.platform != "win32":
            return

        try:
            import ctypes
            ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_ID)
        finally:
            if self.filter is not None:
                self.app.removeNativeEventFilter(self.filter)
            self.filter = None
            self.registered = False


class MonitorCaptureOverlay(QWidget):
    """Overlay por monitor, com visualizacao transparente e recorte 1:1.

    O screenshot NAO e desenhado/redimensionado na tela. O usuario enxerga o
    proprio desktop por baixo de uma camada translucida. Assim nao existe zoom
    visual em monitores com DPI diferente. A imagem final vem de uma captura
    nativa em pixels fisicos feita antes do overlay aparecer.
    """

    def __init__(self, screen, native_rect, on_captured, on_cancelled):
        super().__init__()
        self.screen = screen
        self.native_rect = native_rect
        self.on_captured = on_captured
        self.on_cancelled = on_cancelled
        self.start = QPoint()
        self.end = QPoint()
        self.dragging = False
        self._finished = False

        # Captura em pixels fisicos ANTES de mostrar qualquer overlay.
        self.source_image = _capture_native_rect(native_rect)

        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setCursor(Qt.CrossCursor)
        self.setFocusPolicy(Qt.StrongFocus)

        # Geometria inicial pelo Qt. No showEvent, SetWindowPos garante os
        # limites FISICOS exatos do monitor no Windows.
        self.setGeometry(screen.geometry())

    def showEvent(self, event):
        super().showEvent(event)
        self._place_on_native_monitor()
        self.raise_()

    def _place_on_native_monitor(self):
        if sys.platform != "win32":
            return
        try:
            import ctypes
            left, top, width, height = self.native_rect
            hwnd = int(self.winId())
            HWND_TOPMOST = -1
            SWP_SHOWWINDOW = 0x0040
            ctypes.windll.user32.SetWindowPos(
                hwnd, HWND_TOPMOST, left, top, width, height, SWP_SHOWWINDOW
            )
        except Exception:
            pass

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start = event.position().toPoint()
            self.end = self.start
            self.dragging = True
            self.update()
        elif event.button() == Qt.RightButton:
            self._cancel()

    def mouseMoveEvent(self, event):
        if self.dragging:
            self.end = event.position().toPoint()
            self.update()

    def _logical_to_source_rect(self, rect):
        """Mapeia o cliente Qt para os pixels nativos capturados, sem suposicao de DPI."""
        # A relacao e calculada pela dimensao REAL da captura / dimensao LOGICA
        # atual do QWidget. Isso funciona em 100%, 125%, 150%, 175%, 200% etc.
        ratio_x = self.source_image.width() / max(1, self.width())
        ratio_y = self.source_image.height() / max(1, self.height())

        x1 = int(round(rect.left() * ratio_x))
        y1 = int(round(rect.top() * ratio_y))
        x2 = int(round((rect.right() + 1) * ratio_x))
        y2 = int(round((rect.bottom() + 1) * ratio_y))

        x1 = max(0, min(x1, self.source_image.width() - 1))
        y1 = max(0, min(y1, self.source_image.height() - 1))
        x2 = max(x1 + 1, min(x2, self.source_image.width()))
        y2 = max(y1 + 1, min(y2, self.source_image.height()))
        return QRect(x1, y1, x2 - x1, y2 - y1)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.dragging:
            self.dragging = False
            rect = QRect(self.start, self.end).normalized().intersected(self.rect())
            if rect.width() > 5 and rect.height() > 5:
                src_rect = self._logical_to_source_rect(rect)
                crop_img = self.source_image.copy(src_rect)
                crop = QPixmap.fromImage(crop_img)
                crop.setDevicePixelRatio(1.0)
                self._finished = True
                self.on_captured(self, crop)
            else:
                self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self._cancel()

    def _cancel(self):
        if self._finished:
            return
        self._finished = True
        self.on_cancelled()

    def close_silently(self):
        self._finished = True
        self.close()

    def paintEvent(self, event):
        p = QPainter(self)
        # Escurece o desktop real por baixo. Nao ha screenshot redimensionado.
        p.fillRect(self.rect(), QColor(0, 0, 0, 105))

        if not self.start.isNull() and not self.end.isNull():
            rect = QRect(self.start, self.end).normalized().intersected(self.rect())
            # Limpa a camada escura dentro da selecao para revelar o desktop
            # original em resolucao nativa.
            p.setCompositionMode(QPainter.CompositionMode_Clear)
            p.fillRect(rect, Qt.transparent)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)

            p.setPen(QPen(QColor(0, 220, 255), 2, Qt.DashLine))
            p.drawRect(rect.adjusted(0, 0, -1, -1))

            src_rect = self._logical_to_source_rect(rect)
            label = f"{src_rect.width()} × {src_rect.height()}"
            metrics = p.fontMetrics()
            box = metrics.boundingRect(label).adjusted(-8, -5, 8, 5)
            box.moveBottomRight(rect.bottomRight() - QPoint(8, 8))
            p.fillRect(box, QColor(10, 18, 34, 220))
            p.setPen(QColor(255, 255, 255))
            p.drawText(box, Qt.AlignCenter, label)


class EditorCanvas(QWidget):
    def __init__(self, pixmap):
        super().__init__()
        self.base = pixmap
        self.commands = []
        self.undo_stack = []
        self.tool = "arrow"
        self.color = QColor("#ff2d2d")
        self.width = 4
        self.start = None
        self.end = None
        self.drawing = False
        self.free_points = []
        self.setMinimumSize(self.base.size())
        self.resize(self.base.size())
        self.setCursor(Qt.CrossCursor)

    def set_tool(self, tool):
        self.tool = tool
        self.setCursor(Qt.IBeamCursor if tool == "text" else Qt.CrossCursor)

    def set_color(self, color):
        self.color = color

    def set_width(self, width):
        self.width = width

    def undo(self):
        if self.commands:
            self.undo_stack.append(self.commands.pop())
            self.update()

    def redo(self):
        if self.undo_stack:
            self.commands.append(self.undo_stack.pop())
            self.update()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return

        pos = event.position().toPoint()
        if self.tool == "text":
            text, ok = QInputDialog.getText(self, "Texto", "Digite o texto:")
            if ok and text:
                self.commands.append({
                    "tool": "text",
                    "pos": pos,
                    "text": text,
                    "color": QColor(self.color),
                    "width": self.width,
                })
                self.undo_stack.clear()
                self.update()
            return

        self.start = pos
        self.end = pos
        self.drawing = True
        if self.tool == "free":
            self.free_points = [pos]

    def mouseMoveEvent(self, event):
        if not self.drawing:
            return
        self.end = event.position().toPoint()
        if self.tool == "free":
            self.free_points.append(self.end)
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or not self.drawing:
            return

        self.drawing = False
        self.end = event.position().toPoint()

        cmd = {
            "tool": self.tool,
            "start": self.start,
            "end": self.end,
            "color": QColor(self.color),
            "width": self.width,
        }
        if self.tool == "free":
            cmd["points"] = list(self.free_points)

        self.commands.append(cmd)
        self.undo_stack.clear()
        self.free_points = []
        self.update()

    def draw_arrow(self, painter, start, end, pen):
        painter.setPen(pen)
        painter.drawLine(start, end)
        angle = math.atan2(end.y() - start.y(), end.x() - start.x())
        length = 16 + pen.width() * 2
        a1 = angle + math.pi * 0.82
        a2 = angle - math.pi * 0.82
        p1 = QPoint(
            int(end.x() + length * math.cos(a1)),
            int(end.y() + length * math.sin(a1)),
        )
        p2 = QPoint(
            int(end.x() + length * math.cos(a2)),
            int(end.y() + length * math.sin(a2)),
        )
        painter.drawLine(end, p1)
        painter.drawLine(end, p2)

    def draw_command(self, painter, cmd):
        pen = QPen(
            cmd["color"],
            cmd.get("width", 4),
            Qt.SolidLine,
            Qt.RoundCap,
            Qt.RoundJoin,
        )
        painter.setPen(pen)
        tool = cmd["tool"]

        if tool == "arrow":
            self.draw_arrow(painter, cmd["start"], cmd["end"], pen)
        elif tool == "line":
            painter.drawLine(cmd["start"], cmd["end"])
        elif tool == "rect":
            painter.drawRect(QRect(cmd["start"], cmd["end"]).normalized())
        elif tool == "ellipse":
            painter.drawEllipse(QRect(cmd["start"], cmd["end"]).normalized())
        elif tool == "free":
            pts = cmd.get("points", [])
            for i in range(1, len(pts)):
                painter.drawLine(pts[i - 1], pts[i])
        elif tool == "text":
            font = painter.font()
            font.setPointSize(14 + cmd.get("width", 4) * 2)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(cmd["pos"], cmd["text"])

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.base)
        for cmd in self.commands:
            self.draw_command(p, cmd)

        if self.drawing and self.start is not None and self.end is not None:
            preview = {
                "tool": self.tool,
                "start": self.start,
                "end": self.end,
                "color": self.color,
                "width": self.width,
                "points": self.free_points,
            }
            self.draw_command(p, preview)

    def rendered_pixmap(self):
        result = QPixmap(self.base.size())
        result.fill(Qt.transparent)
        p = QPainter(result)
        p.drawPixmap(0, 0, self.base)
        for cmd in self.commands:
            self.draw_command(p, cmd)
        p.end()
        return result


class EditorWindow(QMainWindow):
    def __init__(self, pixmap, controller):
        super().__init__()
        self.controller = controller
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.canvas = EditorCanvas(pixmap)
        self.setCentralWidget(self.canvas)
        self._build_toolbar()
        self.resize(
            min(pixmap.width() + 40, 1400),
            min(pixmap.height() + 100, 900),
        )

    def add_action(self, toolbar, text, shortcut, callback, checkable=False):
        action = QAction(text, self)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.setCheckable(checkable)
        action.triggered.connect(callback)
        toolbar.addAction(action)
        return action

    def _build_toolbar(self):
        tb = QToolBar("Ferramentas")
        tb.setMovable(False)
        self.addToolBar(tb)

        self.tool_actions = []
        tools = [
            ("➜ Seta", "arrow"),
            ("／ Linha", "line"),
            ("□ Retângulo", "rect"),
            ("○ Círculo", "ellipse"),
            ("✎ Livre", "free"),
            ("T Texto", "text"),
        ]
        for label, tool in tools:
            act = self.add_action(
                tb,
                label,
                None,
                lambda checked=False, t=tool: self.select_tool(t),
                True,
            )
            self.tool_actions.append((act, tool))
        self.tool_actions[0][0].setChecked(True)

        tb.addSeparator()
        self.add_action(tb, "🎨 Cor", None, self.choose_color)
        self.add_action(tb, "Espessura", None, self.choose_width)
        tb.addSeparator()
        self.add_action(tb, "↶ Desfazer", "Ctrl+Z", self.canvas.undo)
        self.add_action(tb, "↷ Refazer", "Ctrl+Y", self.canvas.redo)
        tb.addSeparator()
        self.add_action(tb, "Copiar", "Ctrl+C", self.copy_image)
        self.add_action(tb, "Salvar", "Ctrl+S", self.save_image)
        # F6 funciona dentro do editor; Ctrl+Shift+S continua sendo global.
        self.add_action(tb, "Nova captura", "F6", self.new_capture)

    def select_tool(self, tool):
        self.canvas.set_tool(tool)
        for action, name in self.tool_actions:
            action.setChecked(name == tool)

    def choose_color(self):
        c = QColorDialog.getColor(self.canvas.color, self, "Escolha a cor")
        if c.isValid():
            self.canvas.set_color(c)

    def choose_width(self):
        w, ok = QInputDialog.getInt(
            self,
            "Espessura",
            "Espessura da linha:",
            self.canvas.width,
            1,
            20,
        )
        if ok:
            self.canvas.set_width(w)

    def copy_image(self):
        QApplication.clipboard().setPixmap(self.canvas.rendered_pixmap())
        self.statusBar().showMessage(
            "Imagem copiada para a área de transferência.", 2500
        )

    def save_image(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Salvar captura",
            "CapTura.png",
            "PNG (*.png);;JPEG (*.jpg *.jpeg)",
        )
        if path:
            self.canvas.rendered_pixmap().save(path)
            self.statusBar().showMessage(f"Salvo em: {path}", 3000)

    def new_capture(self):
        self.controller.start_capture()

    def replace_capture(self, pixmap):
        old_canvas = self.canvas
        self.canvas = EditorCanvas(pixmap)
        self.setCentralWidget(self.canvas)
        old_canvas.deleteLater()

        # Reconecta ações de desfazer/refazer ao novo canvas recriando toolbar.
        for toolbar in self.findChildren(QToolBar):
            self.removeToolBar(toolbar)
            toolbar.deleteLater()
        self._build_toolbar()
        self.select_tool("arrow")
        self.resize(
            min(pixmap.width() + 40, 1400),
            min(pixmap.height() + 100, 900),
        )
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        # A janela fecha, mas o programa continua residente na bandeja.
        event.accept()
        QTimer.singleShot(0, self.controller.editor_closed)


class AppController:
    def __init__(self, app):
        self.app = app
        self.editor = None
        self.overlays = []
        self.exiting = False

        self.app.setQuitOnLastWindowClosed(False)
        self.tray = self._create_tray()
        self.hotkey = GlobalHotkey(app, self.start_capture)
        hotkey_ok, hotkey_error = self.hotkey.register()

        if self.tray.isSystemTrayAvailable():
            self.tray.show()
            msg = (
                f"Rodando em segundo plano. Pressione {HOTKEY_TEXT} para capturar."
                if hotkey_ok
                else f"Rodando em segundo plano. {hotkey_error}"
            )
            self.tray.showMessage(APP_NAME, msg, QSystemTrayIcon.Information, 5000)
        elif not hotkey_ok:
            QMessageBox.warning(None, APP_NAME, hotkey_error)

        self.app.aboutToQuit.connect(self.cleanup)

        # Primeira captura logo ao iniciar, mantendo o comportamento da versão anterior.
        QTimer.singleShot(350, self.start_capture)

    def _create_tray(self):
        tray = QSystemTrayIcon(self.app)
        icon = self._make_icon()
        self.app.setWindowIcon(icon)
        tray.setIcon(icon)
        tray.setToolTip(f"{APP_NAME} — {HOTKEY_TEXT} para capturar")

        menu = QMenu()
        action_capture = QAction(f"Nova captura ({HOTKEY_TEXT})", menu)
        action_capture.triggered.connect(self.start_capture)
        menu.addAction(action_capture)

        action_show = QAction("Mostrar editor", menu)
        action_show.triggered.connect(self.show_editor)
        menu.addAction(action_show)

        menu.addSeparator()
        action_exit = QAction("Sair do CapTura", menu)
        action_exit.triggered.connect(self.quit_app)
        menu.addAction(action_exit)

        tray.setContextMenu(menu)
        tray.activated.connect(self._tray_activated)
        return tray

    def _make_icon(self):
        return app_icon()

    def _tray_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self.start_capture()

    def show_editor(self):
        if self.editor is not None:
            self.editor.showNormal()
            self.editor.raise_()
            self.editor.activateWindow()

    def start_capture(self):
        if self.exiting:
            return

        # Impede abrir duas sessões de captura ao apertar o atalho repetidamente.
        if any(overlay.isVisible() for overlay in self.overlays):
            return

        if self.editor is not None:
            self.editor.hide()

        QApplication.processEvents()

        # Uma janela independente por monitor. Isso evita compressão/zoom do
        # desktop virtual em configurações com vários monitores e DPIs distintos.
        self.overlays = []
        for screen in QGuiApplication.screens():
            native_rect = _native_rect_for_screen(screen)
            overlay = MonitorCaptureOverlay(
                screen,
                native_rect,
                self.capture_finished,
                self.capture_cancelled,
            )
            self.overlays.append(overlay)
            overlay.show()
            overlay.raise_()

        # Foco em uma delas apenas para permitir ESC; o mouse funciona em todas.
        if self.overlays:
            self.overlays[0].activateWindow()
            self.overlays[0].setFocus()

    def _close_all_overlays(self):
        overlays = list(self.overlays)
        self.overlays = []
        for overlay in overlays:
            overlay.close_silently()
            overlay.deleteLater()

    def capture_finished(self, source_overlay, pixmap):
        self._close_all_overlays()

        if self.editor is None:
            self.editor = EditorWindow(pixmap, self)
        else:
            self.editor.replace_capture(pixmap)

        self.editor.showNormal()
        self.editor.raise_()
        self.editor.activateWindow()

    def capture_cancelled(self):
        self._close_all_overlays()
        if self.editor is not None:
            self.editor.showNormal()
            self.editor.raise_()
            self.editor.activateWindow()

    def editor_closed(self):
        # QMainWindow fechado de fato: descarta a referência. O tray continua vivo.
        if self.editor is not None and not self.editor.isVisible():
            self.editor.deleteLater()
            self.editor = None

    def quit_app(self):
        self.exiting = True
        self.hotkey.unregister()
        self.tray.hide()
        self.app.quit()

    def cleanup(self):
        self.hotkey.unregister()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("CapTura")

    controller = AppController(app)
    # Mantém a referência viva durante todo o event loop.
    app._captura_controller = controller

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
