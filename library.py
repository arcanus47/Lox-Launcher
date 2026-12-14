"""Instancias, mundos locales y lectura de registros (sin interfaz)."""
import gzip, json, re, shutil, struct, time, zipfile, zlib
from pathlib import Path
import core
import content
from content import ContentError

KINDS = ("Vanilla", "Forge", "NeoForge", "Fabric", "Quilt")

# ---------- instancias ----------
# Comparten carpeta y formato con los modpacks; "custom" marca las creadas por la persona.
def instance_path(inst_id):
    base = content.instances_dir()
    path = content.safe_join(base, inst_id)
    if path == base.resolve() or not (path / "instance.json").is_file():
        raise ContentError("Esa instancia no existe.")
    return path

def _write(path, data):
    tmp = path / "instance.tmp"
    tmp.write_text(json.dumps(data, indent=2), "utf-8")
    tmp.replace(path / "instance.json")

def create_instance(name, mc, kind, ram=0, callback=None):
    """Instala la versión y crea la carpeta propia de la instancia. -> id."""
    name = name.strip()
    if not name or not mc: raise ContentError("Escribe un nombre y elige una versión.")
    version = core.install(kind, mc, callback or {})  # primero instalar: si falla no queda nada a medias
    path = content._new_instance_dir(name)
    _write(path, {"name": name, "minecraft": mc, "loader": "" if kind == "Vanilla" else kind,
                  "version": version, "ram": int(ram), "custom": True})
    return path.name

def update_instance(inst_id, name, mc, kind, ram=0, callback=None):
    path = instance_path(inst_id)
    data = json.loads((path / "instance.json").read_text("utf-8"))
    loader = "" if kind == "Vanilla" else kind
    changed = mc != data.get("minecraft") or loader != data.get("loader", "")
    if changed and not data.get("custom"):
        raise ContentError("La versión de un modpack no se puede cambiar.")
    if changed or data.get("version") not in core.installed():
        data["version"] = core.install(kind, mc, callback or {}, None if changed else data.get("loader_version") or None)
        if changed: data.pop("loader_version", None)
    data.update(name=name.strip() or data.get("name", inst_id), minecraft=mc, loader=loader, ram=int(ram))
    _write(path, data)
    return inst_id

def duplicate_instance(inst_id):
    source = instance_path(inst_id)
    data = json.loads((source / "instance.json").read_text("utf-8"))
    data["name"] = f"{data.get('name', inst_id)} (copia)"
    dest = content._new_instance_dir(data["name"])
    try:
        shutil.copytree(source, dest, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("logs", "crash-reports", "session.lock"))
        _write(dest, data)
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True); raise
    return dest.name

# ---------- NBT (solo lo necesario para level.dat) ----------
_FIXED = {1: ">b", 2: ">h", 3: ">i", 4: ">q", 5: ">f", 6: ">d"}

def _walk(raw, pos, tag, path, found):
    """Recorre una etiqueta NBT y anota en found los valores simples -> (valor, inicio, fin)."""
    start = pos
    if tag in _FIXED:
        size = struct.calcsize(_FIXED[tag])
        found[path] = (struct.unpack_from(_FIXED[tag], raw, pos)[0], start, pos + size)
        return pos + size
    if tag == 8:
        n = struct.unpack_from(">H", raw, pos)[0]; end = pos + 2 + n
        found[path] = (raw[pos + 2:end].decode("utf-8", "replace"), start, end)
        return end
    if tag in (7, 11, 12):
        n = struct.unpack_from(">i", raw, pos)[0]
        return pos + 4 + n * {7: 1, 11: 4, 12: 8}[tag]
    if tag == 9:
        item, n = struct.unpack_from(">bi", raw, pos); pos += 5
        for i in range(max(n, 0)): pos = _walk(raw, pos, item, f"{path}[{i}]", found)
        return pos
    if tag == 10:
        while raw[pos]:
            child = raw[pos]; n = struct.unpack_from(">H", raw, pos + 1)[0]
            name = raw[pos + 3:pos + 3 + n].decode("utf-8", "replace")
            pos = _walk(raw, pos + 3 + n, child, f"{path}/{name}" if path else name, found)
        return pos + 1
    raise ValueError("Etiqueta NBT desconocida")

