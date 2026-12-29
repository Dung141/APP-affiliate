from typing import Protocol


class ShopeeConnector(Protocol):
    """Interface used by the cashback service to create tracked links."""

    mode: str

    def create_link(self, url: str, tracking: str) -> str:
        ...


class MockProvider:
    mode = 'MOCK'

    def create_link(self, url: str, tracking: str) -> str:
        return 'MOCK-' + tracking  # not a clickable affiliate URL
