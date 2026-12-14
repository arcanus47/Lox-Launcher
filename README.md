# Lox Launcher 3.1

Requiere Python 3.10 o superior.

| Sistema | Cómo abrirlo |
|---|---|
| Linux | `bash run.sh` |
| macOS | `bash run.sh` o doble clic en `run.command` |
| Windows | doble clic en `run.bat` |

Linux (Debian/Ubuntu), si falta algo: `sudo apt install python3-venv libxcb-cursor0`

## Mods, modpacks y recursos
Los contenidos se buscan en [Modrinth](https://modrinth.com) (no hace falta cuenta ni clave).
La barra inferior tiene un selector de **perfil**: *Juego normal* o un modpack. Mods y Recursos actúan sobre el perfil elegido.

- **Mods**: buscar e instalar (con sus dependencias obligatorias), añadir `.jar` propios, activar/desactivar (se renombran a `.jar.disabled`), eliminar y buscar/aplicar actualizaciones. Hace falta una versión con Fabric, Forge, NeoForge o Quilt.
- **Modpacks**: importar archivos `.mrpack` o instalarlos desde Modrinth. Cada modpack es un perfil independiente en `modpacks/<nombre>/` (mods, configuración y mundos propios). Se puede jugar, administrar sus mods, renombrar y eliminar.
- **Recursos**: shaders (`shaderpacks/`), resource packs (`resourcepacks/`) y paquetes de datos (dentro de `saves/<mundo>/datapacks/`).

Los modpacks de CurseForge no se admiten (exigen una clave de API propia); busca el mismo modpack en Modrinth.

## Instancias, mundos y consola
- **Instancias**: crear, editar (nombre, versión, cargador y memoria), duplicar, eliminar y usar instalaciones independientes. Se guardan junto a los modpacks, en `modpacks/<nombre>/`; en los modpacks solo se editan nombre y memoria.
- **Mundos**: los del perfil activo. Renombrar, duplicar, copia de seguridad (`backups/*.zip`), importar `.zip` y eliminar. Antes de renombrar se guarda `level.dat_lox`.
- **Consola**: salida de la última partida, `logs/latest.log` e informes de fallos, en vivo, con filtro de avisos/errores y búsqueda; además, la actividad del propio launcher.

## Ejecutables

Los ejecutables se construyen de forma nativa en cada sistema operativo; no hay compilación cruzada.

### Compilar localmente

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
python build.py
```

El resultado queda en `dist/`:
- **Windows:** `dist/LoxLauncher/` (incluye `LoxLauncher.exe` y sus dependencias).
- **Linux:** `dist/LoxLauncher/` (incluye el ejecutable `LoxLauncher` y sus dependencias).
- **macOS:** `dist/LoxLauncher.app`.

No distribuyas únicamente el archivo ejecutable: conserva el paquete completo generado por PyInstaller.

### Compilación automática para los tres sistemas

El workflow `.github/workflows/build.yml` compila al hacer `push` o manualmente desde **Actions → Build Lox Launcher → Run workflow**.

Al finalizar, descarga:
- `LoxLauncher-Linux`: paquete `.tar.gz` para Linux x86_64.
- `LoxLauncher-Windows`: paquete `.zip` para Windows x86_64.
- `LoxLauncher-macOS`: imagen `.dmg` para la arquitectura nativa del runner de macOS.

Los paquetes no están firmados ni notarizados. Para distribución pública en macOS se recomienda configurar firma y notarización con certificados de desarrollador.

## Carpeta del juego
- Windows: `%APPDATA%\.lox_launcher`
- macOS: `~/Library/Application Support/lox_launcher`
- Linux: `~/.lox_launcher`
