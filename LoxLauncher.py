import math, random, sys, threading
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QObject, Signal, QRectF, QUrl
from PySide6.QtGui import *
from PySide6.QtWidgets import *
import content
import content_ui
import core
import library_ui
import settings
from ui import QSS, BlockButton, BlockBar, Wordmark, TEXT

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ASSETS = BASE_DIR / "assets"
class Signals(QObject):
    status = Signal(str); progress = Signal(int); maximum = Signal(int)
    done = Signal(object, object)  # función al terminar, resultado o error

class Scene(QWidget):
    """Fondo con paralaje y partículas de amatista."""
    def __init__(self):
        super().__init__()
        self.bg = QPixmap(str(ASSETS / "img/fondo.png")); self.scaled = QPixmap()
        self.off = [0.0, 0.0]
        self.dots = [[random.random(), random.random(), random.uniform(.0008, .003), random.randint(2, 5)] for _ in range(45)]
        timer = QTimer(self); timer.timeout.connect(self.tick); timer.start(33)

    def tick(self):
        if not self.isVisible() or self.window().isMinimized(): return
        if not getattr(self, "cfg", {}).get("animations", True): return
        p = self.mapFromGlobal(QCursor.pos())
        for i, (pos, size) in enumerate(((p.x(), self.width()), (p.y(), self.height()))):
            target = max(-1, min(1, pos / max(size, 1) * 2 - 1)) * -12
            self.off[i] += (target - self.off[i]) * .08
        for d in self.dots:
            d[1] = (d[1] - d[2]) % 1
        self.update()

    def resizeEvent(self, e):
        self.scaled = self.bg.scaled(self.width() + 30, self.height() + 30, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)

    def paintEvent(self, e):
        q = QPainter(self)
        q.drawPixmap(int((self.width() - self.scaled.width()) / 2 + self.off[0]),
                     int((self.height() - self.scaled.height()) / 2 + self.off[1]), self.scaled)
        shade = QLinearGradient(0, 0, 0, self.height())
        for stop, alpha in ((0, 210), (.3, 20), (.65, 40), (1, 230)):
            shade.setColorAt(stop, QColor(12, 8, 18, alpha))
        q.fillRect(self.rect(), shade)
        for x, y, speed, s in self.dots:
            q.fillRect(QRectF(x * self.width() + math.sin(y * 12) * 14, y * self.height(), s, s),
                       QColor(196, 150, 255, int(190 * math.sin(y * math.pi))))

def panel(title):
    frame = QFrame(objectName="panel"); box = QVBoxLayout(frame)
    box.setContentsMargins(24, 20, 24, 20); box.setSpacing(12)
    box.addWidget(QLabel(title, objectName="title"))
    return frame, box

class StatusLabel(QLabel):
    """Barra de estado que además avisa de cada mensaje, para la Consola."""
    changed = Signal(str)

    def setText(self, text):
        super().setText(text); self.changed.emit(text)

def button(text, slot, name=""):
    b = QPushButton(text, objectName=name) if name else BlockButton(text)
    b.setCursor(Qt.PointingHandCursor); b.clicked.connect(slot)
    return b

