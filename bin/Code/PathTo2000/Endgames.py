from __future__ import annotations

import random

import chess

import Code

ENDGAMES_PER_LEVEL = 8
PIECE_ORDER = "qrbnp"

_levels: dict[int, dict[str, list[dict]]] = {}


def endings_file(level_index: int) -> str:
    return Code.path_resource("IntFiles", "Routes", "PathTo2000", "endings", f"Endings_level_{level_index}.fns")


def _family(fen: str) -> str:
    pieces = chess.Board(fen).piece_map().values()
    white = "".join(sorted((p.symbol().upper() for p in pieces if p.color == chess.WHITE), key=_rank))
    black = "".join(sorted((p.symbol().upper() for p in pieces if p.color == chess.BLACK), key=_rank))
    # La misma familia vale para las dos orientaciones: siempre manda el lado con mas material.
    return min(f"{white}v{black}", f"{black}v{white}")


def _rank(piece: str) -> int:
    return PIECE_ORDER.index(piece.lower()) if piece.lower() != "k" else -1


def _mirror(fen: str) -> str:
    return chess.Board(fen).mirror().fen()


def _position_key(fen: str) -> str:
    """Clave única que no distingue entre una posición y su espejo."""
    return min(fen, _mirror(fen))


def _load_level(level_index: int) -> dict[str, list[dict]]:
    if level_index in _levels:
        return _levels[level_index]

    path = endings_file(level_index)
    try:
        with open(path, encoding="utf-8") as file:
            lines = file.read().splitlines()
    except OSError as exc:
        raise ValueError(f"Cannot read endgame positions for level {level_index}: {exc}") from exc

    families: dict[str, list[dict]] = {}
    positions = 0
    for line_number, raw_line in enumerate(lines, start=1):
        fen = raw_line.strip()
        if not fen:
            continue
        try:
            board = chess.Board(fen)
        except ValueError as exc:
            raise ValueError(f"Invalid FEN at {path}:{line_number}: {exc}") from exc
        if not board.is_valid() or board.is_game_over():
            raise ValueError(f"Unusable position at {path}:{line_number}: {fen}")

        # Cada posicion curada se ofrece en las dos orientaciones para que el
        # alumno tambien defiende con las piezas fuertes.
        for variant in (board, board.mirror()):
            variant_fen = variant.fen()
            families.setdefault(_family(variant_fen), []).append(
                {"fen": variant_fen, "side": variant.turn == chess.WHITE}
            )
            positions += 1

    if positions < ENDGAMES_PER_LEVEL:
        raise ValueError(f"Expected at least {ENDGAMES_PER_LEVEL} positions for level {level_index}, got {positions}")
    _levels[level_index] = families
    return families


def select_for_level(level_index: int, seed: int) -> list[dict]:
    if level_index not in range(1, 7):
        raise ValueError(f"Invalid level number: {level_index}")

    families = _load_level(level_index)
    rng = random.Random((int(seed) << 3) ^ level_index)
    family_names = sorted(families)
    rng.shuffle(family_names)
    pools = {name: rng.sample(families[name], len(families[name])) for name in family_names}

    selected = []
    selected_keys = set()
    round_index = 0
    while len(selected) < ENDGAMES_PER_LEVEL:
        picked_this_round = False
        for name in family_names:
            positions = pools[name]
            if round_index >= len(positions):
                continue
            spec = positions[round_index]
            key = _position_key(spec["fen"])
            if key in selected_keys:
                continue
            spec = dict(spec)
            selected.append(spec)
            selected_keys.add(key)
            picked_this_round = True
            if len(selected) == ENDGAMES_PER_LEVEL:
                break
        if not picked_this_round:
            break
        round_index += 1

    if len(selected) < ENDGAMES_PER_LEVEL:
        raise ValueError(f"Expected {ENDGAMES_PER_LEVEL} positions for level {level_index}, got {len(selected)}")

    # El color del alumno alterna en las ocho celdas de la campana.
    wanted = [True, False] * (ENDGAMES_PER_LEVEL // 2)
    for index, spec in enumerate(selected):
        if spec["side"] == wanted[index]:
            continue
        spec["fen"] = _mirror(spec["fen"])
        spec["side"] = not spec["side"]

    return selected
