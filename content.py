"""Mods, modpacks y recursos: Modrinth, archivos locales y perfiles de modpacks (sin interfaz)."""
import hashlib, json, re, shutil, tempfile, urllib.error, urllib.parse, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import core

API = "https://api.modrinth.com/v2"
USER_AGENT = f"LoxLauncher/{core.VERSION} (arcanus47)"
TRUSTED_HOSTS = {"cdn.modrinth.com", "github.com", "raw.githubusercontent.com", "gitlab.com"}  # los que permite el formato .mrpack
LOADERS = ("fabric", "quilt", "neoforge", "forge")
LOADER_NAMES = {"fabric": "Fabric", "quilt": "Quilt", "neoforge": "NeoForge", "forge": "Forge"}
PACK_LOADERS = {"fabric-loader": "Fabric", "quilt-loader": "Quilt", "neoforge": "NeoForge", "forge": "Forge"}
PAGE = 20

class ContentError(Exception):
    """Error pensado para mostrarse tal cual a la persona."""

def _say(callback, name, *args):
    (callback or {}).get(name, lambda *_: None)(*args)

# ---------- red ----------
def _open(url, data=None, timeout=30):
    headers = {"User-Agent": USER_AGENT}
    if data: headers["Content-Type"] = "application/json"
    try:
        return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=timeout)
    except urllib.error.HTTPError as error:
        raise ContentError(f"Modrinth respondió con el error {error.code}. Inténtalo más tarde.") from error
    except OSError as error:
        raise ContentError("No se pudo conectar con Modrinth. Revisa tu conexión.") from error

def api(path, params=None, body=None):
    url = API + path
    if params:
        url += "?" + urllib.parse.urlencode({k: v if isinstance(v, str) else json.dumps(v) for k, v in params.items()})
    try:
        with _open(url, json.dumps(body).encode() if body is not None else None) as response:
            return json.loads(response.read())
    except ValueError as error:
        raise ContentError("Modrinth devolvió una respuesta no válida.") from error
    except OSError as error:
        raise ContentError("Se cortó la conexión con Modrinth.") from error

def fetch(url, dest, hashes=None, progress=None):
    """Descarga a un archivo temporal, comprueba el hash y solo entonces lo coloca."""
    parts = urllib.parse.urlparse(url)
    if parts.scheme != "https" or parts.hostname not in TRUSTED_HOSTS:
        raise ContentError("Descarga bloqueada: el enlace no viene de una fuente de confianza.")
    dest = Path(dest); dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part"); sums = {"sha1": hashlib.sha1(), "sha512": hashlib.sha512()}
    try:
        with _open(url, timeout=60) as response, open(tmp, "wb") as out:
            total = int(response.headers.get("Content-Length") or 0); got = 0
            while chunk := response.read(1 << 16):
                out.write(chunk); got += len(chunk)
                for s in sums.values(): s.update(chunk)
                if progress and total: progress(got, total)
        for kind, expected in (hashes or {}).items():
            if kind in sums and sums[kind].hexdigest() != str(expected).lower():
                raise ContentError(f"{dest.name} llegó dañado. Inténtalo de nuevo.")
        tmp.replace(dest)
    except OSError as error:
        raise ContentError(f"No se pudo guardar {dest.name}.") from error
    finally:
        tmp.unlink(missing_ok=True)

def sha1_of(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20): h.update(chunk)
    return h.hexdigest()

def safe_name(name):
    clean = Path(str(name).replace("\\", "/")).name.strip()
    if clean in ("", ".", ".."): raise ContentError("Nombre de archivo no válido.")
    return clean

def safe_join(root, relative):
    """Une rutas impidiendo salir de la carpeta (paquetes maliciosos)."""
    root = Path(root).resolve(); target = (root / relative).resolve()
    if target != root and root not in target.parents:
        raise ContentError(f"El paquete intenta escribir fuera de su carpeta: {relative}")
    return target

def primary_file(version):
    files = version.get("files") or []
    if not files: raise ContentError("Esa versión no tiene archivos.")
    return next((f for f in files if f.get("primary")), files[0])

# ---------- versión activa ----------
def version_info(version_id):
    """(versión de Minecraft, cargador en minúsculas o '') de una versión instalada."""
    low = version_id.lower(); loader = next((n for n in LOADERS if n in low), "")
    mc = version_id
    try:
        data = json.loads((core.GAME_DIR / "versions" / version_id / f"{version_id}.json").read_text("utf-8"))
        mc = data.get("inheritsFrom") or mc
    except (OSError, ValueError):
        pass
    return mc, loader

