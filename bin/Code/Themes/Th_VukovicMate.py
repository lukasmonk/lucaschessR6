from Code.Base import Move, Position
from Code.Engines import EngineResponse
from Code.Themes import CheckTheme


class VukovicMate(CheckTheme.CheckTheme):
    def __init__(self):
        self.theme = "vukovicMate"
        self.is_mate = True

    def is_theme(self, move: Move.Move) -> bool:
        mrm: EngineResponse.MultiEngineResponse
        rm: EngineResponse.EngineResponse
        pos_rm: int
        mrm, pos_rm = move.analysis
        rm = mrm.li_rm[pos_rm]
        is_white = move.is_white()

        # Ends with mate
        if rm.mate <= 0:
            return False

        # Posición final
        position_before: Position.Position = move.position_before
        position: Position.Position = position_before.copia()
        li_pv = rm.pv.split(" ")
        for _pos, pv in enumerate(li_pv):
            position.play_pv(pv)

        # Conservador: la posición final tras la PV debe ser realmente mate
        if not position.is_mate():
            return False

        # Posición rey
        cr_king_rival = position.get_pos_king(not is_white)
        ncol_king_rival = ord(cr_king_rival[0])
        nrow_king_rival = ord(cr_king_rival[1])

        # Conservador (patrón canónico): el rey rival ha de estar en el borde
        if cr_king_rival[0] not in ("a", "h") and cr_king_rival[1] not in ("1", "8"):
            return False

        # La pieza que da mate (última jugada) ha de ser la torre
        cr_rook_mate = li_pv[-1][2:4]
        valid_rook = "R" if is_white else "r"
        if position.get_pz(cr_rook_mate) != valid_rook:
            return False

        # La torre ha de estar protegida por el rey o por un peón propio
        valid_pawn = "P" if is_white else "p"
        protegida = False
        for sq_pz in self.square_defended(position, cr_rook_mate, is_white):
            if sq_pz[0] == cr_rook_mate:
                continue
            pz_prot = sq_pz[1]
            if pz_prot.lower() in ("k", "p") and (pz_prot.lower() == "k" or pz_prot == valid_pawn):
                protegida = True
                break
        if not protegida:
            return False

        # Cuatro puntos cardinales
        valid_knight = "N" if is_white else "n"
        for dc, dr in ((-1, 0), (0, -1), (+1, 0), (0, +1)):
            xcol = chr(ncol_king_rival + dc)
            xrow = chr(nrow_king_rival + dr)
            if "a" <= xcol <= "h" and "1" <= xrow <= "8":
                xcr = xcol + xrow
                if position.get_pz(xcr) == valid_rook:
                    xcol_knight = chr(ncol_king_rival + 2 * dc)
                    xrow_knight = chr(nrow_king_rival + 2 * dr)
                    if "a" <= xcol_knight <= "h" and "1" <= xrow_knight <= "8":
                        xcr_knight = xcol_knight + xrow_knight
                        if position.get_pz(xcr_knight) == valid_knight:
                            return True

        return False
