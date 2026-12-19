import FasterCode

from Code.Base import Move, Position
from Code.Engines import EngineResponse
from Code.Themes import CheckTheme


class TrappedPiece(CheckTheme.CheckTheme):
    def __init__(self):
        self.theme = "trappedPiece"

    def has_safe_escape(
        self, position: Position.Position, square: str, pz: str, is_white_attacker: bool
    ) -> bool:
        # Escape squares: empty and not attacked by us, or captures of enemy
        # pieces on squares not defended by us.
        for line in self.lines_pz(pz, square):
            for pos_other in line:
                sq_other = FasterCode.pos_a1(pos_other)
                pz_other = position.get_pz(sq_other)
                if pz_other is None:
                    if not self.square_attacked(position, sq_other, is_white_attacker):
                        return True
                else:
                    if pz_other.isupper() == pz.isupper():
                        break
                    if not self.square_defended(position, sq_other, is_white_attacker):
                        return True
                    break
        return False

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

        for sq, pz in position_after.squares.items():
            if pz.isupper() == is_white:
                continue
            if pz.upper() in ("K", "P"):
                continue
            # The move creates the attack on the enemy piece
            if not self.square_attacked(position_after, sq, is_white):
                continue
            if self.square_attacked(position_before, sq, is_white):
                continue
            # Undefended
            if self.square_defended(position_after, sq, not is_white):
                continue
            # No safe destination
            if not self.has_safe_escape(position_after, sq, pz, is_white):
                return True
        return False
