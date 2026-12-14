"""Página de Ajustes: memoria, Java, pantalla, carpetas y rendimiento."""
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import *
import core
from ui import BlockButton

SIZES = ("854x480", "1280x720", "1600x900", "1920x1080", "2560x1440")

def build(app, panel):
    frame, box = panel("Ajustes"); cfg = app.cfg
    tabs = QTabWidget(); box.addWidget(tabs, 1)

    def tab(title):
        page = QWidget(); col = QVBoxLayout(page); col.setSpacing(10); tabs.addTab(page, title); return col

    def add(col, *widgets):
        for w in widgets:
            if isinstance(w, str): w = QLabel(w, wordWrap=True)
            col.addWidget(w)

    def put(key, value):
        cfg[key] = value; app.save()

    def btn(text, slot):
        b = BlockButton(text, size=12); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(slot); return b

    def check(text, key):
        c = QCheckBox(text); c.setChecked(cfg[key]); c.toggled.connect(lambda v: put(key, v)); return c

    def open_path(path):
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    # Memoria
    col = tab("Memoria"); total = core.total_ram(); best = max(2, min(8, total // 2))
    app.ram = QSlider(Qt.Horizontal, minimum=1, maximum=total); app.ram.setValue(min(cfg["ram"], total))
    info = QLabel(wordWrap=True)
    def show_ram(v):
        warn = "\nDejas muy poca memoria al sistema." if total - v < 2 else ""
        info.setText(f"Memoria para el juego: {v} GB de {total} GB{warn}")
    show_ram(app.ram.value()); app.ram.valueChanged.connect(show_ram); app.ram.valueChanged.connect(lambda v: put("ram", v))
    add(col, info, app.ram, btn(f"Usar recomendado ({best} GB)", lambda: app.ram.setValue(best))); col.addStretch()

    # Java
    col = tab("Java")
    java = QLineEdit(cfg["java"], placeholderText="Automático (recomendado)")
    def set_java(path):
        java.setText(path); put("java", path.strip())
    java.editingFinished.connect(lambda: put("java", java.text().strip()))
    def browse():
        path, _ = QFileDialog.getOpenFileName(app, "Elegir ejecutable de Java")
        if path: set_java(path)
    def test():
        path = java.text().strip() or "java"
        app.run(lambda: core.java_version(path), app.status.setText, "Probando Java…")
    add(col, "Ejecutable de Java para jugar", java, btn("Examinar", browse), btn("Probar", test),
        btn("Volver a automático", lambda: set_java("")),
        "En automático se usa la versión de Java que cada Minecraft necesita."); col.addStretch()

    # Pantalla
    col = tab("Pantalla")
    size = QComboBox(); size.setEditable(True); size.addItems(SIZES)
    size.setCurrentText(f"{cfg['width']}x{cfg['height']}")
    def set_size():
        try:
            w, h = (int(n) for n in size.currentText().lower().split("x"))
            if not (640 <= w <= 7680 and 480 <= h <= 4320): raise ValueError
        except ValueError:
            app.status.setText("Resolución no válida. Usa ancho x alto, por ejemplo 1280x720.")
            size.setCurrentText(f"{cfg['width']}x{cfg['height']}"); return
        cfg["width"], cfg["height"] = w, h; app.save()
    size.activated.connect(lambda _: set_size()); size.lineEdit().editingFinished.connect(set_size)
    add(col, "Resolución de la ventana del juego", size, check("Pantalla completa", "fullscreen")); col.addStretch()

    # Carpetas
    col = tab("Carpetas")
    path = QLabel(str(core.GAME_DIR), wordWrap=True); path.setTextInteractionFlags(Qt.TextSelectableByMouse)
    def set_dir(folder):
        if app.busy:
            app.status.setText("Espera a que termine la tarea actual."); return
        try: core.set_game_dir(folder)
        except OSError:
            app.status.setText("No se puede usar esa carpeta."); return
        put("game_dir", folder); path.setText(str(core.GAME_DIR)); app.refresh()
    def change():
        folder = QFileDialog.getExistingDirectory(app, "Carpeta del juego", str(core.GAME_DIR))
        if folder: set_dir(folder)
    add(col, "Carpeta del juego", path, btn("Abrir carpeta", lambda: open_path(core.GAME_DIR)),
        btn("Cambiar", change), btn("Restaurar la original", lambda: set_dir("")),
        btn("Abrir carpeta de mods", lambda: open_path(core.GAME_DIR / "mods")),
        "Al cambiar de carpeta no se mueven los mundos ni las versiones ya instaladas."); col.addStretch()

    # Rendimiento
    col = tab("Rendimiento")
    profile = QComboBox(); profile.addItems(list(core.PROFILES)); profile.setCurrentText(cfg["profile"])
    profile.currentTextChanged.connect(lambda v: put("profile", v))
    extra = QLineEdit(cfg["jvm_extra"], placeholderText="-Dclave=valor")
    extra.editingFinished.connect(lambda: put("jvm_extra", extra.text().strip()))
    add(col, "Perfil de memoria de Java", profile, "Argumentos adicionales de Java", extra,
        check("Minimizar el launcher al jugar", "minimize"),
        check("Animar el fondo del launcher", "animations")); col.addStretch()
    return frame
