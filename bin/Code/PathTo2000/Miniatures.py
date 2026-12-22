from __future__ import annotations

import random
import sqlite3
from pathlib import Path

import Code

MINIATURES_PER_LEVEL = 6
LEVEL_MOVE_RANGES = {
    1: (4, 7),
    2: (8, 11),
    3: (12, 15),
    4: (16, 19),
    5: (20, 23),
    6: (24, 27),
}


def attempt_limit_for(level_index: int) -> int:
    if level_index <= 2:
        return 3
    if level_index <= 5:
        return 2
    return 1


def select_for_level(level_index: int, seed: int) -> list[dict]:
    minimum_moves, maximum_moves = LEVEL_MOVE_RANGES[level_index]
    candidates = _eligible_games(_database_path(), minimum_moves, maximum_moves)
    rng = random.Random(seed ^ 0xD33D ^ level_index)
    by_side = {
        True: [game for game in candidates if game["side"]],
        False: [game for game in candidates if not game["side"]],
    }

    white_count = MINIATURES_PER_LEVEL // 2
    black_count = MINIATURES_PER_LEVEL // 2
    if MINIATURES_PER_LEVEL % 2:
        if rng.choice((True, False)):
            white_count += 1
        else:
            black_count += 1

    selected = [
        game.copy() for game in rng.sample(by_side[True], white_count) + rng.sample(by_side[False], black_count)
    ]
    rng.shuffle(selected)
    return selected


def _database_path() -> str:
    from Code.SQL import UtilSQL

    path = Code.path_resource("IntFiles", "Routes", "PathTo2000", "Wall-Bill_minis.lcdb")
    # Se abre también en solo lectura (mode=ro), y en WAL eso crea -wal/-shm igualmente
    UtilSQL.ensure_rollback_journal(path)
    return path


def _eligible_games(path: str, minimum_moves: int, maximum_moves: int) -> tuple[dict, ...]:
    uri = f"{Path(path).resolve().as_uri()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        rows = connection.execute(
            "SELECT rowid, PLYCOUNT, RESULT FROM Games "
            "WHERE PLYCOUNT BETWEEN ? AND ? AND RESULT IN ('1-0', '0-1')",
            (minimum_moves, maximum_moves),
        ).fetchall()

    return tuple(
        {"record_id": record_id, "side": result == "1-0", "move_count": ply_count}
        for record_id, ply_count, result in rows
    )


def load_game(record_id: int):
    from Code.Databases import DBgames

    database = DBgames.DBgames(_database_path())
    try:
        game = database.read_game_rowid(int(record_id))
    finally:
        database.close()

    return game
