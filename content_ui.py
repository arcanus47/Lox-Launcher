"""Páginas de Mods, Modpacks y Recursos."""
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import *
import content
from content import ContentError
from ui import BlockButton

GREY = QColor("#948DA0")
KIND_TEXT = {  # tipo -> (archivo a añadir, filtro del diálogo, nota)
    "mod": ("Añadir mod", "Mods (*.jar)", ""),
    "shader": ("Añadir shader", "Shaders (*.zip)",
               "Los shaders necesitan Iris (Fabric/Quilt) u OptiFine. Puedes instalar Iris desde Mods."),
    "resourcepack": ("Añadir pack", "Resource packs (*.zip)", "Actívalos dentro del juego, en Opciones > Paquetes de recursos."),
    "datapack": ("Añadir paquete", "Paquetes de datos (*.zip)", "Los paquetes de datos pertenecen a un mundo: elige uno."),
}

def block(text, slot, color="#4B3670"):
    b = BlockButton(text, color, 12); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _=False: slot()); return b

def grid(*buttons, cols=3):
    g = QGridLayout(); g.setSpacing(8)
    for n, b in enumerate(buttons): g.addWidget(b, n // cols, n % cols)
    return g

def short(n):
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.0f}k" if n >= 1e3 else str(n)

def open_folder(path):
    path.mkdir(parents=True, exist_ok=True)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

def busy(app):
    if app.busy: app.status.setText("Espera a que termine la tarea actual.")
    return app.busy

def profile_label(app):
    label = QLabel(wordWrap=True); app.listeners.append(lambda: label.setText(app.describe())); return label

def tidy(lst):
    """Lista sin barra horizontal: el texto largo se recorta con «…»."""
    lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); lst.setTextElideMode(Qt.ElideRight); return lst

def ask(parent, text):
    return QMessageBox.question(parent, "Lox Launcher", text) == QMessageBox.Yes


class OnShow(QWidget):
    """Página que ejecuta una función cada vez que se muestra."""
    def __init__(self, callback):
        super().__init__(); self.callback = callback

    def showEvent(self, event):
        super().showEvent(event); self.callback()


class Finder(QWidget):
    """Búsqueda en Modrinth: resultados, paginación y botón de instalar."""
    def __init__(self, app, project_type, context, install, action="Instalar"):
        super().__init__()
        self.app, self.type, self.context, self.install = app, project_type, context, install
        self.offset = 0; self.token = 0; self.fresh = True
        col = QVBoxLayout(self); col.setContentsMargins(0, 10, 0, 0); col.setSpacing(8)
        row = QHBoxLayout(); self.query = QLineEdit(placeholderText="Buscar en Modrinth…")
        self.query.returnPressed.connect(self.search)
        row.addWidget(self.query, 1); row.addWidget(block("Buscar", self.search))
        self.hint = QLabel(wordWrap=True)
        self.list = tidy(QListWidget()); self.list.itemDoubleClicked.connect(lambda _: self.pick())
        self.more = block("Más resultados", lambda: self.search(True)); self.more.setEnabled(False)
        col.addLayout(row); col.addWidget(self.hint); col.addWidget(self.list, 1)
        col.addLayout(grid(block(action, self.pick, "#009E52"), self.more, cols=2))

    def reset(self):
        self.fresh = True
        if self.isVisible(): self.showEvent(None)

    def showEvent(self, event):
        if not self.fresh: return
        self.fresh = False; mc, loader = self.context()
        if self.type == "modpack": self.hint.setText("Cada modpack se instala como un perfil nuevo, con sus propios mods y mundos.")
        elif self.type == "mod" and not loader:
            self.hint.setText("La versión elegida no tiene cargador de mods. Instala Fabric, Forge, NeoForge o Quilt en «Instalar».")
        else:
            target = " ".join(x for x in (content.LOADER_NAMES.get(loader, "") if self.type == "mod" else "", mc) if x)
            self.hint.setText(f"Solo se muestran resultados compatibles con {target}." if target else "Sin versión elegida: se muestran todos los resultados.")
        self.search()

    def search(self, more=False):
        mc, loader = self.context()
        self.offset = self.offset + content.PAGE if more is True else 0
        self.token += 1; token, offset, query = self.token, self.offset, self.query.text().strip()
        def done(hits):
            if token != self.token: return
            if more is not True: self.list.clear()
            for h in hits:
                text = f"{h['title']}  ·  {h.get('author', '')}\n{h.get('description', '')[:80]}\n{short(h.get('downloads', 0))} descargas"
                item = QListWidgetItem(text); item.setData(Qt.UserRole, h); self.list.addItem(item)
            self.more.setEnabled(len(hits) == content.PAGE)
            self.app.status.setText(f"{self.list.count()} resultados." if self.list.count() else "No hay resultados.")
        self.app.run(lambda: content.search(query, self.type, mc, loader, offset), done, "Buscando en Modrinth…")

    def pick(self):
        item = self.list.currentItem()
        if item is None: self.app.status.setText("Elige un resultado de la lista."); return
        self.install(item.data(Qt.UserRole))


