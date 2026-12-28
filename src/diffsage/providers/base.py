from abc import ABC, abstractmethod

from diffsage.models.provider import ProviderRequest, ProviderResponse, ServerStatus


class BaseProvider(ABC):
    @abstractmethod
    def generate(self, request: ProviderRequest) -> ProviderResponse: ...

    def server_status(self) -> ServerStatus | None:
        """Ask the server, without using a model, whether it is there and what it offers.
        None for a provider whose server is not the user's to run or choose."""

        return None
