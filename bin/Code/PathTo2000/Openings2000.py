from __future__ import annotations

import Code
from Code.Base import Game


def openings_for_level(level_index: int) -> tuple[tuple[str, ...], ...]:
    path = Code.path_resource("IntFiles", "Routes", "PathTo2000", "list_level_openings.txt")
    openings = []
    with open(path, encoding="utf-8") as file:
        for line_number, raw_line in enumerate(file, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                level, moves = line.split("|", maxsplit=1)
                line_level = int(level)
                sequence = tuple(moves.split())
            except ValueError as exc:
                raise ValueError(f"Invalid opening at {path}:{line_number}") from exc
            if line_level != level_index:
                continue
            if not sequence or any(
                    len(move) not in (4, 5)
                    or move[0] not in "abcdefgh"
                    or move[1] not in "12345678"
                    or move[2] not in "abcdefgh"
                    or move[3] not in "12345678"
                    for move in sequence
            ):
                raise ValueError(f"Invalid opening at {path}:{line_number}")
            game = Game.Game()
            game.read_pv(" ".join(sequence))
            if len(game) != len(sequence):
                raise ValueError(f"Illegal opening at {path}:{line_number}")
            openings.append(sequence)

    if not openings:
        raise ValueError(f"No openings found for level {level_index} in {path}")
    return tuple(openings)
