from Code.Base import Move, Position
from Code.Engines import EngineResponse
from Code.Themes import CheckTheme


class AdvancedPawn(CheckTheme.CheckTheme):
    def __init__(self):
        self.theme = "advancedPawn"

    def is_theme(self, move: Move.Move) -> bool:
        position_before = move.position_before
        mrm: EngineResponse.MultiEngineResponse
        pos_rm: int
        mrm, pos_rm = move.analysis
        rm: EngineResponse.EngineResponse = mrm.li_rm[pos_rm]

        # It is a top move in analysis
        if not self.is_best_move(mrm, rm, pos_rm):
            return False

        # The situation is not lost
        if self.is_lost(rm):
            return False

        # It is a pawn
        piece = position_before.get_pz(rm.from_sq) if rm.from_sq else None
        if not piece or piece.lower() != "p":
            return False

        # Advance to rows 6/7 (white) or 3/2 (black): only genuinely advanced
        # pawns are tagged (rank 5 / rank 4 alone is too loose)
        row_dest = int(rm.to_sq[1])
        if position_before.is_white:
            if row_dest not in (6, 7):
                return False
        else:
            if row_dest not in (2, 3):
                return False

        # Not captures
        if rm.from_sq[0] != rm.to_sq[0]:
            return False

        # It is supported by a pawn that attacks the destination square.
        if not self.support_pawn(position_before, rm.to_sq):
            return False

        return True

    @staticmethod
    def support_pawn(position_before: Position.Position, to_sq: str):
        row_dest = int(to_sq[1])
        support_row = row_dest - 1 if position_before.is_white else row_dest + 1
        if not 1 <= support_row <= 8:
            return False
        pawn = "P" if position_before.is_white else "p"

        col = to_sq[0]

        if col > "a":
            if position_before.get_pz(f"{chr(ord(col) - 1)}{support_row}") == pawn:
                return True
        if col < "h":
            if position_before.get_pz(f"{chr(ord(col) + 1)}{support_row}") == pawn:
                return True
        return False
