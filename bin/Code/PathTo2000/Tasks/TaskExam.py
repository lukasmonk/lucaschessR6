from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import Code
from Code.Base.Constantes import ST_ENDGAME
from Code.PathTo2000 import Data2000, ManagerGasStation, TacticsCarousel
from Code.QT import QTMessages

TACTICS_PER_LEVEL = 2


@dataclass
class _ExamSession:
    tactic_records: list[tuple[int, str, bytes, str]]
    tactic_repetitions: dict[str, int] = field(default_factory=dict)
    tactic_order: list[int] = field(default_factory=list)


def select_exam_tactics() -> tuple[list[tuple[int, str, bytes, str]], dict[int, int]]:
    records = []
    tactic_levels = {}
    for level in Data2000.get_levels():
        picked = level.sample_tactics(TACTICS_PER_LEVEL)
        if len(picked) < TACTICS_PER_LEVEL:
            raise ValueError(
                f"Placement exam needs {TACTICS_PER_LEVEL} tactics for level {level.number}; found {len(picked)}"
            )
        for _, fen, game_data, event in picked:
            record_id = len(records)
            records.append((record_id, fen, game_data, event))
            tactic_levels[record_id] = level.number

    return records, tactic_levels


def calculate_exam_level(outcomes: dict[int, bool], tactic_levels: dict[int, int]) -> int:
    """Nivel tope: el anterior al primero cuyas dos tácticas se fallan; sin fallos dobles, el máximo."""
    failed_by_level: dict[int, int] = {}
    for record_id, solved in outcomes.items():
        if not solved:
            level = tactic_levels[record_id]
            failed_by_level[level] = failed_by_level.get(level, 0) + 1
    for level in sorted(failed_by_level):
        if failed_by_level[level] >= TACTICS_PER_LEVEL:
            return max(1, level - 1)
    return len(Data2000.get_levels())


class ManagerExam(ManagerGasStation.ManagerGasStation):
    activity_title = "Placement exam"
    tactics_per_visit = TACTICS_PER_LEVEL * len(Data2000.get_levels())

    def start(self, on_exam_complete: Callable[[int | None], None]) -> None:
        with QTMessages.working(None):
            records, self.tactic_levels = select_exam_tactics()
            self.outcomes: dict[int, bool] = {}
            self.on_exam_complete: Callable[[int | None], None] = on_exam_complete
            self.exam_finished = False
        super().start(_ExamSession(records))

    def _progress_label(self) -> str:
        conquered = max((self.tactic_levels[r] for r, ok in self.outcomes.items() if ok), default=0)
        return f"{_('Level')} {conquered}"

    def _remove_from_queue(self, item: TacticsCarousel.CarouselItem) -> None:
        if self.carousel is None:
            return
        index = self.carousel.items.index(item)
        self.carousel.queue[:] = [queued for queued in self.carousel.queue if queued != index]

    def _record_outcome(self, item: TacticsCarousel.CarouselItem, solved: bool) -> None:
        self.outcomes[item.record_id] = solved
        self._remove_from_queue(item)
        level = self.tactic_levels[item.record_id]
        if solved:
            # Un acierto conquista el nivel: se salta la otra táctica del nivel y se pasa al siguiente
            skipped = {r for r, lvl in self.tactic_levels.items() if lvl == level and r != item.record_id}
            self.carousel.queue[:] = [
                idx for idx in self.carousel.queue if self.carousel.items[idx].record_id not in skipped
            ]
        else:
            failed = sum(
                1 for record_id, ok in self.outcomes.items() if not ok and self.tactic_levels[record_id] == level
            )
            if failed >= TACTICS_PER_LEVEL:
                self._complete_exam()

    def _mark_current_tactic_failed(self) -> None:
        if self.current_tactic_failed or self.carousel is None:
            return
        item = self.carousel.current()
        super()._mark_current_tactic_failed()
        if item is not None:
            self._record_outcome(item, False)

    def _advance_after_invalid_move(self) -> None:
        if not getattr(self, "exam_finished", False):
            self._show_current()

    def _show_tactic_completed(self) -> None:
        item = getattr(self, "active_tactic", None)
        if item is not None and item.record_id not in self.outcomes:
            self._record_outcome(item, not self.current_tactic_failed)
        super()._show_tactic_completed()

    def _visit_finished(self) -> None:
        self._complete_exam()

    def _complete_exam(self) -> None:
        if self.exam_finished:
            return
        level = calculate_exam_level(self.outcomes, self.tactic_levels)
        self.set_label1("")
        self.set_label2("")
        QTMessages.message_bold(
            self.main_window,
            _("Exam completed") + f": {_('Level')} {level}",
        )
        self._finish_exam(level)

    def finish_visit(self, points: float = 0) -> None:
        if self.carousel is not None and self.carousel.is_finished():
            self._complete_exam()
        else:
            self._finish_exam(None)

    def _finish_exam(self, level: int | None) -> None:
        if self.exam_finished:
            return
        self.exam_finished = True
        self.state = ST_ENDGAME
        self.disable_all()
        self.procesador.start()
        self.on_exam_complete(level)


def launch_exam(on_exam_complete: Callable[[int | None], None]) -> None:
    manager = ManagerExam(Code.procesador)
    Code.procesador.manager = manager
    manager.start(on_exam_complete)
