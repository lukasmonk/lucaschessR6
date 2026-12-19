from __future__ import annotations

from dataclasses import dataclass

# Motivos por los que el tablero de la expedición rechaza un movimiento
REASON_INVALID_DESTINATION = "invalid_destination"
REASON_NO_CREDITS = "no_credits"
REASON_ILLEGAL_MOVE = "illegal_move"


@dataclass
class MoveOutcome:
    legal: bool
    destination_cell: int | None = None
    starts_activity: bool = False
    reason: str | None = None
