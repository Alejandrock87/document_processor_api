from abc import ABC, abstractmethod


class BaseExtractor(ABC):
    @abstractmethod
    def extract(self, path: str, options: dict | None = None) -> dict:
        raise NotImplementedError
