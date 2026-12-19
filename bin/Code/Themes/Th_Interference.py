from Code.Base import Move, Position
from Code.Engines import EngineResponse
from Code.Themes import CheckTheme


class Interference(CheckTheme.CheckTheme):
    def __init__(self):
        self.theme = "interference"

    def is_theme(self, move: Move.Move) -> bool:
        mrm: EngineResponse.MultiEngineResponse
        rm: EngineResponse.EngineResponse
        pos_rm: int
        mrm, pos_rm = move.analysis
        rm = mrm.li_rm[pos_rm]

        # It is a top move in analysis
        if not self.is_best_move(mrm, rm, pos_rm):
            return False

        # The situation is not lost
        if self.is_lost(rm):
            return False

        is_white = move.is_white()
        position_before: Position.Position = move.position_before
        position_after: Position.Position = move.position

        # Blocking move: lands on an empty square (a capture is a different theme)
        if position_before.get_pz(move.to_sq):
            return False

        # The landing square breaks an enemy defense: some enemy piece ends up
        # with fewer defenders than before and is attacked by us.
        for sq_victim, pz_victim in position_after.squares.items():
            if pz_victim.isupper() == is_white:
                continue
            defenders_before = self.square_defended(position_before, sq_victim, not is_white)
            if not defenders_before:
                continue
            defenders_after = self.square_defended(position_after, sq_victim, not is_white)
            if len(defenders_after) < len(defenders_before):
                if self.square_attacked(position_after, sq_victim, is_white):
                    return True
        return False
