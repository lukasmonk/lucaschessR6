from Code.Base import Move, Position
from Code.Engines import EngineResponse
from Code.Themes import CheckTheme


class HangingPiece(CheckTheme.CheckTheme):
    def __init__(self):
        self.theme = "hangingPiece"

    def is_theme(self, move: Move.Move) -> bool:
        # Captures of a defender are more specific and already tagged
        if move.has_theme("capturingDefender"):
            return False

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

        pz_captured = position_before.get_pz(move.to_sq)
        if not pz_captured or pz_captured.isupper() == is_white:
            return False

        # It is not hanging if the enemy defends it
        if self.square_defended(position_before, move.to_sq, not is_white):
            return False

        # Only pieces (not routine pawn captures)
        return self.pz_value(pz_captured) >= 3
