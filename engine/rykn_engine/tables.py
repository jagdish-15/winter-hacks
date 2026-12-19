from typing import Protocol


class Tables(Protocol):
    def curve(self, month: int, hour_band: str, vis_band: str) -> dict: ...
    def model(self) -> dict: ...


class JsonTables:
    def __init__(self, path: str) -> None:
        self.path = path
