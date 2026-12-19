from Code.Base import Move, Position
from Code.Engines import EngineResponse
from Code.Themes import CheckTheme


class DoubleBishopMate(CheckTheme.CheckTheme):
    def __init__(self):
        self.theme = "doubleBishopMate"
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
        li_pv = rm.pv.split(" ")
        if not rm.pv or not li_pv:
            return False

        position_before: Position.Position = move.position_before
        position: Position.Position = position_before.copia()
        for _pos, pv in enumerate(li_pv):
            position.play_pv(pv)

        # Conservador: la posición final tras la PV debe ser realmente mate
        if not position.is_mate():
            return False

        # El mate lo da el alfil que se mueve por último
        valid_bishop = "B" if is_white else "b"
        cr_bishop = li_pv[-1][2:4]
        if position.get_pz(cr_bishop) != valid_bishop:
            return False

        # Ese alfil da el jaque al rey rival
        cr_king = position.get_pos_king(not is_white)
        if cr_king not in self.squares_attacked_by_piece(position, cr_bishop):
            return False

        # El otro alfil cubre al menos una casilla de escape del rey
        for sq_flight in self.squares_round(cr_king):
            for sq_other, pz_other in position.squares.items():
                if pz_other != valid_bishop or sq_other == cr_bishop:
                    continue
                if sq_flight in self.squares_attacked_by_piece(position, sq_other):
                    return True
        return False