# ---------- archivos locales ----------
KINDS = {  # tipo -> (project_type de Modrinth, carpeta; None = dentro de cada mundo)
    "mod": ("mod", "mods"), "shader": ("shader", "shaderpacks"),
    "resourcepack": ("resourcepack", "resourcepacks"), "datapack": ("datapack", None)}

def jar_info(path):
    """(nombre, versión) leídos del propio mod, sin red."""
    def clean(v): return v if isinstance(v, str) and v and not v.startswith("$") else ""
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if "fabric.mod.json" in names:
                data = json.loads(z.read("fabric.mod.json"), strict=False)
                return clean(data.get("name")) or clean(data.get("id")), clean(data.get("version"))
            if "quilt.mod.json" in names:
                q = json.loads(z.read("quilt.mod.json"), strict=False).get("quilt_loader", {})
                return clean(q.get("metadata", {}).get("name")) or clean(q.get("id")), clean(q.get("version"))
            for toml in ("META-INF/neoforge.mods.toml", "META-INF/mods.toml"):
                if toml in names:
                    text = z.read(toml).decode("utf-8", "ignore")
                    name = re.search(r'displayName\s*=\s*"([^"]+)"', text)
                    ver = re.search(r'^\s*version\s*=\s*"([^"]+)"', text, re.M)
                    return clean(name and name[1]), clean(ver and ver[1])
    except (OSError, zipfile.BadZipFile, ValueError, KeyError, AttributeError):
        pass
    return "", ""

def _jars(folder):
    folder = Path(folder)
    if not folder.is_dir(): return []
    return [p for p in sorted(folder.iterdir(), key=lambda p: p.name.lower())
            if p.is_file() and p.name.lower().endswith((".jar", ".jar.disabled"))]

def list_items(kind, folder):
    """Elementos instalados como diccionarios: path, file, enabled, name, version, size."""
    out = []
    if kind == "mod":
        for p in _jars(folder):
            name, version = jar_info(p)
            out.append({"path": p, "file": p.name, "enabled": not p.name.lower().endswith(".disabled"),
                        "name": name or re.sub(r"(\.jar)?(\.disabled)?$", "", p.name, flags=re.I),
                        "version": version, "size": p.stat().st_size})
        return out
    folder = Path(folder)
    if folder.is_dir():
        for p in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
            if p.is_dir() or p.name.lower().endswith(".zip"):
                out.append({"path": p, "file": p.name, "enabled": True, "name": p.name, "version": "",
                            "size": p.stat().st_size if p.is_file() else 0})
    return out

def set_enabled(path, on):
    path = Path(path); disabled = path.name.lower().endswith(".disabled")
    if on == (not disabled): return path
    new = path.with_name(path.name[:-9] if on else path.name + ".disabled")
    if new.exists(): raise ContentError(f"Ya existe {new.name}.")
    path.rename(new); return new

def add_file(kind, source, folder):
    source, folder = Path(source), Path(folder)
    ext = ".jar" if kind == "mod" else ".zip"
    if source.suffix.lower() != ext or not zipfile.is_zipfile(source):
        raise ContentError(f"Elige un archivo {ext} válido.")
    folder.mkdir(parents=True, exist_ok=True); dest = folder / safe_name(source.name)
    if dest.exists() or Path(str(dest) + ".disabled").exists(): raise ContentError(f"{dest.name} ya está instalado.")
    shutil.copy2(source, dest); return dest

def remove_item(path, folder):
    path = Path(path)
    if path.parent.resolve() != Path(folder).resolve():  # solo se borra lo que está directamente en la carpeta
        raise ContentError("Ese archivo no está en la carpeta del perfil.")
    if path.is_symlink() or path.is_file(): path.unlink()
    else: shutil.rmtree(path)

def worlds(root):
    saves = Path(root) / "saves"
    return sorted(d.name for d in saves.iterdir() if (d / "level.dat").is_file()) if saves.is_dir() else []

# ---------- Modrinth ----------
def search(query, project_type, mc=None, loader=None, offset=0):
    facets = [[f"project_type:{project_type}"]]
    if mc: facets.append([f"versions:{mc}"])
    if loader: facets.append([f"categories:{loader}"])
    data = api("/search", {"query": query, "facets": facets, "limit": PAGE, "offset": offset,
                           "index": "relevance" if query else "downloads"})
    return data.get("hits", [])

