from __future__ import annotations

import random

import chess

import Code

ENDGAMES_PER_LEVEL = 8


def _mirror(fen: str) -> str:
    return chess.Board(fen).mirror().fen()


def _load_level(level_index: int) -> list:
    path = Code.path_resource("IntFiles", "Routes", "PathTo2000", "endings", f"Endings_level_{level_index}.fns")
    with open(path, encoding="utf-8") as file:
        lines = file.read().splitlines()

    li_positions = []
    for key, line in enumerate(lines):
        line = line.strip()
        if line:
            fen = f"{line} 0 1"
            li_positions.append({"fen": fen, "side": "w" in fen, "key": key})
            fen = _mirror(fen)
            li_positions.append({"fen": fen, "side": "w" in fen, "key": key})

    return li_positions


def canonical_fen(fen: str) -> str:
    return chess.Board(fen).fen()


def available_fens_for_level(level_index: int) -> set[str]:
    return {canonical_fen(position["fen"]) for position in _load_level(level_index)}


def select_for_level(level_index: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    li_positions = _load_level(level_index)
    rng.shuffle(li_positions)
    li_selected = []
    pos = 0
    side = False
    st_keys = set()
    for dic_position in li_positions:
        if dic_position["side"] == side:
            continue
        key = dic_position["key"]
        if key in st_keys:
            continue
        st_keys.add(key)
        side = not side
        li_selected.append(dic_position)
        pos += 1
        if pos >= ENDGAMES_PER_LEVEL:
            break
    return li_selected
