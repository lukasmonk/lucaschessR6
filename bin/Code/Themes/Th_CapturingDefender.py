from Code.Base import Move, Position
from Code.Engines import EngineResponse
from Code.Themes import CheckTheme


class CapturingDefender(CheckTheme.CheckTheme):
    def __init__(self):
        self.theme = "capturingDefender"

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

        pz_captured = position_before.get_pz(move.to_sq)
        if not pz_captured or pz_captured.isupper() == is_white:
            return False

        # The captured piece defended enemy pieces; after the capture one of
        # them has fewer defenders and is now attacked by us.
        for sq_defended in self.squares_defended_by_piece(position_before, move.to_sq):
            pz_other = position_before.get_pz(sq_defended)
            if not pz_other or pz_other.isupper() == is_white:
                continue
            defenders_before = self.square_defended(position_before, sq_defended, not is_white)
            defenders_after = self.square_defended(position_after, sq_defended, not is_white)
            if len(defenders_after) < len(defenders_before):
                if self.square_attacked(position_after, sq_defended, is_white):
                    return True
        return False