class Section(QTabWidget):
    """Instalados + Buscar para un tipo de contenido (mods, shaders, resource packs, paquetes de datos)."""
    def __init__(self, app, kind):
        super().__init__()
        self.app, self.kind, self.updates = app, kind, {}
        add, self.filter, note = KIND_TEXT[kind]

        page = QWidget(); col = QVBoxLayout(page); col.setContentsMargins(0, 10, 0, 0); col.setSpacing(8)
        if note: col.addWidget(QLabel(note, wordWrap=True))
        if kind == "datapack":
            self.world = QComboBox(); self.world.currentIndexChanged.connect(lambda _: self.refresh())
            col.addWidget(self.world)
        self.list = tidy(QListWidget()); self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        col.addWidget(self.list, 1)
        buttons = [block(add, self.add_file), block("Eliminar", self.remove, "#8A2E3A")]
        if kind == "mod":
            buttons[1:1] = [block("Activar / Desactivar", self.toggle)]
            buttons += [block("Buscar actualizaciones", self.check_updates)]
            self.apply_btn = block("Actualizar todo", self.apply_updates, "#009E52"); self.apply_btn.setEnabled(False)
            buttons += [self.apply_btn]
        buttons += [block("Abrir carpeta", lambda: self.guard(lambda: open_folder(self.folder())))]
        col.addLayout(grid(*buttons))
        self.addTab(page, "Instalados")

        self.finder = Finder(app, content.KINDS[kind][0], lambda: app.context()[1:], self.install)
        self.addTab(self.finder, "Buscar")
        app.listeners.append(self.on_profile)

    # ---------- estado ----------
    def folder(self):
        root = self.app.context()[0]
        if self.kind == "datapack":
            if not self.world.currentText(): raise ContentError("Este perfil aún no tiene mundos. Crea uno en el juego primero.")
            return root / "saves" / self.world.currentText() / "datapacks"
        return root / content.KINDS[self.kind][1]

    def guard(self, action):
        """Ejecuta una acción de archivos mostrando los errores en la barra de estado."""
        try: return action()
        except ContentError as error: self.app.status.setText(str(error))
        except OSError: self.app.status.setText("No se pudo modificar el archivo. ¿Está abierto el juego?")

    def on_profile(self):
        self.updates.clear(); self.finder.reset()
        if self.isVisible(): self.refresh()

    def showEvent(self, event):
        super().showEvent(event); self.refresh()

    def refresh(self):
        if self.kind == "datapack":
            current = self.world.currentText(); self.world.blockSignals(True); self.world.clear()
            self.world.addItems(content.worlds(self.app.context()[0])); self.world.setCurrentText(current)
            self.world.blockSignals(False)
        try: items = content.list_items(self.kind, self.folder())
        except ContentError: items = []
        self.items = items; self.list.clear()
        for it in items:
            state = ("Activo" if it["enabled"] else "Desactivado") if self.kind == "mod" else ("Carpeta" if it["path"].is_dir() else f"{it['size'] / 1048576:.1f} MB")
            lines = [f"{it['name']}  {it['version']}".strip(), f"{state}  ·  {it['file']}"]
            if it["path"] in self.updates:
                lines.append(f"Actualización disponible: {self.updates[it['path']].get('version_number', 'nueva versión')}")
            item = QListWidgetItem("\n".join(lines)); item.setData(Qt.UserRole, it)
            if not it["enabled"]: item.setForeground(GREY)
            self.list.addItem(item)
        if not items: self.list.addItem(QListWidgetItem("Aquí aparecerá lo que instales."))

    def selected(self):
        got = [i.data(Qt.UserRole) for i in self.list.selectedItems() if i.data(Qt.UserRole)]
        if not got: self.app.status.setText("Elige primero un elemento de la lista.")
        return got

    # ---------- acciones locales ----------
    def add_file(self):
        if busy(self.app): return
        path, _ = QFileDialog.getOpenFileName(self.app, "Añadir archivo", "", self.filter)
        if not path: return
        def work():
            dest = content.add_file(self.kind, path, self.folder()); self.refresh()
            self.app.status.setText(f"{dest.name} añadido.")
        self.guard(work)

    def toggle(self):
        if busy(self.app): return
        def work():
            picked = self.selected()
            for it in picked: content.set_enabled(it["path"], not it["enabled"])
            if picked: self.updates.clear(); self.refresh(); self.app.status.setText("Listo. Los cambios se aplican la próxima vez que juegues.")
        self.guard(work)

    def remove(self):
        if busy(self.app): return
        picked = self.selected()
        if not picked or not ask(self, f"¿Eliminar {len(picked)} elemento(s)? No se puede deshacer."): return
        def work():
            folder = self.folder()
            for it in picked: content.remove_item(it["path"], folder)
            self.updates.clear(); self.refresh(); self.app.status.setText("Eliminado.")
        self.guard(work)

    # ---------- Modrinth ----------
    def check_updates(self):
        if busy(self.app): return
        _, mc, loader = self.app.context()
        try: folder = self.folder()
        except ContentError as error: self.app.status.setText(str(error)); return
        def done(found):
            self.updates = dict(found); self.apply_btn.setEnabled(bool(found)); self.refresh()
            self.app.status.setText(f"{len(found)} actualización(es) disponible(s)." if found else "Todos tus mods están al día.")
        self.app.run(lambda: content.find_updates(folder, mc, loader), done, "Buscando actualizaciones…")

    def apply_updates(self):
        if busy(self.app) or not self.updates: return
        todo = list(self.updates.items()); cb = self.app.callbacks()
        def work():
            cb["setMax"](len(todo))
            for n, (path, version) in enumerate(todo, 1):
                cb["setStatus"](f"Actualizando {path.name}…"); content.apply_update(path, version); cb["setProgress"](n)
            return len(todo)
        def done(n):
            self.updates.clear(); self.apply_btn.setEnabled(False); self.refresh(); self.app.status.setText(f"{n} mod(s) actualizado(s).")
        self.app.run(work, done, "Actualizando mods…", True)

    def install(self, hit):
        if busy(self.app): return
        _, mc, loader = self.app.context()
        if self.kind == "mod" and not loader:
            self.app.status.setText("Instala primero Fabric, Forge, NeoForge o Quilt y elige esa versión."); return
        try: folder = self.folder()
        except ContentError as error: self.app.status.setText(str(error)); return
        cb = self.app.callbacks()
        def work():
            cb["setMax"](100)
            return content.install_project(hit["project_id"], self.kind, folder, mc, loader, cb["setStatus"],
                                           lambda got, total: cb["setProgress"](int(got * 100 / total)))
        def done(result):
            files, warnings = result; self.refresh()
            self.app.status.setText(f"Instalado: {', '.join(files)}.")
            if warnings: QMessageBox.information(self.app, "Lox Launcher", "Algunas dependencias no se pudieron instalar:\n\n" + "\n".join(warnings))
        self.app.run(work, done, f"Instalando {hit['title']}…", True)


