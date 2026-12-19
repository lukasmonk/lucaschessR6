from Code.Base import Move, Position
from Code.Engines import EngineResponse
from Code.Themes import CheckTheme


class Zwischenzug(CheckTheme.CheckTheme):
    def __init__(self):
        self.theme = "zwischenzug"
        self.uses_prev_move = True

    def is_theme(self, move: Move.Move, prev_move: Move.Move | None = None) -> bool:
        if prev_move is None:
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

        # The opponent's previous move captured one of our pieces
        position_prev: Position.Position = prev_move.position_before
        pz_taken = position_prev.get_pz(prev_move.to_sq)
        if not pz_taken or pz_taken.isupper() != is_white:
            return False

        # We do not recapture immediately
        if move.to_sq == prev_move.to_sq:
            return False

        # Our move gives check
        position_after: Position.Position = move.position
        cr_king = position_after.get_pos_king(not is_white)
        if not self.square_attacked(position_after, cr_king, is_white):
            return False

        # El material capturado se recupera en la PV: sin esta guarda, una PV
        # que nunca recupera la pieza (cambio 0) etiquetaría zwischenzug
        return self.dif_material(move.position_before, rm.pv) >= self.pz_value(pz_taken)
