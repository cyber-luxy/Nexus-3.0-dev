
from core.providers.base import BaseProvider
from core.providers.cloudflare import CloudflareProvider
from core.providers.aihorde import AIHordeProvider


class ProviderRegistry:
    def __init__(self, auto_load=True):
        self._providers = {}

        if auto_load:
            self.load_defaults()

    def register(self, provider):
        if not isinstance(provider, BaseProvider):
            raise TypeError(
                "O provedor precisa herdar BaseProvider."
            )

        name = provider.name.strip().lower()

        if not name:
            raise ValueError("O provedor precisa ter um nome.")

        if name in self._providers:
            raise ValueError(
                f"Provedor '{name}' já registrado."
            )

        self._providers[name] = provider

    def load_defaults(self):
        horde = AIHordeProvider()

        if horde.is_available():
            self.register(horde)

        provider = CloudflareProvider()

        if provider.is_available():
            self.register(provider)

    def get(self, name):
        return self._providers.get(
            str(name).strip().lower()
        )

    def list_providers(self):
        return [
            {
                "name": provider.name,
                "capabilities": list(provider.capabilities),
                "available": provider.is_available(),
            }
            for provider in self._providers.values()
        ]

    def find_by_capability(self, capability):
        capability = str(capability).strip().lower()

        return [
            provider
            for provider in self._providers.values()
            if capability in provider.capabilities
            and provider.is_available()
        ]
