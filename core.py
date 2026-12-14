"""Lógica de Lox Launcher: ajustes, instalación y arranque (sin interfaz)."""
import json, os, re, shlex, shutil, subprocess, sys, uuid, hashlib
from pathlib import Path
import minecraft_launcher_lib as mll

VERSION = "2.6"

def game_dir():
    home = Path.home()
    if sys.platform == "win32":
        return Path(os.getenv("APPDATA") or home) / ".lox_launcher"
    if sys.platform == "darwin" and not (home / ".lox_launcher").exists():
        return home / "Library" / "Application Support" / "lox_launcher"
    return home / ".lox_launcher"

def total_ram():
    """Memoria física en GB; 8 si el sistema no permite saberlo."""
    try:
        if sys.platform == "win32":
            import ctypes
            kb = ctypes.c_ulonglong()
            ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kb))
            gb = kb.value / 1048576
        else:
            gb = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
        return max(2, round(gb))
    except (OSError, ValueError, AttributeError):
        return 8

def child_env():
    """En el ejecutable de Linux, evita que Java herede las librerías del launcher."""
    env = dict(os.environ)
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        env.pop("LD_LIBRARY_PATH", None)
        if original: env["LD_LIBRARY_PATH"] = original
    return env

GAME_DIR = game_dir()
CONFIG = GAME_DIR / "lox_config.json"
LOG = GAME_DIR / "lox_game.log"

DEFAULT_DIR = GAME_DIR
CONFIG = DEFAULT_DIR / "lox_config.json"  # no se mueve al cambiar la carpeta del juego
DEFAULTS = {"usuario": "", "ram": 2, "version": "", "java": "", "width": 854, "height": 480,
            "fullscreen": False, "game_dir": "", "profile": "Equilibrado", "jvm_extra": "",
            "minimize": True, "animations": True, "instance": ""}
PROFILES = {
    "Predeterminado": [],
    "Equilibrado": ["-XX:+UseG1GC", "-XX:+ParallelRefProcEnabled", "-XX:MaxGCPauseMillis=50",
                    "-XX:+UnlockExperimentalVMOptions", "-XX:G1NewSizePercent=20",
                    "-XX:G1ReservePercent=20", "-XX:G1HeapRegionSize=32M"],
    "Baja latencia (Java 17+)": ["-XX:+UseZGC"],
}

def set_game_dir(folder):
    global GAME_DIR, LOG
    target = Path(folder) if folder else DEFAULT_DIR
    target.mkdir(parents=True, exist_ok=True)
    GAME_DIR, LOG = target, target / "lox_game.log"

def load_config():
    data = dict(DEFAULTS)
    for path in (Path("datos_usuario_ram.json"), CONFIG):
        try:
            data.update(json.loads(path.read_text("utf-8")))
        except (OSError, ValueError):
            pass
    for key, default in DEFAULTS.items():  # descarta valores dañados
        if key == "ram":
            try: data[key] = max(1, int(data[key]))
            except (TypeError, ValueError): data[key] = default
        elif type(data[key]) is not type(default):
            data[key] = default
    if data["profile"] not in PROFILES: data["profile"] = "Equilibrado"
    try: set_game_dir(data["game_dir"])
    except OSError: data["game_dir"] = ""  # unidad desconectada: se usa la original
    return data

def save_config(data):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), "utf-8")
    tmp.replace(CONFIG)  # escritura atómica: nunca queda a medias

def java_version(path):
    try:
        out = subprocess.run([path, "-version"], capture_output=True, text=True, timeout=15,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        lines = (out.stderr or out.stdout).splitlines()
        if out.returncode == 0 and lines: return f"Java encontrado: {lines[0]}"
    except (OSError, subprocess.SubprocessError):
        pass
    return "No se pudo ejecutar ese Java."

def valid_name(name):
    return bool(re.fullmatch(r"[A-Za-z0-9_]{3,16}", name))

def installed():
    return [v["id"] for v in mll.utils.get_installed_versions(str(GAME_DIR))]

def available():
    return mll.utils.get_version_list()

def install(kind, version, callback, loader_version=None):
    """Instala Minecraft (y el cargador). Devuelve el id de la versión que se debe lanzar."""
    d = str(GAME_DIR)
    GAME_DIR.mkdir(parents=True, exist_ok=True)
    if version not in {v["id"] for v in available()}:
        raise ValueError(f"La versión {version} no existe.")
    mll.install.install_minecraft_version(version, d, callback=callback)
    if kind == "Vanilla":
        return version
    info = mll.runtime.get_version_runtime_information(version, d)
    java = mll.runtime.get_executable_path(info["name"], d) if info else None
    loader = mll.mod_loader.get_mod_loader(kind.lower())
    if not loader.is_minecraft_version_supported(version):
        raise ValueError(f"{kind} no tiene soporte para Minecraft {version}.")
    return loader.install(version, d, loader_version=loader_version, callback=callback, java=java)

def launch(version, name, cfg, root=None):
    """root: carpeta de datos del juego (mods, mundos…); por defecto la general, o la de un modpack."""
    root = Path(root) if root else GAME_DIR
    ram, java = cfg["ram"], cfg["java"]
    if java and not (Path(java).is_file() or shutil.which(java)):
        raise ValueError("El Java elegido en Ajustes no existe.")
    extra = shlex.split(cfg["jvm_extra"], posix=sys.platform != "win32")
    raw = bytearray(hashlib.md5(f"OfflinePlayer:{name}".encode()).digest())
    options = {"username": name, "uuid": str(uuid.UUID(bytes=bytes(raw), version=3)), "token": "0",
               "jvmArguments": [f"-Xmx{ram}G", f"-Xms{min(ram, 2)}G", *PROFILES[cfg["profile"]], *extra],
               "customResolution": True, "resolutionWidth": str(cfg["width"]), "resolutionHeight": str(cfg["height"]),
               "gameDirectory": str(root), "launcherName": "LoxLauncher", "launcherVersion": VERSION}
    if java: options["executablePath"] = java
    cmd = mll.command.get_minecraft_command(version, str(GAME_DIR), options)
    if cfg["fullscreen"]: cmd.append("--fullscreen")
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    with open(LOG, "w", encoding="utf-8") as log:
        return subprocess.run(cmd, cwd=root, env=child_env(), stdout=log, stderr=log, creationflags=flags).returncode
