# core/domain/downloader_port.py

from abc import ABC, abstractmethod

class DownloaderPort(ABC):

    @abstractmethod
    def download(self, url:str , output: str, on_event=None):
        pass