def read_level(world):
    """(bytes sin comprimir, valores) de level.dat; ({}) si está dañado."""
    try:
        raw = gzip.decompress((Path(world) / "level.dat").read_bytes()); found = {}
        n = struct.unpack_from(">H", raw, 1)[0]
        _walk(raw, 3 + n, raw[0], "", found)
        return raw, found
    except (OSError, EOFError, ValueError, KeyError, IndexError, struct.error, zlib.error, RecursionError):
        return b"", {}

# ---------- mundos ----------
MODES = {0: "Supervivencia", 1: "Creativo", 2: "Aventura", 3: "Espectador"}

def folder_size(path):
    total = 0
    for p in Path(path).rglob("*"):
        try:
            if p.is_file() and not p.is_symlink(): total += p.stat().st_size
        except OSError: pass
    return total

def list_worlds(root):
    out = []
    for folder in content.worlds(root):
        path = Path(root) / "saves" / folder
        _, data = read_level(path)
        def get(key, default=None): return data[key][0] if key in data else default
        mode = "Extremo" if get("Data/hardcore") else MODES.get(get("Data/GameType"), "")
        played = get("Data/LastPlayed", 0) / 1000 or (path / "level.dat").stat().st_mtime
        out.append({"path": path, "folder": folder, "name": get("Data/LevelName") or folder, "mode": mode,
                    "version": get("Data/Version/Name", ""), "played": played, "size": folder_size(path)})
    return sorted(out, key=lambda w: -w["played"])

def _world(path):
    path = Path(path)
    if path.parent.name != "saves" or path.is_symlink() or not (path / "level.dat").is_file():
        raise ContentError("Ese mundo ya no existe.")
    return path

def _free(saves, name):
    clean = re.sub(r'[\x00-\x1f\\/:*?"<>|]+', "", name).strip(" .")[:60] or "Mundo"
    path = saves / clean; n = 2
    while path.exists(): path = saves / f"{clean} ({n})"; n += 1
    return path

def rename_world(path, name):
    """Cambia el nombre que se ve dentro del juego; la carpeta no se mueve."""
    path = _world(path); name = name.strip()[:60]
    if not name: raise ContentError("Escribe un nombre.")
    raw, data = read_level(path)
    if "Data/LevelName" not in data: raise ContentError("No se pudo leer level.dat; el mundo puede estar dañado.")
    text = "".join(c for c in name if c >= " " and ord(c) <= 0xFFFF).encode("utf-8")
    _, start, end = data["Data/LevelName"]
    level = path / "level.dat"
    shutil.copy2(level, path / "level.dat_lox")  # copia de seguridad antes de tocarlo
    tmp = path / "level.tmp"
    tmp.write_bytes(gzip.compress(raw[:start] + struct.pack(">H", len(text)) + text + raw[end:]))
    tmp.replace(level)

def duplicate_world(path):
    path = _world(path); _, data = read_level(path)
    name = f"{data['Data/LevelName'][0] if 'Data/LevelName' in data else path.name} (copia)"
    dest = _free(path.parent, f"{path.name} (copia)")
    try:
        shutil.copytree(path, dest, ignore=shutil.ignore_patterns("session.lock"))
        if "Data/LevelName" in data: rename_world(dest, name)
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True); raise
    return dest

def delete_world(path):
    shutil.rmtree(_world(path))

def backup_world(path):
    """Guarda el mundo en <perfil>/backups/<mundo>_<fecha>.zip."""
    path = _world(path); folder = path.parent.parent / "backups"; folder.mkdir(exist_ok=True)
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S"); dest = folder / f"{path.name}_{stamp}.zip"; n = 2
    while dest.exists(): dest = folder / f"{path.name}_{stamp}_{n}.zip"; n += 1
    tmp = dest.with_suffix(".part")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
            for p in sorted(path.rglob("*")):
                if p.is_file() and not p.is_symlink() and p.name != "session.lock":
                    z.write(p, Path(path.name) / p.relative_to(path))
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)
    return dest

