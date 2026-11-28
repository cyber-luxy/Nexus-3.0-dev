from abc import ABC, abstractmethod


class BaseProvider(ABC):
    name = "base"
    capabilities = []

    @abstractmethod
    def is_available(self):
        """Informa se o provedor está configurado e disponível."""
        raise NotImplementedError

    @abstractmethod
    def generate(self, **kwargs):
        """Executa uma operação oferecida pelo provedor."""
        raise NotImplementedError
