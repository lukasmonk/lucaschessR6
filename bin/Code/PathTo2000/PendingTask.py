"""Partida pendiente: qué tiene que lanzar el flujo cuando se cierra el tablero.

La ventana no lanza nada: construye un `PendingTask` con build_pending() y se
cierra. `Flow.py` decide después qué hacer en función de `task_type`.

Los parámetros de cada tarea son opcionales; cada lanzador solo lee los de su
propio `task_type` (ver TASK_STARTERS en Flow.py).
"""
from __future__ import annotations

from dataclasses import dataclass

from Code.PathTo2000.Campaign import (
    TASK_TYPE_COORDINATES,
    TASK_TYPE_ENDING,
    TASK_TYPE_MINIATURE,
    TASK_TYPE_REPLAY,
    TASK_TYPE_TAMER,
    TASK_TYPE_TURN_ON_LIGHTS,
    TASK_TYPE_UNSCRAMBLE_MOVES,
    TASK_TYPE_WRITING_DOWN,
)


@dataclass
class PendingTask:
    task_type: str
    # Situación de la partida: situation, level, elo, play_style, cell,
    # human_is_white y, si la tarea los trae, opening_moves. Se guarda en un adjorn.
    context: dict
    # Partida contra el motor
    engine_key: str = "k30"
    fen: str | None = None
    # Repetición de la partida perdida
    replay_game: bytes | None = None
    # Domador de caballos
    test: object = None
    max_hints: int | None = None
    extra_moves: int | None = None
    # Miniatura / transcripción
    record_id: int | None = None
    attempts_used: int = 0
    max_attempts: int | None = None
    side: bool | None = None
    max_errors: int | None = None
    # Coordenadas
    minimum_hits: int | None = None
    time_limit: int | None = None
    # Desordenar los movimientos
    move_count: int | None = None
    # Turn on the lights
    tactic_ids: list[int] | None = None
    credits_reward: int = 12
    tactic_count: int = 12


def _replay_params(meta, task):
    return {"replay_game": meta.get("replay_game")}


def _tamer_params(meta, task):
    return {"test": meta["test"], "max_hints": meta["max_hints"], "extra_moves": meta["extra_moves"]}


def _miniature_params(meta, task):
    return {"record_id": meta["record_id"], "attempts_used": task.attempts}


def _coordinates_params(meta, task):
    return {"minimum_hits": meta["minimum_hits"], "time_limit": meta["time_limit"]}


def _writing_down_params(meta, task):
    return {"record_id": meta["record_id"], "side": meta["side"], "max_errors": meta["max_errors"]}


def _unscramble_moves_params(meta, task):
    return {"move_count": meta["move_count"]}


def _turn_on_lights_params(meta, task):
    return {
        "tactic_ids": list(meta["tactic_ids"]),
        "max_errors": meta["max_errors"],
        "max_hints": meta["max_hints"],
        "credits_reward": meta["credits_reward"],
        "tactic_count": meta["tactic_count"],
    }


def _ending_params(meta, task):
    return {"fen": meta["fen"]}


# Un constructor de parámetros por tipo de tarea; los tipos de juego no están.
TASK_PARAMS = {
    TASK_TYPE_REPLAY: _replay_params,
    TASK_TYPE_TAMER: _tamer_params,
    TASK_TYPE_MINIATURE: _miniature_params,
    TASK_TYPE_COORDINATES: _coordinates_params,
    TASK_TYPE_WRITING_DOWN: _writing_down_params,
    TASK_TYPE_UNSCRAMBLE_MOVES: _unscramble_moves_params,
    TASK_TYPE_TURN_ON_LIGHTS: _turn_on_lights_params,
    TASK_TYPE_ENDING: _ending_params,
}


def build_pending(campaign, cell_id) -> PendingTask | None:
    """Lo que hay que lanzar al pisar `cell_id`, o None si la celda no tiene tarea."""
    task = campaign.tasks.get(int(cell_id))
    if task is None:
        return None
    cell_id = int(cell_id)

    meta = task.metadata
    is_exit = cell_id in (campaign.white_exit, campaign.black_exit)
    # Los retos finales se juegan contra el elo alto de la banda: ganados, acreditan el siguiente nivel
    elo = meta.get("elo") or (campaign.max_elo if is_exit else campaign.current_elo)
    context = {
        "situation": "exit" if is_exit else "mid",
        "level": campaign.level_index,
        "elo": int(elo),
        "play_style": str(meta.get("play_style") or "balanced"),
        "cell": int(cell_id),
        "human_is_white": bool(meta.get("side", True)),
    }
    if meta.get("opening_moves"):
        context["opening_moves"] = list(meta["opening_moves"])

    params = TASK_PARAMS.get(task.task_type, lambda _meta, _task: {})(meta, task)
    if task.task_type == TASK_TYPE_MINIATURE:
        from Code.PathTo2000 import Miniatures

        params["max_attempts"] = Miniatures.attempt_limit_for(campaign.level_index)
    return PendingTask(task_type=task.task_type, context=context, **params)
