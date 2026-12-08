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
- Instalador Windows x64 con FFmpeg, FFprobe, Deno y recursos EJS incluidos.
- Compilación automatizada mediante PyInstaller e Inno Setup.
- Registro de dependencias del build y hash SHA-256 del instalador.
- Instalador en español, identidad de instalación conservada.

### Validación
- 234 pruebas automatizadas aprobadas en Windows.
- Descargas MP3 y MP4, rechazo de URL incompatible y arranque después de instalar confirmados.
- Pendientes de lanzamiento: verificar descargas desde la instalación final, probar en un Windows limpio y revisar licencias de redistribución.
