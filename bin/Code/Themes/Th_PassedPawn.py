from Code.Base import Move, Position
from Code.Themes import CheckTheme


class PassedPawn(CheckTheme.CheckTheme):
    def __init__(self):
        self.theme = "passedPawn"

    @staticmethod
    def is_passed(position: Position.Position, square: str, is_white: bool) -> bool:
        col, row = CheckTheme.CheckTheme.cr_col_row(square)
        enemy_pawn = "p" if is_white else "P"
        rows = range(row + 1, 8) if is_white else range(0, row)
        for df in (-1, 0, 1):
            col_other = col + df
            if 0 <= col_other <= 7:
                for row_other in rows:
                    if position.get_pz(CheckTheme.CheckTheme.col_row_cr(col_other, row_other)) == enemy_pawn:
                        return False
        return True

    def is_theme(self, move: Move.Move) -> bool:
        # Exact state transition: the pawn was not passed before this move and
        # is passed after it. No engine filters (purely positional).
        is_white = move.is_white()
        position_before: Position.Position = move.position_before
        pz_moved = position_before.get_pz(move.from_sq)
        if not pz_moved or pz_moved.lower() != "p" or pz_moved.isupper() != is_white:
            return False
        if self.is_passed(position_before, move.from_sq, is_white):
            return False
        return self.is_passed(move.position, move.to_sq, is_white)