def project_versions(project_id, kind, mc=None, loader=None):
    params = {}
    if kind == "mod" and loader: params["loaders"] = [loader]
    if mc: params["game_versions"] = [mc]
    return api(f"/project/{project_id}/version", params)

def _title(project_id):
    try: return api(f"/project/{project_id}")["title"]
    except (ContentError, KeyError): return project_id

def identify(paths):
    """{ruta: versión de Modrinth} para los archivos que Modrinth reconoce."""
    by_hash = {}
    for p in paths: by_hash.setdefault(sha1_of(p), []).append(p)
    if not by_hash: return {}
    found = api("/version_files", body={"hashes": list(by_hash), "algorithm": "sha1"})
    return {p: v for h, v in found.items() for p in by_hash.get(h, [])}

def find_updates(folder, mc, loader):
    """[(ruta, versión nueva)] de los mods que tienen una versión más reciente compatible."""
    if not mc: raise ContentError("Elige primero una versión de Minecraft.")
    by_hash = {}
    for p in _jars(folder): by_hash.setdefault(sha1_of(p), []).append(p)
    if not by_hash: return []
    latest = api("/version_files/update", body={"hashes": list(by_hash), "algorithm": "sha1",
                                                 "loaders": [loader] if loader else list(LOADERS), "game_versions": [mc]})
    return [(p, v) for h, v in latest.items()
            if primary_file(v)["hashes"].get("sha1") != h for p in by_hash.get(h, [])]

def apply_update(path, version, progress=None):
    path = Path(path); f = primary_file(version)
    dest = path.with_name(safe_name(f["filename"]) + (".disabled" if path.name.lower().endswith(".disabled") else ""))
    fetch(f["url"], dest, f.get("hashes"), progress)
    if dest != path: path.unlink(missing_ok=True)
    return dest

def install_project(project_id, kind, folder, mc, loader, say=None, progress=None):
    """Instala el contenido y, en los mods, sus dependencias obligatorias. -> (archivos, avisos)."""
    folder = Path(folder)
    known = {v["project_id"] for v in identify(_jars(folder)).values()} if kind == "mod" else set()
    if project_id in known: raise ContentError("Ese mod ya está instalado. Usa «Buscar actualizaciones» para actualizarlo.")
    done, warnings = [], []
    def put(pid, depth):
        if pid in known: return
        known.add(pid)
        versions = project_versions(pid, kind, mc, loader)
        if not versions:
            target = " ".join(x for x in (LOADER_NAMES.get(loader, ""), mc) if x) or "tu juego"
            raise ContentError(f"«{_title(pid)}» no tiene una versión para {target}.")
        f = primary_file(versions[0])
        if say: say(f"Descargando {f['filename']}…")
        fetch(f["url"], folder / safe_name(f["filename"]), f.get("hashes"), progress)
        done.append(f["filename"])
        if kind != "mod" or depth >= 4: return
        for dep in versions[0].get("dependencies", []):
            if dep.get("dependency_type") != "required": continue
            dep_id = dep.get("project_id") or (dep.get("version_id") and api(f"/version/{dep['version_id']}").get("project_id"))
            if not dep_id: continue
            try: put(dep_id, depth + 1)
            except ContentError as error: warnings.append(str(error))
    put(project_id, 0)
    return done, warnings

# ---------- modpacks (perfiles independientes) ----------
def instances_dir():
    return core.GAME_DIR / "modpacks"

def list_instances():
    out = []
    if instances_dir().is_dir():
        for d in sorted(instances_dir().iterdir(), key=lambda p: p.name.lower()):
            try: data = json.loads((d / "instance.json").read_text("utf-8"))
            except (OSError, ValueError): continue
            if isinstance(data, dict):
                data.update(id=d.name, dir=d); data.setdefault("name", d.name); out.append(data)
    return out

def _new_instance_dir(name):
    slug = re.sub(r'[\x00-\x1f\\/:*?"<>|]+', "", name).strip(" .")[:60] or "modpack"
    instances_dir().mkdir(parents=True, exist_ok=True); path = instances_dir() / slug; n = 2
    while path.exists(): path = instances_dir() / f"{slug} ({n})"; n += 1
    path.mkdir(); return path

