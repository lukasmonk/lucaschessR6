"""Generación del contenido de una campaña: las celdas de un nivel.

Solo crea tareas nuevas. Reparar guardados viejos es cosa de CampaignMigrate.
Las constantes de niveles y tipos viven en Campaign.py, que es el modelo.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from Code.PathTo2000 import Data2000, Endgames, Miniatures, Openings2000
from Code.PathTo2000.Campaign import (
    BOARD_CELLS,
    COORDINATES_MINIMUM_HITS,
    COORDINATES_TASKS_PER_LEVEL,
    COORDINATES_TIME_LIMIT,
    INITIAL_CREDITS,
    OPENING_TASK_SEED,
    PLAY_TYPES,
    PLAYS_PER_LEVEL,
    REGULAR_TASKS_PER_LEVEL,
    TAMER_LEVEL_SETTINGS,
    TAMER_TESTS,
    TASK_TYPE_COORDINATES,
    TASK_TYPE_ENDING,
    TASK_TYPE_MINIATURE,
    TASK_TYPE_PLAY,
    TASK_TYPE_TAMER,
    TASK_TYPE_TURN_ON_LIGHTS,
    TASK_TYPE_UNSCRAMBLE_MOVES,
    TASK_TYPE_WRITING_DOWN,
    TURN_ON_LIGHTS_CREDITS_REWARD,
    TURN_ON_LIGHTS_MAX_ERRORS,
    TURN_ON_LIGHTS_MAX_HINTS,
    TURN_ON_LIGHTS_POSITIONS_PER_TASK,
    TURN_ON_LIGHTS_TASKS_PER_LEVEL,
    UNSCRAMBLE_MOVES_BY_LEVEL,
    UNSCRAMBLE_MOVES_TASKS_BY_LEVEL,
    WRITING_DOWN_MAX_ERRORS,
    WRITING_DOWN_TASKS_BY_SIDE,
    WRITING_DOWN_TASKS_PER_LEVEL,
)
from Code.PathTo2000.CellState import CellState
from Code.PathTo2000.TransportInventory import TransportInventory

OPENING_MAX_MOVES_BY_LEVEL = {1: 3, 2: 5, 3: 7, 4: 9, 5: 11, 6: None}


def opening_moves_for_level(level_index: int, opening: tuple[str, ...]) -> list[str]:
    maximum = OPENING_MAX_MOVES_BY_LEVEL.get(int(level_index))
    return list(opening if maximum is None else opening[:maximum])


def tamer_specs_for(level_index: int) -> list[tuple[str, int, int, int]]:
    level_index = max(1, min(int(level_index), len(TAMER_LEVEL_SETTINGS)))
    settings = TAMER_LEVEL_SETTINGS[level_index]
    return [
        (variant, TAMER_TESTS[variant], settings["hints"], settings["extra_moves"])
        for variant, count in settings["counts"].items()
        for _ in range(count)
    ]


def writing_down_specs_for(level_index: int, miniature_specs: list[dict]) -> list[dict]:
    white_count, black_count = WRITING_DOWN_TASKS_BY_SIDE.get(level_index, (0, 0))
    remaining = {True: white_count, False: black_count}
    selected = []
    for spec in miniature_specs:
        side = bool(spec["side"])
        if remaining[side]:
            selected.append(spec)
            remaining[side] -= 1
    if any(remaining.values()):
        raise ValueError(f"Not enough miniature games for writing-down tasks at level {level_index}")
    return selected


@dataclass
class _LevelContent:
    """Todo lo que hay que repartir entre las celdas de un nivel."""

    plays: list
    tamer: list
    miniature: list
    writing_down: list
    ending: list
    turn_on_lights: list
    counts: dict


def _level_content(campaign) -> _LevelContent:
    level = campaign.level_index
    coordinates_count = COORDINATES_TASKS_PER_LEVEL.get(level, 0)
    writing_down_count = WRITING_DOWN_TASKS_PER_LEVEL.get(level, 0)
    unscramble_count = UNSCRAMBLE_MOVES_TASKS_BY_LEVEL[level]
    ending = Endgames.select_for_level(level, campaign.seed)

    tol_count = TURN_ON_LIGHTS_TASKS_PER_LEVEL[level]
    tol_positions = TURN_ON_LIGHTS_POSITIONS_PER_TASK[level]
    tactic_ids = list(campaign.tactic_ids)
    rng_tactics = random.Random(campaign.seed ^ (0x54A8 + level))
    rng_tactics.shuffle(tactic_ids)
    turn_on_lights = []
    for start in range(0, tol_count * tol_positions, tol_positions):
        selected_ids = tactic_ids[start : start + tol_positions]
        if len(selected_ids) == tol_positions:
            turn_on_lights.append(selected_ids)

    plays_count = PLAYS_PER_LEVEL - unscramble_count - coordinates_count - writing_down_count - len(ending) - tol_count
    plays = Data2000.get_level(level).get_list_plays(plays_count)

    tamer = tamer_specs_for(level)
    miniature = Miniatures.select_for_level(level, campaign.seed)
    return _LevelContent(
        plays=plays,
        tamer=tamer,
        miniature=miniature,
        writing_down=writing_down_specs_for(level, miniature),
        ending=ending,
        turn_on_lights=turn_on_lights,
        counts={
            "tamer": len(tamer),
            "miniature": len(miniature),
            "unscramble_moves": unscramble_count,
            "coordinates": coordinates_count,
            "writing_down": writing_down_count,
            "ending": len(ending),
            "turn_on_lights": tol_count,
        },
    )


def _activity_by_order(rng: random.Random, counts: dict) -> dict:
    """Asigna a cada orden de juego el tipo de actividad que ocupa esa celda."""
    orders = rng.sample(range(REGULAR_TASKS_PER_LEVEL), sum(counts.values()))
    kinds = [kind for kind, amount in counts.items() for _ in range(amount)]
    rng.shuffle(kinds)
    return dict(zip(orders, kinds, strict=True))


def _new_play(cell_id, order, play_index, spec, _level):
    elo, side, play_style = spec
    return CellState(
        cell_id=cell_id,
        task_key=f"play_{play_index}",
        task_type=TASK_TYPE_PLAY,
        status="pending",
        metadata={"elo": int(elo), "side": bool(side), "play_style": play_style, "play_order": order},
    )


def _new_tamer(cell_id, order, spec, _level):
    variant, test, max_hints, extra_moves = spec
    return CellState(
        cell_id=cell_id,
        task_key=f"tamer_{order}",
        task_type=TASK_TYPE_TAMER,
        status="pending",
        metadata={
            "variant": variant,
            "test": test,
            "max_hints": max_hints,
            "extra_moves": extra_moves,
            "play_order": order,
        },
    )


def _new_miniature(cell_id, order, spec, _level):
    return CellState(
        cell_id=cell_id,
        task_key=f"miniature_{order}",
        task_type=TASK_TYPE_MINIATURE,
        status="pending",
        metadata={**spec, "play_order": order},
    )


def _new_unscramble_moves(cell_id, order, _spec, level):
    return CellState(
        cell_id=cell_id,
        task_key=f"unscramble_moves_{order}",
        task_type=TASK_TYPE_UNSCRAMBLE_MOVES,
        status="pending",
        metadata={"move_count": UNSCRAMBLE_MOVES_BY_LEVEL[level], "play_order": order},
    )


def _new_coordinates(cell_id, order, _spec, level):
    return CellState(
        cell_id=cell_id,
        task_key=f"coordinates_{order}",
        task_type=TASK_TYPE_COORDINATES,
        status="pending",
        metadata={
            "time_limit": COORDINATES_TIME_LIMIT,
            "minimum_hits": COORDINATES_MINIMUM_HITS[level],
            "play_order": order,
        },
    )


def _new_writing_down(cell_id, order, spec, level):
    return CellState(
        cell_id=cell_id,
        task_key=f"writing_down_{order}",
        task_type=TASK_TYPE_WRITING_DOWN,
        status="pending",
        metadata={
            "record_id": spec["record_id"],
            "side": spec["side"],
            "move_count": spec["move_count"],
            "max_errors": WRITING_DOWN_MAX_ERRORS[level],
            "play_order": order,
        },
    )


def _new_turn_on_lights(cell_id, order, tactic_ids, level):
    return CellState(
        cell_id=cell_id,
        task_key=f"turn_on_lights_{order}",
        task_type=TASK_TYPE_TURN_ON_LIGHTS,
        status="pending",
        metadata={
            "tactic_ids": list(tactic_ids),
            "max_errors": TURN_ON_LIGHTS_MAX_ERRORS[level],
            "max_hints": TURN_ON_LIGHTS_MAX_HINTS[level],
            "credits_reward": TURN_ON_LIGHTS_CREDITS_REWARD[level],
            "tactic_count": TURN_ON_LIGHTS_POSITIONS_PER_TASK[level],
            "play_order": order,
        },
    )


def _new_ending(cell_id, order, spec, _level):
    return CellState(
        cell_id=cell_id,
        task_key=f"ending_{order}",
        task_type=TASK_TYPE_ENDING,
        status="pending",
        metadata={**spec, "play_order": order},
    )


# Constructor por tipo de actividad; el juego normal no está (es el caso por defecto)
ACTIVITY_BUILDERS = {
    "tamer": _new_tamer,
    "miniature": _new_miniature,
    "unscramble_moves": _new_unscramble_moves,
    "coordinates": _new_coordinates,
    "writing_down": _new_writing_down,
    "ending": _new_ending,
    "turn_on_lights": _new_turn_on_lights,
}


class _SpecPool:
    """Consume especificaciones por tipo y lanza un error claro si faltan."""

    def __init__(self, content: _LevelContent, level: int) -> None:
        self._level = level
        self._iters = {
            "play": iter(content.plays),
            "tamer": iter(content.tamer),
            "miniature": iter(content.miniature),
            "writing_down": iter(content.writing_down),
            "ending": iter(content.ending),
            "turn_on_lights": iter(content.turn_on_lights),
        }
        self._play_index = 0

    def next_play(self, order: int):
        spec = self._next("play", order)
        index = self._play_index
        self._play_index += 1
        return index, spec

    def next_activity_spec(self, kind: str, order: int):
        if kind not in self._iters:
            return None
        return self._next(kind, order)

    def _next(self, kind: str, order: int):
        try:
            return next(self._iters[kind])
        except StopIteration as exc:
            raise RuntimeError(
                f"Not enough {kind} tasks to fill level {self._level} (missing at board order {order})"
            ) from exc


def _fill_cells(campaign, cells: list[int], content: _LevelContent, activity_by_order: dict) -> None:
    """Pone una tarea en cada una de las celdas regulares."""
    level = campaign.level_index
    pool = _SpecPool(content, level)

    for order, cell_id in enumerate(cells[:REGULAR_TASKS_PER_LEVEL]):
        kind = activity_by_order.get(order)
        if kind is None:
            play_index, play_spec = pool.next_play(order)
            task = _new_play(cell_id, order, play_index, play_spec, level)
        else:
            spec = pool.next_activity_spec(kind, order)
            task = ACTIVITY_BUILDERS[kind](cell_id, order, spec, level)

        campaign.tasks[cell_id] = task


def build_default(campaign, reset_inventory=True) -> None:
    """Rellena la campaña con el contenido por defecto de su nivel."""
    campaign.level_index = max(1, min(int(campaign.level_index), 6))
    campaign.min_elo, campaign.max_elo = campaign.band_for_level(campaign.level_index)
    campaign.current_elo = campaign.min_elo

    # Turn-on-lights tasks consume tactic IDs while the level content is built.
    # Select them before creating the default board, including for a new campaign.
    campaign.ensure_tactics_selected()

    if reset_inventory or not isinstance(campaign.inventory, TransportInventory):
        # Créditos de arranque para probar tareas sin pasar por la gasolinera.
        campaign.inventory = TransportInventory(credits=INITIAL_CREDITS, active="horse")

    campaign.tasks = {}
    rng = random.Random(campaign.seed)

    content = _level_content(campaign)
    cells = list(range(BOARD_CELLS))
    rng.shuffle(cells)
    _fill_cells(campaign, cells, content, _activity_by_order(rng, content.counts))

    assign_openings(campaign)
    campaign.completed_tasks = set()
    campaign.white_exit = None
    campaign.black_exit = None
    campaign.current_position = cells[REGULAR_TASKS_PER_LEVEL]
    campaign.current_task_id = None
    campaign.white_exit_unlocked = False
    campaign.black_exit_unlocked = False


def assign_openings(campaign) -> None:
    """Reparte aperturas por la mitad de las celdas de juego."""
    play_tasks = sorted(
        (task for task in campaign.tasks.values() if task.task_type in PLAY_TYPES),
        key=lambda task: int(task.metadata.get("play_order", -1)),
    )
    target_count = len(play_tasks) // 2
    existing_count = sum(bool(task.metadata.get("opening_moves")) for task in play_tasks)
    needed = max(0, target_count - existing_count)
    if not needed:
        return

    candidates = [task for task in play_tasks if task.task_type == TASK_TYPE_PLAY]
    candidates = [task for task in candidates if not task.metadata.get("opening_moves")]
    rng = random.Random(campaign.seed ^ OPENING_TASK_SEED ^ campaign.level_index)
    rng.shuffle(candidates)
    openings = Openings2000.openings_for_level(campaign.level_index)
    for task in candidates[:needed]:
        task.metadata["opening_moves"] = opening_moves_for_level(
            campaign.level_index,
            rng.choice(openings),
        )
