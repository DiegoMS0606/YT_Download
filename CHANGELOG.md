# Historial de cambios

## 1.1.0 (2026-12-08)

### Corregido
- Descarga de audio MP3 con portada integrada y metadatos.
- No se informa de una descarga exitosa si falla la descarga o el procesamiento.
- Manejo de archivos temporales y reintentos ante bloqueos de archivos en Windows.
- Mensajes claros para enlaces no compatibles y otros errores.

### Mejorado
- Separación de dominio, casos de uso, infraestructura e interfaz de escritorio.
- Procesamiento resiliente con FFmpeg para audio, video, carátulas y metadatos.
- Progreso de descarga y manejo de tareas sin bloquear la interfaz.
- El actualizador solo notifica versiones estables superiores y permite abrir GitHub Releases con consentimiento.

### Distribución
- Instalador público Windows x64: descarga FFmpeg 9.1 Essentials, FFprobe y Deno 2.9.8 desde sus proveedores y verifica SHA-256. Incluye Python y los recursos EJS. Requiere Internet durante la instalación.
- Modalidad local sin conexión disponible para desarrollo y uso personal.
- Compilación automatizada mediante PyInstaller e Inno Setup.
- Registro de dependencias del build y hash SHA-256 del instalador.
- Instalador en español, identidad de instalación conservada.

### Validación
- Pruebas automatizadas aprobadas durante la compilación pública, incluidas las seis pruebas añadidas para verificación de dependencias y selección de FFmpeg.
- Instalador público compilado e instalado; FFmpeg, FFprobe y Deno comprobados desde la instalación.
- Descargas MP3 y MP4, rechazo de URL incompatible y arranque de la aplicación instalada confirmados por el responsable del proyecto.
- La comprobación en un equipo Windows limpio independiente y el seguimiento de las obligaciones de redistribución anteriores quedan documentados en la guía de lanzamiento.
