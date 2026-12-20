from __future__ import annotations

import random
from dataclasses import dataclass, field

from Code.PathTo2000 import Data2000, Miniatures
from Code.PathTo2000.CellState import CellState
from Code.PathTo2000.TransportInventory import TransportInventory
from Code.PathTo2000.Patches import PATHTO2000_VERSION

BOARD_CELLS = 64
TOTAL_TASKS = BOARD_CELLS
TAMER_TASKS_PER_LEVEL = 6
MINIATURE_TASKS_PER_LEVEL = Miniatures.MINIATURES_PER_LEVEL
UNSCRAMBLE_MOVES_TASKS_PER_LEVEL = 8
INITIAL_CREDITS = 10  # da para las primeras casillas; el resto se gana en la gasolinera
PLAYS_PER_LEVEL = BOARD_CELLS - 2 - TAMER_TASKS_PER_LEVEL - MINIATURE_TASKS_PER_LEVEL
REGULAR_TASKS_PER_LEVEL = BOARD_CELLS - 2
TACTICS_PER_LEVEL = 300
TASK_TYPE_PLAY = "T1"
TASK_TYPE_REPLAY = "T2"
TASK_TYPE_TAMER = "T3"
TASK_TYPE_MINIATURE = "T4"
TASK_TYPE_COORDINATES = "T5"
TASK_TYPE_WRITING_DOWN = "T6"
TASK_TYPE_ENDING = "T7"
TASK_TYPE_UNSCRAMBLE_MOVES = "T8"
TASK_TYPE_TURN_ON_LIGHTS = "T9"
TASK_TYPE_EXIT_WHITE = "exit_white"
TASK_TYPE_EXIT_BLACK = "exit_black"

# Agrupaciones de tipos: se usan para decidir qué celdas siguen abiertas y qué iconos mostrar
PLAY_TYPES = (TASK_TYPE_PLAY, TASK_TYPE_REPLAY)
ACTIVITY_TYPES = (
    TASK_TYPE_TAMER,
    TASK_TYPE_MINIATURE,
    TASK_TYPE_COORDINATES,
    TASK_TYPE_WRITING_DOWN,
    TASK_TYPE_ENDING,
    TASK_TYPE_UNSCRAMBLE_MOVES,
    TASK_TYPE_TURN_ON_LIGHTS,
)
REGULAR_TYPES = PLAY_TYPES + ACTIVITY_TYPES
EXIT_TYPES = (TASK_TYPE_EXIT_WHITE, TASK_TYPE_EXIT_BLACK)
UNSCRAMBLE_MOVES_TASKS_BY_LEVEL = {
    level: (4 if level == 1 else UNSCRAMBLE_MOVES_TASKS_PER_LEVEL) for level in range(1, 7)
}
UNSCRAMBLE_MOVES_BY_LEVEL = {level: level + 1 for level in range(1, 7)}
OPENING_TASK_SEED = 0x0A3E71
COORDINATES_TASKS_PER_LEVEL = {1: 4, 2: 4, 3: 3, 4: 3, 5: 2, 6: 2}
COORDINATES_TIME_LIMIT = 30
COORDINATES_MINIMUM_HITS = {1: 8, 2: 12, 3: 14, 4: 16, 5: 18, 6: 20}
WRITING_DOWN_TASKS_PER_LEVEL = {1: 0, 2: 4, 3: 4, 4: 4, 5: 3, 6: 3}
WRITING_DOWN_TASKS_BY_SIDE = {2: (3, 1), 3: (2, 2), 4: (2, 2), 5: (2, 1), 6: (2, 1)}
WRITING_DOWN_MAX_ERRORS = {1: 3, 2: 2, 3: 1, 4: 0, 5: 0, 6: 0}
TURN_ON_LIGHTS_TASKS_PER_LEVEL = {level: 3 for level in range(1, 7)}
TURN_ON_LIGHTS_POSITIONS_PER_TASK = {1: 12, 2: 12, 3: 18, 4: 18, 5: 24, 6: 24}
TURN_ON_LIGHTS_MAX_ERRORS = {level: None for level in range(1, 7)}
TURN_ON_LIGHTS_MAX_HINTS = {level: None for level in range(1, 7)}
TURN_ON_LIGHTS_CREDITS_REWARD = {1: 12, 2: 12, 3: 18, 4: 18, 5: 24, 6: 24}

