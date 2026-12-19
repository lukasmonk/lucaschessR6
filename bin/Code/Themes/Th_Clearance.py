from Code.Base import Move, Position
from Code.Engines import EngineResponse
from Code.Themes import CheckTheme


class Clearance(CheckTheme.CheckTheme):
    def __init__(self):
        self.theme = "clearance"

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

        position_before: Position.Position = move.position_before
        position_after: Position.Position = move.position
        is_white = move.is_white()

        # Need at least 3 moves in PV to see the follow-up
        pv = rm.pv
        li_pv = pv.split(" ")
        if len(li_pv) < 3:
            return False

        from_sq = move.from_sq
        to_sq = move.to_sq

        # The moved piece should be of relatively low value compared to typical targets
        pz_moved = position_before.get_pz(from_sq)
        value_moved = self.pz_value(pz_moved)

        # Check if the square vacated (from_sq) is now part of an attack line
        # Find pieces of our side that can now attack through from_sq
        for sq, pz in position_after.squares.items():
            if not pz or pz.isupper() != is_white or sq == to_sq or pz.lower() not in "qrb":
                continue

            if from_sq not in self.squares_attacked_by_piece(position_after, sq):
                continue

            col_piece, row_piece = self.cr_col_row(sq)
            col_from, row_from = self.cr_col_row(from_sq)
            step_col = (col_from > col_piece) - (col_from < col_piece)
            step_row = (row_from > row_piece) - (row_from < row_piece)
            if pz.lower() == "r" and step_col and step_row:
                continue
            if pz.lower() == "b" and abs(col_from - col_piece) != abs(row_from - row_piece):
                continue

            col, row = col_from + step_col, row_from + step_row
            while 0 <= col < 8 and 0 <= row < 8:
                target_sq = self.col_row_cr(col, row)
                pz_target = position_after.get_pz(target_sq)
                if not pz_target:
                    col += step_col
                    row += step_row
                    continue
                if pz_target.isupper() == is_white:
                    break

                if self.is_target_used_in_pv(li_pv, target_sq):
                    if self.dif_material(move.position_before, rm.pv) > 0:
                        return True

                    li_defenders = self.square_defended(position_after, target_sq, not is_white)
                    # El rey vale 9999: sin esta guarda, cualquier descubrimiento
                    # hacia un rey sin defensores etiquetaria clearance sin ganancia material
                    if pz_target.upper() != "K" and not li_defenders and self.pz_value(pz_target) >= value_moved:
                        return True
                break

        return False

    def is_target_used_in_pv(self, li_pv, target_sq):
        """Check if the target square is involved in the PV sequence."""
        # Check opponent's response (index 1)
        if len(li_pv) > 1:
            resp = li_pv[1]
            if target_sq in (resp[:2], resp[2:4]):
                return True

        # Check our next move (index 2)
        if len(li_pv) > 2:
            our_move = li_pv[2]
            if target_sq in (our_move[:2], our_move[2:4]):
                return True

        return False
