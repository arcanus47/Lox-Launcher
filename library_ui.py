"""Páginas de Mundos, Instancias y Consola."""
import time
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import *
import core
import content
import library
from content import ContentError
from content_ui import OnShow, ask, block, busy, grid, open_folder, profile_label, tidy

def megas(n):
    return f"{n / 1024**3:.1f} GB" if n >= 1024**3 else f"{n / 1024**2:.1f} MB"

def attempt(app, action, fail="No se pudo completar. ¿Está abierto el juego?"):
    """Ejecuta una acción rápida de archivos mostrando los errores en la barra de estado."""
    try: action(); return True
    except ContentError as error: app.status.setText(str(error))
    except (OSError, ValueError): app.status.setText(fail)
    return False

def chosen(app, lst, text):
    item = lst.currentItem(); data = item and item.data(Qt.UserRole)
    if not data: app.status.setText(text)
    return data

def fill(lst, rows, empty, keep=None):
    """rows: [(texto, datos)]; keep es la clave del elemento que debe seguir seleccionado."""
    lst.clear()
    for text, data in rows:
        item = QListWidgetItem(text); item.setData(Qt.UserRole, data); lst.addItem(item)
        if keep is not None and data.get("key") == keep: lst.setCurrentItem(item)
    if not rows: lst.addItem(QListWidgetItem(empty))


# ---------- Mundos ----------
def build_worlds(app, panel):
    frame, box = panel("Mundos"); frame.setProperty("wide", True)
    box.addWidget(profile_label(app))
    page = OnShow(lambda: refresh()); col = QVBoxLayout(page); col.setContentsMargins(0, 0, 0, 0); col.setSpacing(8)
    box.addWidget(page, 1)
    lst = tidy(QListWidget()); col.addWidget(lst, 1)
    shown = {"token": 0}

    def refresh():
        shown["token"] += 1; token = shown["token"]; root = app.context()[0]
        lst.clear(); lst.addItem("Cargando mundos…")
        def done(worlds):
            if token != shown["token"]: return
            rows = []
            for w in worlds:
                info = [w["mode"], w["version"], megas(w["size"]), time.strftime("%d/%m/%Y %H:%M", time.localtime(w["played"]))]
                rows.append((f"{w['name']}\n{'  ·  '.join(x for x in info if x)}\nCarpeta: {w['folder']}", w))
            fill(lst, rows, "Este perfil aún no tiene mundos. Crea uno en el juego o importa un .zip.")
        # Medir el tamaño de mundos grandes tarda, así que se hace en segundo plano sin tocar la barra de estado.
        app.background(lambda: library.list_worlds(root), done)
    app.listeners.append(lambda: page.isVisible() and refresh())

    def world():
        return None if busy(app) else chosen(app, lst, "Elige primero un mundo de la lista.")

    def rename():
        w = world()
        if not w: return
        name, ok = QInputDialog.getText(app, "Renombrar mundo", "Nuevo nombre:", text=w["name"])
        if ok and name.strip() and attempt(app, lambda: library.rename_world(w["path"], name)):
            refresh(); app.status.setText("Mundo renombrado.")

    def heavy(work, message, after):
        app.run(work, lambda result: (refresh(), app.status.setText(after(result))), message, True)

    def duplicate():
        w = world()
        if w: heavy(lambda: library.duplicate_world(w["path"]), f"Duplicando {w['name']}…", lambda _: "Mundo duplicado.")

    def backup():
        w = world()
        if w: heavy(lambda: library.backup_world(w["path"]), f"Creando copia de {w['name']}…", lambda p: f"Copia guardada en {p}")

    def import_zip():
        if busy(app): return
        path, _ = QFileDialog.getOpenFileName(app, "Importar mundo", "", "Mundos comprimidos (*.zip)")
        if path:
            root = app.context()[0]
            heavy(lambda: library.import_world(path, root), "Importando mundo…", lambda p: f"Mundo «{p.name}» importado.")

    def delete():
        w = world()
        if not w or not ask(app, f"¿Eliminar el mundo «{w['name']}»? No se puede deshacer."): return
        if attempt(app, lambda: library.delete_world(w["path"])): refresh(); app.status.setText("Mundo eliminado.")

    col.addLayout(grid(block("Renombrar", rename), block("Duplicar", duplicate), block("Copia de seguridad", backup),
                       block("Importar .zip", import_zip),
                       block("Abrir saves", lambda: attempt(app, lambda: open_folder(app.context()[0] / "saves"))),
                       block("Eliminar", delete, "#8A2E3A")))
    return frame


