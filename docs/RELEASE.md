# Compilación y lanzamiento de Downloader_FMS

## Entorno de compilación

Windows x64, Python 3.11 (entorno virtual en `env`), Deno, Inno Setup 6 y las dependencias de `requirements-desktop.txt`. Los binarios y DLL de FFmpeg se encuentran en `src/core/assets/ffmpeg/bin`; el icono en `src/core/assets/icon/icon.ico`.

Si el entorno actual ya pasó las pruebas, no actualizar paquetes innecesariamente. Para preparar un entorno nuevo, instalar las dependencias declaradas y revisar el registro de versiones del build validado.

## Edición pública (recomendada para GitHub Releases)

```powershell
& ".\build_desktop.ps1" -Public -IsccPath "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
```

Usar Inno Setup 6.7 o posterior. La compilación comprueba las dependencias
y sus archivos ZIP publicados, sin incluir FFmpeg ni Deno en el instalador.
En el momento de instalar, Inno Setup descarga sus versiones fijadas desde
los proveedores, verifica SHA-256 y extrae los archivos a rutas privadas
de la aplicación. Se requiere Internet durante la instalación; no es preciso
añadir las herramientas al PATH ni instalar Python. Si un proveedor retira
un archivo, será necesario actualizar las referencias y reconstruir.

- FFmpeg 9.1 Essentials x64 de GyanD.
- Deno 2.9.8 x64 de denoland.

El registro `public-dependencies.json` conserva URL, tamaño y SHA-256 de
cada archivo. El instalador queda en `dist/public-<version>-<fecha>-<hora>`.
No publicar la carpeta de compilación ni el instalador local anterior.

Para dejar de rastrear la antigua carpeta FFmpeg sin borrar los archivos
locales:

```powershell
git rm -r --cached -- src/core/assets/ffmpeg
```

Esto no elimina blobs presentes en el historial de Git ni resuelve
automáticamente obligaciones de publicaciones anteriores. Revisar esos
antecedentes por separado antes de distribuir públicamente.

## Generar el instalador local (sin conexión)

Desde la raíz del repositorio, en PowerShell:

```powershell
& ".\build_desktop.ps1" -IsccPath "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
```

Si las herramientas están en otra ubicación, utilizar los parámetros `-IsccPath` y `-DenoPath`.

El script prueba el código, genera la distribución, verifica sus binarios y recursos, compila el instalador y guarda el SHA-256. Cada compilación tiene una carpeta independiente en `dist/release-<version>-<fecha>-<hora>`.

## Lista de comprobación de lanzamiento

- [ ] Pruebas automatizadas aprobadas.
- [ ] La app compilada abre y muestra la versión de `src/version.py`.
- [ ] El instalador en español conserva la identidad Downloader_FMS.
- [ ] La aplicación instalada obtiene MP3 con portada y MP4 con audio.
- [ ] Los enlaces no compatibles producen un mensaje claro.
- [ ] La edición pública se instala con Internet en un Windows x64 limpio sin Python, Deno ni FFmpeg instalados previamente, y obtiene MP3 con portada y MP4 con audio.
- [ ] Se identifican los binarios y sus licencias exactas; se incluyen los avisos y se cumplen las obligaciones de redistribución, incluido el código fuente correspondiente cuando proceda.
- [ ] Revisar `git status --short`: no subir entornos, descargas, logs, archivos temporales ni builds al repositorio.
- [ ] Versionar la configuración de compilación (.spec, .iss, .ps1), el código fuente, las pruebas y documentación.
- [ ] Crear un commit y una etiqueta de Git que correspondan al mismo código compilado.
- [ ] Crear el lanzamiento en GitHub Releases con su instalador, notas y hash SHA-256.

## Actualizaciones

La versión 1.0.1 tiene un mecanismo de reemplazo automático del EXE que no es compatible con el nuevo instalador. Migrar manualmente a 1.1.0 antes de publicar una nueva versión estable.

Desde la 1.1.0, la aplicación avisa si existe una versión estable superior y abre la página de GitHub Releases tras la confirmación del usuario. El usuario descarga y ejecuta el instalador. No se reemplazan ejecutables automáticamente.

## Licencias y distribución

Antes de distribuir públicamente, comprobar las licencias de los componentes incluidos y conservar sus avisos. En particular, revisar la compilación concreta de FFmpeg mediante `ffmpeg -version` y `ffmpeg -L` y determinar cómo proporcionar el código fuente correspondiente según su licencia. No asumir que incluir únicamente LICENSE.txt basta para redistribuir.

Referencias:
- https://www.ffmpeg.org/legal.html
- https://github.com/yt-dlp/yt-dlp
- https://github.com/yt-dlp/ejs
- https://github.com/denoland/deno
