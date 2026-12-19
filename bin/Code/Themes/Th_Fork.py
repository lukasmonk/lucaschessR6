from Code.Base import Move, Position
from Code.Engines import EngineResponse
from Code.Themes import CheckTheme


class Fork(CheckTheme.CheckTheme):
    def __init__(self):
        self.theme = "fork"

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

        position: Position.Position = move.position
        pz: str = position.get_pz(move.to_sq)
        if not pz:
            return False
        is_white = move.is_white()

        # Get squares attacked by the moved piece
        li_attacked = self.squares_attacked_by_piece(position, move.to_sq)

        # Filter to enemy pieces only
        li_enemy_attacked = []
        for sq in li_attacked:
            pz_enemy = position.get_pz(sq)
            if pz_enemy and (pz_enemy.isupper() != is_white):
                li_enemy_attacked.append((sq, pz_enemy))

        # Need at least 2 enemy pieces attacked
        if len(li_enemy_attacked) < 2:
            return False

        # At least one of the attacked pieces must be of equal or greater value
        value_attacker = self.pz_value(pz)
        has_valuable_target = False
        for enemy in li_enemy_attacked:
            pz_enemy = enemy[1]
            if self.pz_value(pz_enemy) >= value_attacker:
                has_valuable_target = True
                break

        if not has_valuable_target:
            return False

        # Conservative: the fork must actually pay off in the engine PV.
        # (An attacked-but-fleeing target wins nothing and must not be tagged.)
        if self.dif_material(move.position_before, rm.pv) > 0:
            return True

        return False