class Launcher(Scene):
    def __init__(self):
        super().__init__()
        self.cfg = core.load_config(); self.busy = False; self.releases = []
        self.listeners = []; self.nav = []; self.index = {}  # listeners: avisan a las páginas cuando cambia el perfil
        self.sig = Signals()
        self.setWindowTitle("Lox Launcher"); self.setMinimumSize(1040, 700)
        # PNG works consistently as the Qt window icon on all three platforms.
        # Native ICO/ICNS application icons are embedded by PyInstaller at build time.
        self.setWindowIcon(QIcon(str(BASE_DIR / "lox_launcher_icon.png")))
        root = QVBoxLayout(self); root.setContentsMargins(24, 14, 24, 20)

        nav = QHBoxLayout(); logo = QLabel()
        logo.setPixmap(QPixmap(str(ASSETS / "img/logo.png")).scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        nav.addWidget(logo); nav.addStretch()
        self.pages = QStackedWidget(); group = QButtonGroup(self)
        for i, (name, page) in enumerate((("Inicio", self.home()), ("Novedades", self.news()),
                ("Instancias", library_ui.build_instances(self, panel)), ("Instalar", self.installer()),
                ("Mods", content_ui.build_mods(self, panel)), ("Modpacks", content_ui.build_modpacks(self, panel)),
                ("Mundos", library_ui.build_worlds(self, panel)), ("Recursos", content_ui.build_resources(self, panel)),
                ("Consola", library_ui.build_console(self, panel)), ("Ajustes", self.settings()),
                ("Acerca de", self.about()))):
            b = button(name, lambda _, i=i: self.pages.setCurrentIndex(i), "nav")
            b.setCheckable(True); b.setChecked(i == 0); group.addButton(b); nav.addWidget(b)
            self.nav.append(b); self.index[name] = i
            if i:
                holder = QWidget(); line = QHBoxLayout(holder); line.setContentsMargins(0, 12, 0, 12)
                if page.property("full"): line.addWidget(page)  # la consola usa todo el ancho
                else:
                    page.setFixedWidth(760 if page.property("wide") else 580); line.addWidget(page); line.addStretch()
                page = holder
            self.pages.addWidget(page)
        root.addLayout(nav); root.addWidget(self.pages, 1)

        dock = QFrame(objectName="panel"); col = QVBoxLayout(dock); col.setContentsMargins(18, 12, 18, 14)
        self.status = StatusLabel("Listo para jugar."); self.status.setWordWrap(True)
        self.status.changed.connect(self.console.note); self.console.note("Lox Launcher iniciado.")
        self.bar = BlockBar(); self.bar.setFixedHeight(10); self.bar.hide()
        col.addWidget(self.status); col.addWidget(self.bar)
        row = QHBoxLayout(); row.setSpacing(14); col.addLayout(row)
        self.name = QLineEdit(self.cfg["usuario"], placeholderText="Nombre de jugador"); self.name.setMaxLength(16)
        self.name.returnPressed.connect(self.play)
        self.versions = QComboBox(); self.versions.setMinimumWidth(200)
        self.profile = QComboBox(); self.profile.setMinimumWidth(200); self.profile.setToolTip("Perfil: juego normal o un modpack")
        self.profile.currentIndexChanged.connect(lambda _: self.apply_profile())
        self.play_btn = BlockButton("JUGAR", "#009E52", 34, hero=True)
        self.play_btn.setCursor(Qt.PointingHandCursor); self.play_btn.clicked.connect(self.play)
        row.addWidget(self.name, 1); row.addWidget(self.versions, 1); row.addWidget(self.profile, 1); row.addWidget(self.play_btn)
        dock.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum); root.addWidget(dock)

        self.sig.status.connect(self.status.setText)
        self.sig.maximum.connect(self.bar.setMaximum); self.sig.progress.connect(self.bar.setValue)
        self.sig.done.connect(lambda fn, result: fn(result))
        self.refresh()
        self.run(core.available, self.loaded, "Consultando versiones…")

    # ---------- páginas ----------
    def home(self):
        w = QWidget(); box = QVBoxLayout(w); box.addStretch(); box.addWidget(Wordmark())
        self.hello = QLabel(f"Hola, {self.cfg['usuario']}" if self.cfg["usuario"] else "Tu aventura empieza aquí", objectName="title")
        box.addWidget(self.hello); box.addSpacing(16)
        return w

    def installer(self):
        f, box = panel("Instalar")
        self.kind = QButtonGroup(self); row = QGridLayout()
        for kind, color in (("Vanilla", "#2F7D3C"), ("Forge", "#8A4A24"), ("NeoForge", "#A8601C"), ("Fabric", "#4B3670"), ("Quilt", "#7A2F73")):
            b = BlockButton(kind, color); b.setCheckable(True); b.setChecked(kind == "Vanilla")
            b.setProperty("kind", kind); b.setCursor(Qt.PointingHandCursor); self.kind.addButton(b); n = len(self.kind.buttons()) - 1; row.addWidget(b, n // 3, n % 3)
        self.target = QComboBox(); self.target.setEditable(True)
        self.snap = QCheckBox("Mostrar snapshots"); self.snap.toggled.connect(self.fill)
        self.install_btn = button("Instalar", self.install)
        box.addLayout(row)
        for w in (QLabel("Versión de Minecraft"), self.target, self.snap, self.install_btn): box.addWidget(w)
        box.addStretch(); return f

    def news(self):
        f, box = panel("Últimos lanzamientos"); self.feed = QListWidget()
        self.feed.addItem("Cargando…"); box.addWidget(self.feed); return f

    def settings(self):
        return settings.build(self, panel)

    def about(self):
        f, box = panel("Acerca de")
        for text in (f"Lox Launcher {core.VERSION}", "Creador: Cheremi Checo “arcanus47”",
                     "Colaborador: Anderson Guzman Abreu", "Licencia MIT",
                     "No es un producto oficial de Minecraft ni está afiliado a Mojang o Microsoft."):
            box.addWidget(QLabel(text, wordWrap=True))
        box.addStretch(); return f

    # ---------- acciones ----------
    def run(self, work, then, message, locks=False):
        """Ejecuta trabajo pesado en un hilo para que la ventana no se congele."""
        if locks:
            self.lock(True); self.bar.setValue(0); self.bar.show()
        self.status.setText(message)
        def job():
            try: result = work()
            except Exception as error: result = error
            self.sig.done.emit(finish, result)
        def finish(result):
            if locks:
                self.lock(False); self.bar.hide()
            if isinstance(result, Exception):
                self.console.note(f"Error: {type(result).__name__}: {result}", True)
                self.status.setText(str(result) if isinstance(result, content.ContentError)
                                    else "No se pudo completar. Revisa tu conexión e inténtalo de nuevo.")
                if locks: QMessageBox.warning(self, "Lox Launcher", str(result))
            else:
                then(result)
        threading.Thread(target=job, daemon=True).start()

    def background(self, work, then):
        """Como run, pero para consultas rápidas: no cambia la barra de estado ni bloquea botones."""
        def job():
            try: result = work()
            except Exception as error: result = error
            self.sig.done.emit(finish, result)
        def finish(result):
            if isinstance(result, Exception): self.console.note(f"Error: {result}", True)
            then([] if isinstance(result, Exception) else result)
        threading.Thread(target=job, daemon=True).start()

    def lock(self, value):
        self.busy = value; self.install_btn.setEnabled(not value)
        self.play_btn.setEnabled(not value and self.versions.count() > 0)

    def refresh(self, select=None):
        ids = core.installed()
        self.versions.clear(); self.versions.addItems(ids)
        if self.cfg["version"] in ids: self.versions.setCurrentText(self.cfg["version"])
        elif ids: self.versions.setCurrentIndex(0)  # con placeholder, Qt no selecciona nada por sí solo
        self.versions.setPlaceholderText("Instala una versión primero")
        self.play_btn.setEnabled(bool(ids) and not self.busy)
        self.fill_profiles(select)

    # ---------- perfiles (juego normal o modpack) ----------
    def fill_profiles(self, select=None):
        wanted = self.cfg["instance"] if select is None else select
        self.profile.blockSignals(True); self.profile.clear(); self.profile.addItem("Juego normal", "")
        for pack in content.list_instances():
            self.profile.addItem(f"{'Instancia' if pack.get('custom') else 'Modpack'}: {pack['name']}", pack["id"])
        self.profile.setCurrentIndex(max(self.profile.findData(wanted), 0)); self.profile.blockSignals(False)
        self.apply_profile()

    def instance(self):
        pack_id = self.profile.currentData()
        return next((p for p in content.list_instances() if p["id"] == pack_id), None) if pack_id else None

    def apply_profile(self):
        pack = self.instance(); self.cfg["instance"] = pack["id"] if pack else ""
        if pack: self.versions.setCurrentText(pack.get("version", ""))
        elif self.cfg["version"] in core.installed(): self.versions.setCurrentText(self.cfg["version"])
        self.versions.setEnabled(not pack)  # una instancia o modpack siempre usa su propia versión
        for notify in self.listeners: notify()
        try: core.save_config(self.cfg)
        except OSError: pass

    def select_profile(self, pack_id):
        self.profile.setCurrentIndex(max(self.profile.findData(pack_id), 0))

    def context(self):
        """(carpeta de datos, versión de Minecraft, cargador) del perfil elegido."""
        pack = self.instance()
        if pack: return pack["dir"], pack.get("minecraft", ""), pack.get("loader", "").lower()
        version = self.versions.currentText()
        return (core.GAME_DIR, *(content.version_info(version) if version else ("", "")))

    def describe(self):
        pack = self.instance(); _, mc, loader = self.context()
        extra = " · ".join(x for x in (content.LOADER_NAMES.get(loader, ""), mc) if x)
        title = f"{'Instancia' if pack.get('custom') else 'Modpack'} {pack['name']}" if pack else "Juego normal"
        return f"Perfil activo: {title}" + (f"  ({extra})" if extra else "")

    def callbacks(self):
        return {"setStatus": self.sig.status.emit, "setProgress": self.sig.progress.emit, "setMax": self.sig.maximum.emit}

    def go(self, name):
        self.pages.setCurrentIndex(self.index[name]); self.nav[self.index[name]].setChecked(True)

    def loaded(self, releases):
        self.releases = releases; self.fill(); self.feed.clear()
        for v in [v for v in releases if v["type"] == "release"][:12]:
            self.feed.addItem(f"Minecraft {v['id']}  ({v['releaseTime']:%d/%m/%Y})")
        self.status.setText("Listo para jugar.")

    def fill(self):
        self.target.clear()
        self.target.addItems([v["id"] for v in self.releases if v["type"] == "release" or (self.snap.isChecked() and v["type"] == "snapshot")])

    def save(self):
        self.cfg.update(usuario=self.name.text().strip(), ram=self.ram.value())
        if not self.instance(): self.cfg["version"] = self.versions.currentText() or self.cfg["version"]
        try: core.save_config(self.cfg)
        except OSError: self.status.setText("No se pudieron guardar los ajustes.")

    def install(self):
        version, kind = self.target.currentText().strip(), self.kind.checkedButton().property("kind")
        if self.busy or not version: return
        callback = self.callbacks()
        def ready(installed_id):
            self.cfg["version"] = installed_id if isinstance(installed_id, str) else self.cfg["version"]
            self.refresh(); self.status.setText(f"{kind} {version} instalado. Ya puedes jugar.")
        self.run(lambda: core.install(kind, version, callback), ready, f"Instalando {kind} {version}…", True)

    def play(self):
        pack = self.instance(); name = self.name.text().strip()
        version = pack.get("version", "") if pack else self.versions.currentText()
        if self.busy or not version: return
        if pack and version not in core.installed():
            self.status.setText("Falta la versión de este perfil. Edítalo en Instancias y guarda para reinstalarla."); return
        if not core.valid_name(name):
            self.status.setText("El nombre debe tener de 3 a 16 letras, números o guion bajo."); self.name.setFocus(); return
        self.save(); self.hello.setText(f"Hola, {name}")
        def closed(code):
            self.showNormal()
            if code == 0: self.status.setText("Listo para jugar.")
            else:
                self.status.setText(f"El juego se cerró con un error (código {code}). Revisa la Consola.")
                self.go("Consola"); self.console.show_game()
        cfg = dict(self.cfg)
        if pack and pack.get("ram"): cfg["ram"] = int(pack["ram"])
        self.run(lambda: core.launch(version, name, cfg, pack["dir"] if pack else None), closed, f"Jugando {version}…", True)
        QTimer.singleShot(2500, lambda: self.busy and self.cfg["minimize"] and self.showMinimized())

    def closeEvent(self, event):
        if self.busy and QMessageBox.question(self, "Lox Launcher", "Hay una tarea en curso. ¿Salir de todos modos?") != QMessageBox.Yes:
            event.ignore(); return
        self.save(); event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    for path in (ASSETS / "fonts").glob("*.ttf"): QFontDatabase.addApplicationFont(str(path))
    font = QFont(TEXT); font.setPixelSize(11); app.setFont(font)
    app.setStyle("Fusion"); app.setStyleSheet(QSS)
    window = Launcher(); window.resize(1180, 760); window.show()
    sys.exit(app.exec())
