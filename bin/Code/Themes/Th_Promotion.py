from Code.Base import Move
from Code.Engines import EngineResponse
from Code.Themes import CheckTheme


class Promotion(CheckTheme.CheckTheme):
    def __init__(self):
        self.theme = "promotion"

    def is_theme(self, move: Move.Move) -> bool:
        # Queen promotion only: under-promotions are tagged separately
        if move.promotion and move.promotion.lower() == "q":
            return True

        if move.analysis is None:
            return False
        mrm: EngineResponse.MultiEngineResponse
        pos_rm: int
        mrm, pos_rm = move.analysis
        if mrm is None or pos_rm < 0:
            return False
        rm: EngineResponse.EngineResponse = mrm.li_rm[pos_rm]
        return bool(rm.promotion) and rm.promotion.lower() == "q"
