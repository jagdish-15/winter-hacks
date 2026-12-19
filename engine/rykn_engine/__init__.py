from .tables import Tables


def compute_verdict(req: dict, conditions: dict, tables: Tables) -> dict:
    raise NotImplementedError


def replay_morning(date: str, metar: list, departures: list, tables: Tables) -> dict:
    raise NotImplementedError


__all__ = ["compute_verdict", "replay_morning", "Tables"]
