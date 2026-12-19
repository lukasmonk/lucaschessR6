from Code.Base import Move, Position
from Code.Engines import EngineResponse
from Code.Themes import CheckTheme


class BackRankMate(CheckTheme.CheckTheme):
    def __init__(self):
        self.theme = "backRankMate"
        self.is_mate = True

    def is_theme(self, move: Move.Move) -> bool:
        mrm: EngineResponse.MultiEngineResponse
        rm: EngineResponse.EngineResponse
        pos_rm: int
        mrm, pos_rm = move.analysis
        rm = mrm.li_rm[pos_rm]

        # Ends with mate
        if rm.mate <= 0:
            return False

        is_white = move.is_white()

        # Posición final
        position_before: Position.Position = move.position_before
        position: Position.Position = position_before.copia()
        li_pv = rm.pv.split()
        if not li_pv:
            return False
        position.play_pv(" ".join(li_pv))
        if not position.is_mate():
            return False

        # Posición rey
        cr_king = position.get_pos_king(not is_white)
        row_king = "8" if is_white else "1"
        if cr_king[1] != row_king:
            return False

        # El mate es con dama o torre
        cr_mate = li_pv[-1][2:4]
        pz_mate = position.get_pz(cr_mate)
        if not pz_mate or pz_mate.lower() not in "qr" or pz_mate.isupper() != is_white:
            return False

        # The mating rook or queen must itself attack the king along a clear rank or file.
        c_king, r_king = self.cr_col_row(cr_king)
        c_mate, r_mate = self.cr_col_row(cr_mate)
        if c_king != c_mate and r_king != r_mate:
            return False
        if cr_king not in self.squares_attacked_by_piece(position, cr_mate):
            return False

        # que esté bloqueado por sus propias pieces
        row_pzs = 6 if is_white else 1
        for df in (-1, 0, +1):
            c_pz = c_king + df
            if 0 <= c_pz <= 7:
                cr = self.col_row_cr(c_pz, row_pzs)
                pz = position.get_pz(cr)
                if pz:
                    if is_white:
                        if pz.isupper():
                            return False
                    else:
                        if pz.islower():
                            return False
                else:
                    return False

        return True