def import_world(file, root):
    """Extrae un .zip que contenga un mundo (level.dat en la raíz o en una sola carpeta)."""
    try: z = zipfile.ZipFile(file)
    except (OSError, zipfile.BadZipFile) as error: raise ContentError("No se pudo abrir ese .zip.") from error
    with z:
        levels = [n for n in z.namelist() if n.split("/")[-1] == "level.dat" and not n.startswith("__MACOSX/")]
        if len(levels) != 1: raise ContentError("El .zip debe contener exactamente un mundo (un level.dat).")
        prefix = levels[0][:-len("level.dat")]
        name = prefix.rstrip("/").split("/")[-1] or Path(file).stem
        saves = Path(root) / "saves"; saves.mkdir(parents=True, exist_ok=True); dest = _free(saves, name)
        try:
            dest.mkdir()
            for info in z.infolist():
                if info.is_dir() or not info.filename.startswith(prefix): continue
                target = content.safe_join(dest, info.filename[len(prefix):])
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(target, "wb") as out: shutil.copyfileobj(src, out)
        except BaseException:
            shutil.rmtree(dest, ignore_errors=True); raise
    return dest

# ---------- registros ----------
_LEVEL = re.compile(r"/(FATAL|ERROR|WARN|INFO|DEBUG|TRACE)\]|^\[(?:[\d:.]+\] \[)?(FATAL|ERROR|WARN|INFO|DEBUG)\]")
_TRACE = re.compile(r"^(\s+at |\s*Caused by:|\s*Suppressed:|\s+\.\.\. \d+ more)")
_CRASH = re.compile(r"^(Exception in thread|#@!@#|---- Minecraft Crash Report|(?:[\w$]+\.)+[\w$]*(?:Exception|Error)\b|Error: )")

def line_level(line, previous="info"):
    """'error', 'warn' o 'info'; las trazas heredan el nivel de la línea anterior."""
    found = _LEVEL.search(line[:160])
    if found:
        level = found[1] or found[2]
        return "error" if level in ("FATAL", "ERROR") else "warn" if level == "WARN" else "info"
    if _CRASH.match(line): return "error"
    if _TRACE.match(line): return previous
    return "info"

class Tail:
    """Lee solo lo nuevo de un registro y detecta cuando se vuelve a crear."""
    LIMIT = 1_000_000

    def __init__(self, path):
        self.path = Path(path); self.pos = 0; self.head = b""; self.rest = b""

    def read(self):
        """-> (reiniciado, líneas nuevas)."""
        try:
            with open(self.path, "rb") as f:
                head = f.read(128); size = f.seek(0, 2)
                reset = size < self.pos or not head.startswith(self.head)
                if reset: self.pos = 0; self.rest = b""
                self.head = head
                skip = size - self.pos > self.LIMIT
                if skip: self.pos = size - self.LIMIT; self.rest = b""
                f.seek(self.pos); data = f.read(); self.pos = f.tell()
        except OSError:
            reset = self.pos > 0; self.pos = 0; self.head = self.rest = b""
            return reset, []
        lines = (self.rest + data).split(b"\n"); self.rest = lines.pop()
        if skip: lines = lines[1:]
        return reset, [l.rstrip(b"\r").decode("utf-8", "replace") for l in lines]

    def flush(self):
        """Devuelve la última línea aunque no termine en salto."""
        line, self.rest = self.rest, b""
        return [line.decode("utf-8", "replace")] if line else []

def log_sources(root):
    """[(etiqueta, ruta)] de los registros disponibles para el perfil."""
    root = Path(root)
    out = [("Salida de la última partida", core.LOG), ("latest.log del perfil", root / "logs" / "latest.log")]
    crashes = root / "crash-reports"
    if crashes.is_dir():
        out += [(f"Fallo: {p.stem}", p) for p in sorted(crashes.glob("*.txt"), reverse=True)[:15]]
    return out
