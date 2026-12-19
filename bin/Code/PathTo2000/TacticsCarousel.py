from __future__ import annotations

from dataclasses import dataclass, field

FAILURE_ADVANCE = 10


@dataclass
class CarouselItem:
    fen: str
    game_data: bytes
    event: str = ""
    record_id: int = -1
    repetitions: int = 0
    solved: bool = False
    points: float = 0.0

    @property
    def key(self) -> str:
        return f"{self.fen}|{self.record_id}"

    @property
    def contribution(self) -> float:
        return self.points


@dataclass
class TacticsCarousel:
    """Carrusel ordenado: fallar desplaza diez posiciones y acertar manda al final.

    Cada acierto aporta 1 / (repeticiones anteriores + 1). Los fallos no aportan.
    """

    items: list[CarouselItem] = field(default_factory=list)
    queue: list[int] = field(default_factory=list)
    repetition_counts: dict[str, int] = field(default_factory=dict)
    attempt_count: int = 0
    visit_limit: int = 0
    successful_count: int = 0

    @classmethod
    def from_tactics(cls, tactics, repetition_counts=None, order_ids=None, visit_limit=None) -> TacticsCarousel:
        """Tactics may be (fen, game_data, event) or (record_id, fen, game_data, event)."""
        repetition_counts = repetition_counts if repetition_counts is not None else {}
        items = []
        for index, tactic in enumerate(tactics):
            if len(tactic) == 4:
                record_id, fen, game_data, event = tactic
            else:
                fen, game_data, event = tactic
                record_id = index
            items.append(
                CarouselItem(
                    fen=fen,
                    game_data=game_data,
                    event=event or "",
                    record_id=record_id,
                    repetitions=max(0, int(repetition_counts.get(f"{fen}|{record_id}", 0))),
                )
            )

        indices_by_id = {item.record_id: index for index, item in enumerate(items)}
        queue = []
        queued_indices = set()
        for record_id in order_ids or ():
            index = indices_by_id.get(record_id)
            if index is not None and index not in queued_indices:
                queue.append(index)
                queued_indices.add(index)
        queue.extend(index for index in range(len(items)) if index not in queued_indices)
        visit_limit = len(items) if visit_limit is None else min(len(items), max(0, visit_limit))
        return cls(
            items=items,
            queue=queue,
            repetition_counts=repetition_counts,
            visit_limit=visit_limit,
        )

    def __len__(self) -> int:
        return len(self.items)

    @property
    def remaining(self) -> int:
        return max(0, self.visit_limit - self.attempt_count)

    @property
    def solved_count(self) -> int:
        return self.successful_count

    def is_finished(self) -> bool:
        return self.attempt_count >= self.visit_limit or not self.queue

    def current(self) -> CarouselItem | None:
        if not self.queue:
            return None
        return self.items[self.queue[0]]

    def fail_current(self) -> CarouselItem | None:
        """Registra el fallo y desplaza la táctica diez posiciones en la lista."""
        if not self.queue:
            return None
        idx = self.queue.pop(0)
        item = self.items[idx]
        item.repetitions = max(item.repetitions, self.repetition_counts.get(item.key, 0))
        self._record_attempt(item)
        self.queue.insert(min(FAILURE_ADVANCE, len(self.queue)), idx)
        return item

    def solve_current(self) -> tuple[CarouselItem, float] | None:
        """Registra el acierto, manda la táctica al final y devuelve su aportación."""
        if not self.queue:
            return None
        idx = self.queue.pop(0)
        item = self.items[idx]
        item.repetitions = max(item.repetitions, self.repetition_counts.get(item.key, 0))
        item.solved = True
        contribution = 1.0 / (item.repetitions + 1)
        item.points += contribution
        self._record_attempt(item)
        self.successful_count += 1
        self.queue.append(idx)
        return item, contribution

    def ordered_record_ids(self) -> list[int]:
        return [self.items[index].record_id for index in self.queue]

    def _record_attempt(self, item: CarouselItem) -> None:
        item.repetitions += 1
        self.repetition_counts[item.key] = item.repetitions
        self.attempt_count += 1

    def total_points(self) -> int:
        """Suma de aportaciones truncada al entero."""
        return int(self.total_points_exact() + 1e-12)

    def total_points_exact(self) -> float:
        return sum(item.contribution for item in self.items)
