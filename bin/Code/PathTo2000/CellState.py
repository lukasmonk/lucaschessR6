from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class CellState:
    cell_id: int
    task_key: str = "empty"
    task_type: str = "empty"
    status: str = "pending"
    attempts: int = 0
    solved: bool = False
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "cell_id": self.cell_id,
            "task_key": self.task_key,
            "task_type": self.task_type,
            "status": self.status,
            "attempts": self.attempts,
            "solved": self.solved,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict) -> CellState:
        # Las claves antiguas (hidden, k30_pending_elo, last_decision) se ignoran.
        return cls(
            cell_id=int(data.get("cell_id", 0)),
            task_key=data.get("task_key", "empty"),
            task_type=data.get("task_type", "empty"),
            status=data.get("status", "pending"),
            attempts=int(data.get("attempts", 0)),
            solved=bool(data.get("solved", False)),
            metadata=dict(data.get("metadata") or {}),
        )