TAMER_TESTS = {
    "by_default": 1,
    "a1": 4,
    "e4": 5,
    "pawns": 2,
    "levitt": 3,
}
TAMER_LEVEL_SETTINGS = {
    1: {"counts": {"by_default": 6}, "hints": 3, "extra_moves": 4},
    2: {"counts": {"by_default": 3, "a1": 2, "e4": 1}, "hints": 2, "extra_moves": 3},
    3: {"counts": {"by_default": 2, "a1": 1, "e4": 1, "pawns": 2}, "hints": 1, "extra_moves": 2},
    4: {"counts": {"e4": 2, "pawns": 2, "levitt": 2}, "hints": 1, "extra_moves": 2},
    5: {"counts": {"pawns": 3, "levitt": 3}, "hints": 1, "extra_moves": 1},
    6: {"counts": {"pawns": 2, "levitt": 4}, "hints": 1, "extra_moves": 0},
}


@dataclass
class Campaign:
    level_index: int = 1
    seed: int = 0
    pathto2000_version: str | None = None
    current_elo: int = 0
    min_elo: int = 0
    max_elo: int = 0
    white_exit_unlocked: bool = False
    black_exit_unlocked: bool = False
    inventory: TransportInventory = field(default_factory=TransportInventory)
    tasks: dict = field(default_factory=dict)
    current_position: int = 0
    current_task_id: str | None = None
    completed_tasks: set = field(default_factory=set)
    white_exit: int | None = None
    black_exit: int | None = None
    tactic_repetitions: dict[str, int] = field(default_factory=dict)
    tactic_ids: list[int] = field(default_factory=list)
    tactic_records: list[tuple[int, str, bytes, str]] = field(default_factory=list)
    tactic_order: list[int] = field(default_factory=list)

    def __post_init__(self):
        if not self.seed:
            import secrets

            self.seed = secrets.randbits(32)
        if not self.tasks:
            self.pathto2000_version = PATHTO2000_VERSION
        level = self.band_for_level(self.level_index)
        self.min_elo, self.max_elo = level
        if not self.current_elo:
            self.current_elo = self.min_elo
        if not self.tasks:
            self.build_default()

    @staticmethod
    def band_for_level(level_index: int) -> tuple[int, int]:
        levels = Data2000.get_levels()
        index = max(1, min(int(level_index), len(levels))) - 1
        level = levels[index]
        return level.minimum_elo, level.maximum_elo

    def build_default(self, reset_inventory=True) -> None:
        # Import local: CampaignBuild importa las constantes de este módulo.
        from Code.PathTo2000.CampaignBuild import build_default

        build_default(self, reset_inventory)

    def ensure_tactics_selected(self) -> bool:
        if self.tactic_records:
            return True
        level = Data2000.get_level(self.level_index)
        if self.tactic_ids:
            selected = level.get_tactics_by_ids(self.tactic_ids)
        else:
            selected = level.sample_tactics(TACTICS_PER_LEVEL)
            if selected:
                self.tactic_ids = [record_id for record_id, *_ in selected]
        if not selected:
            return False
        self.tactic_records = selected
        return True

    def next_active_cell(self) -> int | None:
        best_cell = None
        best_order = None
        for cell_id, task in self.tasks.items():
            if task.task_type not in PLAY_TYPES or task.solved:
                continue
            order = int(task.metadata.get("play_order", 1 << 30))
            if best_order is None or order < best_order:
                best_order = order
                best_cell = cell_id
        return best_cell

    def has_pending_regular_tasks(self) -> bool:
        return any(not task.solved and task.task_type in REGULAR_TYPES for task in self.tasks.values())

    def exit_unlocked(self) -> bool:
        return self.white_exit is not None and self.black_exit is not None

    def _ensure_exit_tasks(self) -> None:
        exit_tasks = [
            task for task in self.tasks.values() if task.task_type in EXIT_TYPES
        ]
        if (
                self.white_exit is not None
                and self.black_exit is not None
                and self.tasks.get(self.white_exit, None) is not None
                and self.tasks.get(self.black_exit, None) is not None
                and len(exit_tasks) == 2
        ):
            return

        for task in exit_tasks:
            self.tasks.pop(task.cell_id, None)

        free_cells = sorted(set(range(BOARD_CELLS)) - self.tasks.keys())
        if len(free_cells) != 2:
            raise ValueError(f"Expected two cells for final tasks, got {len(free_cells)}")

        random.Random(self.seed ^ 0xFA17).shuffle(free_cells)
        self.white_exit, self.black_exit = free_cells
        self.tasks[self.white_exit] = CellState(
            cell_id=self.white_exit,
            task_key="exit_white",
            task_type=TASK_TYPE_EXIT_WHITE,
            status="pending",
            metadata={"side": True},
        )
        self.tasks[self.black_exit] = CellState(
            cell_id=self.black_exit,
            task_key="exit_black",
            task_type=TASK_TYPE_EXIT_BLACK,
            status="pending",
            metadata={"side": False},
        )

    def solved_tasks_count(self) -> int:
        return sum(1 for task in self.tasks.values() if task.solved)

    def update_exit_unlocks(self) -> None:
        if not self.has_pending_regular_tasks():
            self._ensure_exit_tasks()
        unlocked = self.exit_unlocked()
        self.white_exit_unlocked = unlocked
        self.black_exit_unlocked = unlocked

    def mark_solved(self, cell_id: int) -> None:
        task = self.tasks.get(int(cell_id))
        if task is None:
            return
        task.solved = True
        task.status = "solved"
        self.completed_tasks.add(int(cell_id))
        self.update_exit_unlocks()

    def to_dict(self) -> dict:
        return {
            "level_index": self.level_index,
            "seed": self.seed,
            "pathto2000_version": self.pathto2000_version,
            "current_elo": self.current_elo,
            "min_elo": self.min_elo,
            "max_elo": self.max_elo,
            "white_exit_unlocked": self.white_exit_unlocked,
            "black_exit_unlocked": self.black_exit_unlocked,
            "inventory": self.inventory.to_dict() if isinstance(self.inventory, TransportInventory) else self.inventory,
            "tasks": {str(cid): task.to_dict() for cid, task in sorted(self.tasks.items())},
            "current_position": self.current_position,
            "current_task_id": self.current_task_id,
            "completed_tasks": sorted(int(x) for x in self.completed_tasks),
            "white_exit": self.white_exit,
            "black_exit": self.black_exit,
            "tactic_repetitions": self.tactic_repetitions,
            "tactic_ids": self.tactic_ids,
            "tactic_records": self.tactic_records,
            "tactic_order": self.tactic_order,
        }

    @classmethod
    def from_dict(cls, data) -> Campaign:
        data = data or {}
        inventory = data.get("inventory")
        if isinstance(inventory, dict):
            inventory = TransportInventory.from_dict(inventory)
        elif not isinstance(inventory, TransportInventory):
            inventory = TransportInventory()

        tasks = {}
        for value in (data.get("tasks") or {}).values():
            cell = CellState.from_dict(value)
            tasks[int(cell.cell_id)] = cell

        white_exit = data.get("white_exit")
        black_exit = data.get("black_exit")
        campaign = cls(
            level_index=int(data.get("level_index", 1) or 1),
            seed=int(data.get("seed", 0) or 0),
            pathto2000_version=data.get("pathto2000_version"),
            current_elo=int(data.get("current_elo", 0) or 0),
            min_elo=int(data.get("min_elo", 0) or 0),
            max_elo=int(data.get("max_elo", 0) or 0),
            white_exit_unlocked=bool(data.get("white_exit_unlocked", False)),
            black_exit_unlocked=bool(data.get("black_exit_unlocked", False)),
            inventory=inventory,
            tasks=tasks,
            current_position=int(data.get("current_position", 0) or 0),
            current_task_id=data.get("current_task_id"),
            completed_tasks={int(x) for x in data.get("completed_tasks") or []},
            white_exit=int(white_exit) if white_exit is not None else None,
            black_exit=int(black_exit) if black_exit is not None else None,
            tactic_repetitions={
                str(key): max(0, int(value or 0)) for key, value in (data.get("tactic_repetitions") or {}).items()
            },
            tactic_ids=list(dict.fromkeys(int(record_id) for record_id in data.get("tactic_ids") or [])),
            tactic_records=[
                (int(record_id), str(fen), game_data, str(event))
                for record_id, fen, game_data, event in data.get("tactic_records") or []
            ],
            tactic_order=[int(record_id) for record_id in data.get("tactic_order") or []],
        )
        return campaign