# ---------- Instancias ----------
class InstanceDialog(QDialog):
    def __init__(self, app, pack=None):
        super().__init__(app); self.app = app
        self.setWindowTitle("Editar instancia" if pack else "Nueva instancia"); self.setMinimumWidth(440)
        col = QVBoxLayout(self); col.setContentsMargins(20, 18, 20, 18); col.setSpacing(8)
        self.name = QLineEdit(pack["name"] if pack else "", placeholderText="Mi instancia"); self.name.setMaxLength(50)
        self.version = QComboBox(); self.version.setEditable(True)
        self.snap = QCheckBox("Mostrar snapshots"); self.snap.toggled.connect(self.fill)
        self.loader = QComboBox(); self.loader.addItems(library.KINDS)
        self.ram = QComboBox(); self.ram.addItem("La de Ajustes", 0)
        for gb in range(1, core.total_ram() + 1): self.ram.addItem(f"{gb} GB", gb)
        self.fill()
        if pack:
            self.version.setCurrentText(pack.get("minecraft", ""))
            self.loader.setCurrentText(pack.get("loader") or "Vanilla")
            self.ram.setCurrentIndex(max(self.ram.findData(int(pack.get("ram") or 0)), 0))
        for label, widget in (("Nombre", self.name), ("Versión de Minecraft", self.version), (None, self.snap),
                              ("Cargador", self.loader), ("Memoria", self.ram)):
            if label: col.addWidget(QLabel(label))
            col.addWidget(widget)
        if pack and not pack.get("custom"):
            for w in (self.version, self.snap, self.loader): w.setEnabled(False)
            col.addWidget(QLabel("La versión de un modpack la define el propio modpack.", wordWrap=True))
        elif pack:
            col.addWidget(QLabel("Al cambiar de versión o cargador, algunos mods y mundos pueden dejar de funcionar. "
                                 "Haz antes una copia.", wordWrap=True))
        buttons = QHBoxLayout(); buttons.addStretch()
        buttons.addWidget(block("Cancelar", self.reject)); buttons.addWidget(block("Guardar" if pack else "Crear", self.check, "#009E52"))
        col.addLayout(buttons)

    def fill(self):
        current = self.version.currentText()
        self.version.clear()
        self.version.addItems([v["id"] for v in self.app.releases
                               if v["type"] == "release" or (self.snap.isChecked() and v["type"] == "snapshot")])
        if current: self.version.setCurrentText(current)

    def check(self):
        if not self.name.text().strip(): self.name.setFocus(); return
        if not self.version.currentText().strip(): self.version.setFocus(); return
        self.accept()

    def values(self):
        return (self.name.text().strip(), self.version.currentText().strip(), self.loader.currentText(), self.ram.currentData())


