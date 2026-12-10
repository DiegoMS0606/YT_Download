# ui_desktop/ventanaMain.py

import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path
import sys
from updater import UpdateController
from .metadata_editor import MetadataEditor
from .download_service import download_for_desktop
from .system_utils import abrir_dir
import logging
import re
from queue import Empty, Queue
from version import VERSION
import threading


logger = logging.getLogger(__name__)


def format_download_error(error: Exception) -> str:
    """Elimina los códigos ANSI de consola antes de mostrar un error en Tk."""
    message = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", str(error)).strip()
    if "unsupported url:" in message.casefold():
        return "Error: El enlace no corresponde a un medio compatible."
    if not message:
        return "Error: No se pudo completar la descarga."
    return f"Error: {message}"

TIPO_VIDEO = "video"
TIPO_AUDIO = "audio"

class VentanaDownloader:
    def __init__(self):
        self.root = ctk.CTk()
        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")
        self.root.title("Downloader")
        self.root.geometry("480x480")
        self.root.minsize(480,480)
        self.root.maxsize(480,760)
        
        self.media_var = tk.StringVar(value=TIPO_VIDEO)
        self._download_active = False
        self._update_active = False
        self._metadata_active = False
        self._last_audio = None
        self._pending_audio = None
        self._metadata_editor = None
        self._update_controller = UpdateController(self)
        self._download_events = Queue()
        self._crear_widgets()
        self.root.protocol("WM_DELETE_WINDOW", self._cerrar)
        
    
    def _crear_widgets(self):
        main_frame = self._crear_frame(self.root, 450, 450)
        main_frame.pack(fill="both", expand=True, padx=15, pady=15)
        self._main_frame = main_frame
        version_label = ctk.CTkLabel(master=main_frame, text=f"Versión: {VERSION}", fg_color="transparent")
        version_label.pack(side="bottom", pady=5)
        
        self._solicitar_link(main_frame)
        self._opcion_box(main_frame)
        self._box_descarga(main_frame)
        self._add_progress_bar(main_frame)
        self._add_message_label(main_frame)
        tools_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        tools_frame.pack(pady=5)
        self.btn_metadata = ctk.CTkButton(
            tools_frame, text="Editar archivo MP3", command=self._editar_metadata)
        self.btn_metadata.pack(side="left", padx=5)
        self.btn_update = ctk.CTkButton(
            tools_frame, text="Buscar actualización",
            command=lambda: self._buscar_actualizacion(manual=True))
        self.btn_update.pack(side="left", padx=5)


    def _crear_frame(self, root, width, height):
        frame = ctk.CTkFrame(master=root, width=width, height=height,fg_color="transparent")
        frame.pack_propagate(False)
        return frame
    
    def _label(self, root, txt):
        label = ctk.CTkLabel(master=root, text=txt, fg_color="transparent")
        label.pack()
        return label
    
        
    def _solicitar_link(self, main):
        frameSL = self._crear_frame(main,450,70)
        frameSL.pack(pady=5)
        self._label(frameSL, 'Ingresa el link:')
        self._url_entry = ctk.CTkEntry(master=frameSL, width=430, height=40)
        self._url_entry.pack(pady=5)
    
    def _opcion_box(self, parent):
        frame_opciones = self._crear_frame(parent, 250, 40)
        frame_opciones.pack(pady=5)

        radio_audio = ctk.CTkRadioButton(master=frame_opciones, text="Audio", variable=self.media_var, value=TIPO_AUDIO)
        radio_audio.pack(side=ctk.LEFT, padx=5, pady=5)

        radio_video = ctk.CTkRadioButton(master=frame_opciones, text="Video", variable=self.media_var, value=TIPO_VIDEO)
        radio_video.pack(side=ctk.RIGHT, padx=5, pady=5)
    
    def _crear_radio(self, parent, texto, valor, col):
        frame = self._crear_frame(parent, 80, 35)
        frame.grid(row=0, column=col, padx=10)
        radio = ctk.CTkRadioButton(master=frame, text=texto, variable=self.media_var, value=valor)
        radio.pack(padx=5, pady=5, side=ctk.LEFT)
    
    def obtener_seleccion(self):
        return self.media_var.get()
    
    def _box_descarga(self, parent):
        frame_btn = self._crear_frame(parent, 430, 60)
        frame_btn.pack(pady=10)
        frame_btn.grid_columnconfigure(0, weight=1)
        frame_btn.grid_columnconfigure(1, weight=1)
        
        self.btn_descarga = ctk.CTkButton(master=frame_btn, text="Descargar", command=self._iniciar_descarga)
        self.btn_descarga.grid(row=0, column=0, padx=10)
        
        btn_carpeta = ctk.CTkButton(master=frame_btn, text="Carpeta de descarga",
                                    command=lambda: abrir_dir(self.obtener_seleccion()))
        btn_carpeta.grid(row=0, column=1, padx=10)
    
    # --- Barra de progreso ---
    def _add_progress_bar(self, parent):
        self.progress_bar = ctk.CTkProgressBar(master=parent, width=430, height=20)
        self.progress_bar.pack(pady=10)
        self.progress_bar.set(0)
    
    
    # --- Label de mensajes ---
    def _add_message_label(self, parent):
        
        self.label_msg = ctk.CTkLabel(master=parent, text="", fg_color="transparent", wraplength=400, justify="center")
        self.label_msg.pack(pady=5)
    
    def update_message(self, text):
        if text in ("Descarga de audio completa (MP3)", "Descarga de video completa (MP4)"):
            color = "#1F6AA5"
        elif "Error" in text:
            color = "#FF0000"
        elif "ya existe" in text:
            color = "#FFA500"
        else:
            color = ("#202020", "#ffffff")

        fuente = ("Arial",14, "bold")
        self.label_msg.configure(text=text, text_color=color, font=fuente)
    
    def _iniciar_descarga(self):
        if self.is_busy():
            return

        # Leer los widgets únicamente desde el hilo principal de Tk.
        url = self._url_entry.get().strip()
        tipo = self.obtener_seleccion()
        if not url:
            self.update_message("Error: La URL está vacía")
            return

        if not self._confirm_discard_metadata():
            return

        self._hide_metadata()
        self._pending_audio = None
        self._download_active = True
        self._sync_controls()
        self.progress_bar.set(0)
        self.update_message(f"Preparando descarga de {tipo}...")

        try:
            threading.Thread(
                target=self._ejecutar_descarga,
                args=(url, tipo),
                name="downloader-fms",
                daemon=False,
            ).start()
        except Exception as error:
            self._finalizar_descarga(False, format_download_error(error))
            return

        self.root.after(80, self._procesar_eventos)

    def _ejecutar_descarga(self, url, tipo):
        # Este método no accede a widgets ni llama a root.after.
        try:
            download_for_desktop(
                url, tipo,
                on_progress=lambda value: self._download_events.put(
                    ("progress", value)
                ),
                on_published=lambda path: self._download_events.put(("published", (tipo, path))),
            )
        except FileExistsError:
            logger.warning("El archivo de destino ya existe", exc_info=True)
            self._download_events.put(
                ("error", "El archivo ya existe. No se ha sobrescrito.")
            )
        except Exception as error:
            logger.exception("Error en la descarga")
            self._download_events.put(("error", format_download_error(error)))
        else:
            logger.info("Descarga de %s completada", tipo)
            message = ("Descarga de audio completa (MP3)" if tipo == TIPO_AUDIO
                       else "Descarga de video completa (MP4)")
            self._download_events.put(("success", message))

    def _procesar_eventos(self):
        # Limitar la cantidad de eventos procesados por ciclo de Tk.
        for _ in range(200):
            try:
                event, value = self._download_events.get_nowait()
            except Empty:
                break

            if event == "progress":
                # El 100% solo se muestra al confirmar la publicación.
                value = max(0, min(99, value))
                self.progress_bar.set(value / 100)
                text = "Procesando archivo..." if value == 99 else f"Descargando... {value}%"
                self.update_message(text)
            elif event == "published":
                tipo, path = value
                if tipo == TIPO_AUDIO:
                    self._pending_audio = Path(path)
            elif event in ("success", "error"):
                self._finalizar_descarga(event == "success", value)
                return

        if self._download_active:
            self.root.after(80, self._procesar_eventos)

    def _finalizar_descarga(self, success, message):
        self._download_active = False
        self.progress_bar.set(1 if success else 0)
        self.update_message(message)
        self._sync_controls()
        audio = self._pending_audio
        self._pending_audio = None
        if success:
            self._url_entry.delete(0, "end")
            self._url_entry.focus_set()
            if audio is not None:
                self._last_audio = audio
                self._show_metadata(audio)

    def is_busy(self):
        return self._download_active or self._update_active or self._metadata_active

    def _sync_controls(self):
        state = "disabled" if self.is_busy() else "normal"
        self.btn_descarga.configure(state=state)
        self.btn_metadata.configure(state=state)
        self.btn_update.configure(state=state)
        self._url_entry.configure(state=state)
        if self._metadata_editor is not None:
            self._metadata_editor.set_enabled(not self.is_busy())

    def set_update_busy(self, busy):
        self._update_active = busy
        self._sync_controls()
        self.update_message("Descargando actualización..." if busy else "Listo.")

    def _buscar_actualizacion(self, manual=False):
        if not getattr(sys, "frozen", False):
            if manual:
                messagebox.showinfo("Actualizaciones",
                    "La instalación de versiones está disponible en la aplicación instalada.",
                    parent=self.root)
            return
        self._update_controller.start(manual=manual)

    def _confirm_discard_metadata(self):
        editor = self._metadata_editor
        return editor is None or not editor.is_dirty() or messagebox.askyesno(
            "Metadatos sin guardar", "¿Descartar los cambios sin guardar?",
            parent=self.root)

    def _editar_metadata(self):
        if self.is_busy():
            return
        options = {"parent": self.root, "title": "Seleccionar MP3",
                   "filetypes": [("Audio MP3", "*.mp3")]}
        if self._last_audio and self._last_audio.is_file():
            options.update(initialdir=str(self._last_audio.parent),
                           initialfile=self._last_audio.name)
        # Bloquear descargas/actualizaciones mientras el selector está abierto.
        self._metadata_active = True
        self._sync_controls()
        try:
            path = filedialog.askopenfilename(**options)
        except Exception as error:
            logger.exception("No se pudo seleccionar el MP3")
            messagebox.showerror("Editor MP3", str(error), parent=self.root)
            return
        finally:
            self._metadata_active = False
            self._sync_controls()
        if path and self._confirm_discard_metadata():
            self._show_metadata(Path(path))

    def _show_metadata(self, path):
        self._hide_metadata()
        self.root.geometry("480x720")
        try:
            self._metadata_editor = MetadataEditor(
                self._main_frame, path, self._metadata_busy, self._close_metadata)
            self._sync_controls()
        except Exception as error:
            self._metadata_active = False
            self.root.geometry("480x480")
            self._sync_controls()
            logger.exception("No se pudo abrir el editor")
            messagebox.showerror("Editor MP3", str(error), parent=self.root)

    def _metadata_busy(self, busy):
        self._metadata_active = busy
        self._sync_controls()

    def _hide_metadata(self):
        if self._metadata_editor is not None:
            self._metadata_editor.destroy()
            self._metadata_editor = None
            self.root.geometry("480x480")

    def _close_metadata(self):
        if not self.is_busy() and self._confirm_discard_metadata():
            self._hide_metadata()

    def _cerrar(self):
        if self.is_busy():
            self.update_message("Espera a que termine la operación antes de cerrar.")
            return
        if self._confirm_discard_metadata():
            self.root.destroy()

    # --- Iniciar GUI ---
    def run(self):
        self.root.mainloop()
    

if __name__ == "__main__":
    app = VentanaDownloader()
    app.run()