# Downloader_FMS

Aplicación de escritorio para Windows x64 que descarga audio MP3 y video MP4 desde enlaces compatibles, mediante yt-dlp y FFmpeg.

## Funciones

- Audio MP3 con carátula y metadatos.
- Video MP4.
- Acceso a la carpeta de descarga y progreso de la tarea.
- Manejo de errores y procesamiento resiliente de archivos.
- Aviso de nuevas versiones estables con acceso a GitHub Releases.

## Instalación

Cuando esté disponible, descargar el instalador de Windows desde [GitHub Releases](https://github.com/DiegoMS0606/YT_Download/releases). Ejecutar el instalador y abrir Downloader_FMS. El instalador público requiere Internet durante la instalación: obtiene FFmpeg, FFprobe y Deno directamente de sus proveedores, verifica sus SHA-256 e incluye los recursos EJS que requiere yt-dlp. No hace falta instalar Python por separado.

La transición desde 1.0.1 debe realizarse instalando manualmente la versión 1.1.0, no utilizando el actualizador anterior.

Usar únicamente contenidos cuya descarga esté autorizada.

## Desarrollo y compilación

Requisitos de desarrollo: Windows x64, Python 3.11, Deno, FFmpeg en `src/core/assets/ffmpeg/bin` e Inno Setup 6 para generar el instalador.

```powershell
python -m venv env
& ".\env\Scripts\python.exe" -m pip install -r requirements-desktop.txt
& ".\env\Scripts\python.exe" -m pytest -q
& ".\env\Scripts\python.exe" .\src\main.py
```

Para generar la distribución de escritorio pública (Inno Setup 6.7 o posterior):

```powershell
& ".\build_desktop.ps1" -Public
```

La guía [de compilación y lanzamiento](docs/RELEASE.md) describe las rutas, herramientas, verificaciones y obligaciones de redistribución.

## Arquitectura

- `src/core/domain/`: entidades y reglas de dominio.
- `src/core/application/`: casos de uso y puertos.
- `src/core/infrastructure/`: adaptadores, descargas y operaciones de archivos.
- `src/ui_desktop/`: interfaz de escritorio.
- `src/core/tests/`: pruebas automatizadas.

El alcance de la versión 1.1.0 es la aplicación de escritorio. Las pruebas y experimentos de otras interfaces no forman parte del lanzamiento.

## Historial y dependencias

- [Historial de cambios](CHANGELOG.md)
- [Guía de lanzamiento](docs/RELEASE.md)

Los componentes de terceros conservan sus respectivas licencias. El instalador público no contiene los binarios de FFmpeg ni Deno; estos se obtienen directamente de los proveedores. Revisar las licencias y avisos de todos los componentes incluidos antes de publicar.
