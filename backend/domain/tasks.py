from datetime import date

from core.errors import DomainError
from domain.surveys import calculate


def run(conn, kind, payload):
    if kind == "reflection_survey":
        return calculate(conn, date.fromisoformat(payload["day"]), payload["threshold"])
    raise DomainError(400, "Unsupported task kind")