def import_mrpack(file, callback=None):
    """Instala un .mrpack de Modrinth como perfil nuevo. -> id del perfil."""
    try: z = zipfile.ZipFile(file)
    except (OSError, zipfile.BadZipFile) as error: raise ContentError("No se pudo abrir ese archivo.") from error
    with z:
        names = set(z.namelist())
        if "modrinth.index.json" not in names:
            if "manifest.json" in names:
                raise ContentError("Ese modpack es de CurseForge, que exige una clave de API propia. "
                                   "Busca el mismo modpack en Modrinth e importa su archivo .mrpack.")
            raise ContentError("Ese archivo no es un modpack de Modrinth (.mrpack).")
        try:
            index = json.loads(z.read("modrinth.index.json")); deps = index["dependencies"]
            mc, files = deps["minecraft"], [f for f in index["files"] if f.get("env", {}).get("client") != "unsupported"]
            if index.get("game", "minecraft") != "minecraft": raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise ContentError("El modpack está dañado o no es compatible.") from error
        key = next((k for k in PACK_LOADERS if k in deps), None)
        kind, loader_version = (PACK_LOADERS[key], deps[key]) if key else ("Vanilla", None)
        name = str(index.get("name") or Path(file).stem)

        _say(callback, "setStatus", f"Instalando Minecraft {mc}" + (f" con {kind}…" if key else "…"))
        version = core.install(kind, mc, callback or {}, loader_version)

        inst = _new_instance_dir(name)
        try:
            def get(f):
                dest = safe_join(inst, f["path"]); last = None
                for url in f.get("downloads", []):
                    try: return fetch(url, dest, f.get("hashes"))
                    except ContentError as error: last = error
                raise last or ContentError(f"Sin enlace de descarga para {f['path']}.")
            _say(callback, "setMax", max(len(files), 1)); _say(callback, "setProgress", 0)
            pool = ThreadPoolExecutor(6)
            try:
                jobs = [pool.submit(get, f) for f in files]
                for n, job in enumerate(as_completed(jobs), 1):
                    job.result()
                    _say(callback, "setProgress", n); _say(callback, "setStatus", f"Descargando archivos del modpack ({n}/{len(files)})…")
            finally:
                pool.shutdown(wait=True, cancel_futures=True)
            _say(callback, "setStatus", "Copiando configuración del modpack…")
            for prefix in ("overrides/", "client-overrides/"):  # los de cliente tienen prioridad
                for info in z.infolist():
                    if info.is_dir() or not info.filename.startswith(prefix): continue
                    dest = safe_join(inst, info.filename[len(prefix):]); dest.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(info) as src, open(dest, "wb") as out: shutil.copyfileobj(src, out)
            (inst / "instance.json").write_text(json.dumps({
                "name": name, "minecraft": mc, "loader": kind if key else "", "loader_version": loader_version or "",
                "version": version, "pack_version": str(index.get("versionId", ""))}, indent=2), "utf-8")
        except (KeyError, TypeError, AttributeError) as error:
            shutil.rmtree(inst, ignore_errors=True); raise ContentError("El modpack está dañado o no es compatible.") from error
        except BaseException:
            shutil.rmtree(inst, ignore_errors=True); raise
    return inst.name

def install_modpack_project(project_id, callback=None):
    """Descarga el .mrpack más reciente de un modpack de Modrinth y lo importa."""
    versions = api(f"/project/{project_id}/version")
    for v in [v for v in versions if v.get("version_type") == "release"] + versions:
        f = next((f for f in v.get("files", []) if f.get("filename", "").endswith(".mrpack")), None)
        if f: break
    else:
        raise ContentError("Ese modpack no publica un archivo .mrpack.")
    _say(callback, "setStatus", f"Descargando {f['filename']}…"); _say(callback, "setMax", 100)
    with tempfile.TemporaryDirectory() as tmp:
        pack = Path(tmp) / "pack.mrpack"
        fetch(f["url"], pack, f.get("hashes"), lambda got, total: _say(callback, "setProgress", int(got * 100 / total)))
        return import_mrpack(pack, callback)

def rename_instance(inst_id, name):
    path = safe_join(instances_dir(), inst_id) / "instance.json"
    data = json.loads(path.read_text("utf-8")); data["name"] = name.strip() or data.get("name", inst_id)
    path.write_text(json.dumps(data, indent=2), "utf-8")

def delete_instance(inst_id):
    path = safe_join(instances_dir(), inst_id)
    if path == instances_dir().resolve() or not (path / "instance.json").is_file():
        raise ContentError("Ese perfil no existe.")
    shutil.rmtree(path)