def build_mods(app, panel):
    frame, box = panel("Mods"); frame.setProperty("wide", True)
    box.addWidget(profile_label(app)); box.addWidget(Section(app, "mod"), 1)
    return frame


def build_resources(app, panel):
    frame, box = panel("Recursos"); frame.setProperty("wide", True)
    box.addWidget(profile_label(app))
    tabs = QTabWidget(); box.addWidget(tabs, 1)
    for title, kind in (("Shaders", "shader"), ("Resource packs", "resourcepack"), ("Paquetes de datos", "datapack")):
        tabs.addTab(Section(app, kind), title)
    return frame


def build_modpacks(app, panel):
    frame, box = panel("Modpacks"); frame.setProperty("wide", True)
    box.addWidget(QLabel("Cada modpack es un perfil independiente: tiene sus propios mods, configuración y mundos.", wordWrap=True))
    tabs = QTabWidget(); box.addWidget(tabs, 1)

    page = OnShow(lambda: refresh()); col = QVBoxLayout(page); col.setContentsMargins(0, 10, 0, 0); col.setSpacing(8)
    lst = tidy(QListWidget()); col.addWidget(lst, 1)

    def refresh():
        lst.clear(); packs = [p for p in content.list_instances() if not p.get("custom")]
        for p in packs:
            mods = len(list((p["dir"] / "mods").glob("*.jar"))) if (p["dir"] / "mods").is_dir() else 0
            item = QListWidgetItem(f"{p['name']}\nMinecraft {p.get('minecraft', '?')}  ·  {p.get('loader') or 'Vanilla'}  ·  {mods} mods")
            item.setData(Qt.UserRole, p); lst.addItem(item)
        if not packs: lst.addItem(QListWidgetItem("Aún no tienes modpacks. Importa un archivo .mrpack o búscalos en Modrinth."))

    def chosen():
        item = lst.currentItem(); pack = item and item.data(Qt.UserRole)
        if not pack: app.status.setText("Elige primero un modpack de la lista.")
        return pack

    def imported(inst_id):
        app.refresh(select=inst_id); refresh(); app.status.setText("Modpack instalado. Ya puedes jugar con su perfil.")

    def import_file():
        if busy(app): return
        path, _ = QFileDialog.getOpenFileName(app, "Importar modpack", "", "Modpacks de Modrinth (*.mrpack)")
        if path: app.run(lambda: content.import_mrpack(path, app.callbacks()), imported, "Importando modpack…", True)

    def play():
        pack = chosen()
        if pack: app.select_profile(pack["id"]); app.play()

    def manage():
        pack = chosen()
        if pack: app.select_profile(pack["id"]); app.go("Mods")

    def folder():
        pack = chosen()
        if pack: open_folder(pack["dir"])

    def rename():
        pack = chosen()
        if not pack: return
        name, ok = QInputDialog.getText(app, "Renombrar modpack", "Nuevo nombre:", text=pack["name"])
        if ok and name.strip():
            try: content.rename_instance(pack["id"], name)
            except (ContentError, OSError, ValueError): app.status.setText("No se pudo renombrar."); return
            app.refresh(); refresh()

    def delete():
        pack = chosen()
        if busy(app) or not pack: return
        if not ask(app, f"¿Eliminar «{pack['name']}»? Se borrarán sus mods, configuración y mundos."): return
        try: content.delete_instance(pack["id"])
        except (ContentError, OSError) as error: app.status.setText(str(error) if isinstance(error, ContentError) else "No se pudo eliminar."); return
        app.refresh(); refresh(); app.status.setText("Modpack eliminado.")

    col.addLayout(grid(block("Jugar", play, "#009E52"), block("Administrar mods", manage), block("Abrir carpeta", folder),
                       block("Importar .mrpack", import_file), block("Renombrar", rename), block("Eliminar", delete, "#8A2E3A")))
    tabs.addTab(page, "Mis modpacks")

    def install_pack(hit):
        if busy(app): return
        app.run(lambda: content.install_modpack_project(hit["project_id"], app.callbacks()), imported, f"Instalando {hit['title']}…", True)
    tabs.addTab(Finder(app, "modpack", lambda: (None, None), install_pack, "Instalar modpack"), "Buscar en Modrinth")

    return frame
