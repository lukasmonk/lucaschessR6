from Code.Base import Move, Position
from Code.Engines import EngineResponse
from Code.Themes import CheckTheme


class DiscoveredAttack(CheckTheme.CheckTheme):
    def __init__(self):
        self.theme = "discoveredAttack"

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

        # The moved piece must not be a pawn (pawn discovered attacks are rare/ambiguous)
        pz_moved = position_before.get_pz(move.from_sq)
        if pz_moved.lower() == "p":
            return False

        # Check if there was a piece behind the moved piece before the move
        # that could attack through the moved piece's square
        from_sq = move.from_sq

        # Get all pieces of our side that could attack through from_sq
        li_our_pieces = []
        for sq, pz in position_before.squares.items():
            if not pz or pz.isupper() != is_white or sq == from_sq or pz.lower() not in "qrb":
                continue

            # The moved piece occupies the blocking square before it moves.
            line = self.line_attacked_sq_pz(position_before, sq, from_sq)
            if len(line) > 1 and line[0][0] == from_sq:
                li_our_pieces.append((sq, pz))

        if not li_our_pieces:
            return False

        # Conservative: the discovery must pay off in the engine PV (or mate).
        # A discovered check, or an attack on an undefended piece that simply
        # flees, wins nothing and must not be tagged.
        if self.dif_material(move.position_before, rm.pv) <= 0 and rm.mate <= 0:
            return False

        # For each potential discovered attacker, check if it now attacks something valuable
        for attacker_sq, attacker_pz in li_our_pieces:
            # After the move, check what the attacker can hit
            li_attacked_after = self.squares_attacked_by_piece(position_after, attacker_sq)

            # Filter to enemy pieces
            for target_sq in li_attacked_after:
                pz_target = position_after.get_pz(target_sq)
                if pz_target and (pz_target.isupper() != is_white):
                    # Check if this target is valuable (king, queen, rook, or equal/greater value piece)
                    if pz_target.lower() == "k":
                        # Discovered check on the king with a winning continuation
                        return True

                    value_attacker = self.pz_value(attacker_pz)
                    value_target = self.pz_value(pz_target)

                    if value_target >= value_attacker:
                        return True

        return False