def build_instances(app, panel):
    frame, box = panel("Instancias"); frame.setProperty("wide", True)
    box.addWidget(QLabel("Cada instancia tiene su propia versión, mods, configuración y mundos.", wordWrap=True))
    page = OnShow(lambda: refresh()); col = QVBoxLayout(page); col.setContentsMargins(0, 0, 0, 0); col.setSpacing(8)
    box.addWidget(page, 1)
    lst = tidy(QListWidget()); col.addWidget(lst, 1)

    def refresh(select=None):
        item = lst.currentItem(); data = item and item.data(Qt.UserRole)
        active = app.profile.currentData()
        rows = []
        for p in content.list_instances():
            title = p["name"] + ("  (activa)" if p["id"] == active else "")
            info = [f"Minecraft {p.get('minecraft', '?')}", p.get("loader") or "Vanilla",
                    f"{p['ram']} GB" if p.get("ram") else "", "Instancia" if p.get("custom") else "Modpack"]
            rows.append((f"{title}\n{'  ·  '.join(x for x in info if x)}", {**p, "key": p["id"]}))
        fill(lst, rows, "Aún no tienes instancias. Pulsa «Crear» para hacer la primera.",
             select or (data.get("key") if data else None))
    app.listeners.append(lambda: page.isVisible() and refresh())

    def pick():
        return chosen(app, lst, "Elige primero una instancia de la lista.")

    def saved(inst_id, text):
        app.refresh(select=inst_id); refresh(inst_id); app.status.setText(text)

    def create():
        if busy(app): return
        dialog = InstanceDialog(app)
        if not dialog.exec(): return
        values = dialog.values(); cb = app.callbacks()
        app.run(lambda: library.create_instance(*values, callback=cb),
                lambda i: saved(i, "Instancia creada. Ya puedes jugar."), f"Creando {values[0]}…", True)

    def edit():
        pack = pick()
        if busy(app) or not pack: return
        dialog = InstanceDialog(app, pack)
        if not dialog.exec(): return
        values = dialog.values(); cb = app.callbacks()
        app.run(lambda: library.update_instance(pack["id"], *values, callback=cb),
                lambda i: saved(i, "Cambios guardados."), f"Guardando {values[0]}…", True)

    def duplicate():
        pack = pick()
        if busy(app) or not pack: return
        app.run(lambda: library.duplicate_instance(pack["id"]),
                lambda i: (app.refresh(), refresh(i), app.status.setText("Instancia duplicada.")),
                f"Duplicando {pack['name']}…", True)

    def delete():
        pack = pick()
        if busy(app) or not pack: return
        if not ask(app, f"¿Eliminar «{pack['name']}»? Se borrarán sus mods, configuración y mundos."): return
        if attempt(app, lambda: content.delete_instance(pack["id"]), "No se pudo eliminar."):
            app.refresh(); refresh(); app.status.setText("Instancia eliminada.")

    def use():
        pack = pick()
        if not busy(app) and pack:
            app.select_profile(pack["id"]); refresh(); app.status.setText(f"«{pack['name']}» es ahora el perfil activo.")

    def folder():
        pack = pick()
        if pack: attempt(app, lambda: open_folder(pack["dir"]))

    lst.itemDoubleClicked.connect(lambda _: use())
    col.addLayout(grid(block("Crear", create, "#009E52"), block("Editar", edit), block("Duplicar", duplicate),
                       block("Usar", use), block("Abrir carpeta", folder), block("Eliminar", delete, "#8A2E3A")))
    return frame


# ---------- Consola ----------
COLORS = {"error": "#FF7B8A", "warn": "#FFD166", "info": "#E6DEF2"}

def log_view():
    view = QPlainTextEdit(objectName="console", readOnly=True); view.setMaximumBlockCount(5000)
    view.setLineWrapMode(QPlainTextEdit.NoWrap)
    return view

def write(view, text, color=COLORS["info"]):
    """Añade una línea de color sin mover la vista si la persona está leyendo más arriba."""
    bar = view.verticalScrollBar(); bottom = bar.value() >= bar.maximum() - 2; keep = bar.value()
    style = QTextCharFormat(); style.setForeground(QColor(color))
    cursor = QTextCursor(view.document()); cursor.movePosition(QTextCursor.End)
    if not view.document().isEmpty(): cursor.insertBlock()
    cursor.insertText(text, style)
    bar.setValue(bar.maximum() if bottom else keep)


