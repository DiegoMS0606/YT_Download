"""Editor MP3 integrado en la ventana principal; E/S fuera del hilo de Tk."""
import logging
import threading
from queue import Empty, Queue

import customtkinter as ctk

from core.infrastructure.mp3_metadata import FIELDS, read_metadata, save_metadata

logger = logging.getLogger(__name__)


class MetadataEditor:
    def __init__(self, parent, path, on_busy, on_close):
        self.path = path
        self.on_busy = on_busy
        self.events = Queue()
        self.busy = False
        self.enabled = True
        self.original = None
        self.frame = ctk.CTkFrame(parent)
        self.frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(self.frame, text="Metadatos MP3",
                     font=("Arial", 14, "bold")).grid(row=0, column=0, columnspan=2, pady=(8, 0))
        ctk.CTkLabel(self.frame, text=path.name, wraplength=400,
                     font=("Arial", 11)).grid(row=1, column=0, columnspan=2, padx=8, pady=(0, 5))
        self.entries = {}
        for row, (field, label) in enumerate(zip(FIELDS, ("Canción", "Artista", "Álbum")), 2):
            ctk.CTkLabel(self.frame, text=label).grid(row=row, column=0, padx=8, sticky="w")
            entry = ctk.CTkEntry(self.frame)
            entry.grid(row=row, column=1, sticky="ew", padx=(0, 8), pady=3)
            self.entries[field] = entry
        self.status = ctk.CTkLabel(self.frame, text="", wraplength=400)
        self.status.grid(row=5, column=0, columnspan=2, padx=8, pady=3)
        actions = ctk.CTkFrame(self.frame, fg_color="transparent")
        actions.grid(row=6, column=0, columnspan=2, pady=(0, 8))
        self.button = ctk.CTkButton(actions, text="Guardar cambios", command=self.save)
        self.button.pack(side="left", padx=5)
        self.close_button = ctk.CTkButton(actions, text="Cerrar editor", command=on_close)
        self.close_button.pack(side="left", padx=5)
        self.frame.pack(fill="x", pady=5)
        self.start("read", lambda: read_metadata(path))

    def values(self):
        return {field: entry.get() for field, entry in self.entries.items()}

    def is_dirty(self):
        return self.original is not None and self.values() != self.original

    def set_enabled(self, enabled):
        self.enabled = enabled
        editable = enabled and not self.busy and self.original is not None
        for entry in self.entries.values():
            entry.configure(state="normal" if editable else "disabled")
        self.button.configure(state="normal" if editable else "disabled")
        self.close_button.configure(state="normal" if enabled and not self.busy else "disabled")

    def start(self, event, operation):
        self.busy = True
        self.set_enabled(self.enabled)
        self.on_busy(True)
        self.status.configure(text="Procesando archivo...")
        def worker():
            try:
                self.events.put((event, operation()))
            except Exception as error:
                logger.exception("Error al editar metadatos")
                self.events.put(("error", str(error)))
        try:
            threading.Thread(target=worker, daemon=False).start()
        except Exception as error:
            self.events.put(("error", str(error)))
        self.frame.after(80, self.poll)

    def poll(self):
        try:
            event, value = self.events.get_nowait()
        except Empty:
            self.frame.after(80, self.poll)
            return
        self.busy = False
        if event == "read":
            for field, entry in self.entries.items():
                entry.configure(state="normal")
                entry.delete(0, "end")
                entry.insert(0, value[field])
            self.original = self.values()
            self.status.configure(text="Edita los campos que necesites.")
        elif event == "saved":
            self.original = value
            self.status.configure(text="Metadatos guardados correctamente.")
        else:
            self.status.configure(text="Error: " + value)
        self.set_enabled(self.enabled)
        self.on_busy(False)

    def save(self):
        if self.busy or not self.enabled or self.original is None:
            return
        values = self.values()
        def operation():
            save_metadata(self.path, values)
            return values
        self.start("saved", operation)

    def destroy(self):
        self.frame.destroy()
