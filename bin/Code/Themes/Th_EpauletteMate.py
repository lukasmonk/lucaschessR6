from Code.Base import Move, Position
from Code.Engines import EngineResponse
from Code.Themes import CheckTheme


class EpauletteMate(CheckTheme.CheckTheme):
    def __init__(self) -> None:
        self.theme = "epauletteMate"
        self.is_mate = True

    def is_theme(self, move: Move.Move) -> bool:
        if move.analysis is None:
            return False

        mrm, pos_rm = move.analysis
        rm: EngineResponse.EngineResponse = mrm.li_rm[pos_rm]
        if rm.mate <= 0 or not rm.pv:
            return False

        li_pv = rm.pv.split()
        position: Position.Position = move.position_before.copia()
        position.play_pv(" ".join(li_pv))
        if not position.is_mate():
            return False

        attacker_is_white = move.is_white()
        victim_is_white = not attacker_is_white
        if position.is_white != victim_is_white:
            return False

        cr_attacker = li_pv[-1][2:4]
        piece_attacker = position.get_pz(cr_attacker)
        if (
            not piece_attacker
            or piece_attacker.upper() not in ("Q", "R")
            or piece_attacker.isupper() != attacker_is_white
        ):
            return False

        pos_king = position.get_pos_king(victim_is_white)
        col_king, row_king = self.cr_col_row(pos_king)
        col_attacker, row_attacker = self.cr_col_row(cr_attacker)
        if pos_king not in self.squares_attacked_by_piece(position, cr_attacker):
            return False

        if col_attacker == col_king:
            shoulder_coords = ((col_king - 1, row_king), (col_king + 1, row_king))
        elif row_attacker == row_king:
            shoulder_coords = ((col_king, row_king - 1), (col_king, row_king + 1))
        else:
            return False

        for col, row in shoulder_coords:
            if not (0 <= col < 8 and 0 <= row < 8):
                return False
            piece = position.get_pz(self.col_row_cr(col, row))
            if not piece or piece.isupper() != victim_is_white:
                return False

        return True