class Console(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app; self.tail = None; self.lines = []; self.level = "info"
        col = QVBoxLayout(self); col.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget(); col.addWidget(self.tabs)

        page = QWidget(); box = QVBoxLayout(page); box.setContentsMargins(0, 10, 0, 0); box.setSpacing(8)
        row = QHBoxLayout()
        self.source = QComboBox(); self.source.currentIndexChanged.connect(lambda _: self.open())
        self.only = QComboBox(); self.only.addItems(["Todo", "Avisos y errores", "Solo errores"])
        self.only.currentIndexChanged.connect(lambda _: self.redraw())
        self.query = QLineEdit(placeholderText="Filtrar texto…"); self.query.textChanged.connect(lambda _: self.redraw())
        row.addWidget(self.source, 2); row.addWidget(self.only, 1); row.addWidget(self.query, 1); box.addLayout(row)
        self.count = QLabel(); box.addWidget(self.count)
        self.view = log_view(); box.addWidget(self.view, 1)
        box.addLayout(grid(block("Copiar", self.copy), block("Guardar como", self.save),
                           block("Limpiar vista", self.clear), block("Abrir carpeta", self.folder), cols=4))
        self.tabs.addTab(page, "Registro del juego")

        self.activity = log_view(); self.tabs.addTab(self.activity, "Actividad del launcher")

        timer = QTimer(self); timer.timeout.connect(self.poll); timer.start(700)
        app.listeners.append(self.reload)

    def showEvent(self, event):
        super().showEvent(event); self.reload()

    def note(self, text, error=False):
        write(self.activity, f"[{time.strftime('%H:%M:%S')}] {text}", COLORS["error" if error else "info"])

    def reload(self):
        """Actualiza la lista de registros del perfil activo sin perder la elección."""
        current = self.source.currentText()
        self.source.blockSignals(True); self.source.clear()
        for label, path in library.log_sources(self.app.context()[0]): self.source.addItem(label, str(path))
        self.source.setCurrentIndex(max(self.source.findText(current), 0)); self.source.blockSignals(False)
        if not self.tail or str(self.tail.path) != self.source.currentData(): self.open()

    def show_game(self):
        self.reload(); self.tabs.setCurrentIndex(0); self.source.setCurrentIndex(0)
        self.only.setCurrentIndex(0); self.query.clear(); self.open()

    def open(self):
        self.tail = library.Tail(self.source.currentData()); self.clear(); self.poll()

    def poll(self):
        if not self.tail or not self.isVisible(): return
        reset, new = self.tail.read()
        if not self.app.busy: new += self.tail.flush()
        if reset: self.clear()
        for text in new:
            self.level = library.line_level(text, self.level)
            self.lines.append((self.level, text))
            if self.wanted(self.level, text): write(self.view, text, COLORS[self.level])
        del self.lines[:-5000]
        if new or reset: self.summary()

    def wanted(self, level, text):
        allowed = (("error", "warn", "info"), ("error", "warn"), ("error",))[self.only.currentIndex()]
        return level in allowed and self.query.text().lower() in text.lower()

    def redraw(self):
        self.view.clear()
        for level, text in self.lines:
            if self.wanted(level, text): write(self.view, text, COLORS[level])
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())

    def summary(self):
        if not self.lines:
            self.count.setText("Sin registros todavía. Aparecerán aquí cuando juegues."); return
        errors = sum(l == "error" for l, _ in self.lines); warns = sum(l == "warn" for l, _ in self.lines)
        self.count.setText(f"{len(self.lines)} líneas  ·  {errors} de error  ·  {warns} de aviso")

    def clear(self):
        self.lines = []; self.level = "info"; self.view.clear(); self.summary()

    def copy(self):
        text = self.view.textCursor().selectedText().replace(" ", "\n") or self.view.toPlainText()
        QApplication.clipboard().setText(text); self.app.status.setText("Registro copiado." if text else "No hay nada que copiar.")

    def save(self):
        view = self.tabs.currentIndex() == 0 and self.view or self.activity
        path, _ = QFileDialog.getSaveFileName(self.app, "Guardar registro", "lox_registro.txt", "Texto (*.txt)")
        if not path: return
        try:
            with open(path, "w", encoding="utf-8") as f: f.write(view.toPlainText())
        except OSError: self.app.status.setText("No se pudo guardar el archivo."); return
        self.app.status.setText("Registro guardado.")

    def folder(self):
        if self.tail: attempt(self.app, lambda: open_folder(self.tail.path.parent))


def build_console(app, panel):
    frame, box = panel("Consola"); frame.setProperty("full", True)
    box.addWidget(profile_label(app))
    app.console = Console(app); box.addWidget(app.console, 1)
    return frame
