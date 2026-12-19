import FasterCode

import Code
import Code.Base.Game  # To prevent recursivity in Variations -> import direct
from Code.Analysis import AnalysisWDL
from Code.Base import Position
from Code.Base.Constantes import BETTER_VARIATIONS, HIGHEST_VARIATIONS, PHASE_NODEFINED
from Code.Engines import EngineResponse
from Code.Nags.Nags import (
    NAG_0,
    NAG_2,
    NAG_3,
    NAG_4,
    NAG_6,
    html_nag_symbol,
    html_nag_txt,
)
from Code.Openings import OpeningsStd
from Code.Translations import TrListas
from Code.Z import PGNtoGame, Util


def crea_dic_html() -> dict[str, str]:
    """
    Create the HTML mapping used to render piece figurines.
    """
    base = '<span style="font-family:Chess Merida;"><big>%s</big></span>'
    return {x: base % x for x in "pnbrqkPNBRQK"}


dicHTMLFigs = crea_dic_html()


class Move:
    """
    Represent a single move in a chess game, including
    positions before/after, annotations, NAGs, and engine analysis.
    """

    def __init__(
        self,
        game,
        position_before=None,
        position=None,
        from_sq=None,
        to_sq=None,
        promotion="",
    ):
        self.game = game
        self.analysis = None
        self.position_before = position_before
        self.position = position
        self._in_the_opening = None
        self.from_sq = from_sq or ""
        self.to_sq = to_sq or ""
        self.promotion = promotion.lower() if promotion else ""

        self.variations = Variations(self)
        self.comment = ""
        self.li_themes = []

        self.li_nags = []
        self.time_ms = 0
        self.clock_ms = 0

        self.is_book = None

        self.elo = None
        self.questionable_move = None
        self.bad_move = None
        self.verybad_move = None

        self.elo_avg = 0

        self._phase = PHASE_NODEFINED

    @property
    def in_the_opening(self) -> bool:
        if self._in_the_opening is None:
            fenm2 = self.position.fenm2()
            self._in_the_opening = OpeningsStd.ap.is_book_fenm2(fenm2)
        return self._in_the_opening

    def is_book_move(self):
        """
        Return True if this move is considered a book move.
        """
        return self.is_book or self.in_the_opening

    def set_time_ms(self, ms):
        """
        Set the time spent on this move in milliseconds.
        """
        self.time_ms = ms

    def set_clock_ms(self, ms):
        """
        Set the remaining clock time after this move in milliseconds.

        Negative values are clamped to zero.
        """
        self.clock_ms = max(ms, 0)

    def only_has_move(self) -> bool:
        """
        Return True if the move has no additional information
        (no variations, comments, NAGs, analysis, themes or time).
        """
        return not (
            self.variations
            or self.comment
            or len(self.li_nags) > 0
            or self.analysis
            or len(self.li_themes) > 0
            or self.time_ms
        )

    def get_themes(self) -> list:
        """
        Return the list of tactic/strategic themes attached to this move.
        """
        return self.li_themes

    def has_themes(self) -> bool:
        """
        Return True if the move has any theme associated.
        """
        return len(self.li_themes) > 0

    def has_theme(self, theme):
        return theme in self.li_themes

    def add_theme(self, theme):
        if theme not in self.li_themes:
            self.li_themes.append(theme)

    def rem_theme(self, theme):
        self.li_themes.remove(theme)

    def clear_themes(self, list_to_delete):
        self.li_themes = [theme for theme in self.li_themes if theme not in list_to_delete]

    def get_points_lost(self):
        """
        Return evaluation loss in centipawns with respect to the best engine move.

        If there is no analysis attached, return None.
        """
        if self.analysis is None:
            return None
        mrm, pos = self.analysis
        pts = mrm.li_rm[pos].centipawns_abs()
        pts0 = mrm.li_rm[0].centipawns_abs()
        return pts0 - pts

    def get_points_lost_mate(self):
        """
        Return (centipawn loss, mate_distance_difference) if both are available.
        """
        if self.analysis is None:
            return None, None
        mrm, pos = self.analysis
        if pos == 0:
            return None, None
        rm_best = mrm.li_rm[0]
        rm_user = mrm.li_rm[pos]
        pts = mrm.li_rm[pos].centipawns_abs()
        pts0 = mrm.li_rm[0].centipawns_abs()
        dif = pts0 - pts
        if dif:
            if rm_user.mate != 0 and rm_best.mate != 0:
                return 0, rm_best.mate - rm_user.mate
            elif rm_user.mate != 0 or rm_best.mate != 0:
                return dif, rm_best.mate - rm_user.mate

        return dif, None

    def label_analysis(self) -> str:
        if self.analysis is None:
            return ""

        mrm, pos = self.analysis
        rm = mrm.li_rm[pos]
        mate = rm.mate
        is_white = self.is_white()
        if mate:
            if mate == 1:
                info = "#"
            else:
                if not is_white:
                    mate = -mate
                if (mate > 1) and is_white:
                    mate -= 1
                elif (mate < -1) and not is_white:
                    mate += 1

                info = "M%+d" % mate
        else:
            pts = rm.puntos
            if not is_white:
                pts = -pts
            info = rm.cp_label(pts)

        return info

    @property
    def list_piece_moves(self):
        """
        Return a list describing piece movements and extra board actions.
        """
        moves_list = [("b", self.to_sq), ("m", self.from_sq, self.to_sq)]
        if self.position.li_extras:
            moves_list.extend(self.position.li_extras)
        return moves_list

    @property
    def is_check(self):
        return self.position.is_check()

    @property
    def is_mate(self):
        return self.position.is_mate()

    @property
    def is_draw(self):
        return self.game.is_draw() and self.game.last_jg() == self

    def base_pgn(self):
        return self.position_before.pgn(self.from_sq, self.to_sq, self.promotion.lower())

    def base_pgn_with_number(self):
        number = self.position_before.num_moves
        points = "." if self.is_white() else "..."
        return f"{number}{points} {self.pgn_translated()}"

    def add_nag(self, nag):
        """
        Add a NAG (numeric annotation glyph) to this move,
        replacing existing primary NAGs when appropriate.
        """
        if nag in (None, ""):
            return
        if nag <= NAG_6:
            for pos, n in enumerate(self.li_nags):
                if n <= NAG_6:
                    del self.li_nags[pos]
            if nag == NAG_0:
                return
        else:
            for n in self.li_nags:
                if nag == n:
                    return
        self.li_nags.append(nag)

    def is_brilliant(self):
        return NAG_3 in self.li_nags

    def is_bad(self):
        return any(nag in self.li_nags for nag in (NAG_2, NAG_4, NAG_6))

    def get_nag(self):
        return next((nag for nag in self.li_nags if nag <= NAG_6), NAG_0)

    def del_nags(self):
        self.li_nags = []

    def has_nags(self) -> bool:
        return bool(len(self.li_nags))

    def del_variations(self):
        self.variations.clear()

    def del_comment(self):
        self.comment = ""

    def set_comment(self, comment):
        self.comment = comment.replace("}", "]").replace("{", "]")

    def add_comment(self, comment):
        if self.comment:
            self.comment += "\n"
        self.comment += comment.replace("}", "]").replace("{", "]")

    def del_analysis(self):
        self.analysis = None

    def del_themes(self):
        self.li_themes = []

    def is_white(self):
        return self.position_before.is_white

    def fen_base(self):
        return self.position.fen_base()

    def fenm2(self):
        return self.position.fenm2()

    def pv2dgt(self):
        return self.position_before.pv2dgt(self.from_sq, self.to_sq, self.promotion.lower())

    def is_capture(self):
        FasterCode.set_fen(self.position_before.fen())
        info_move = FasterCode.move_expv(self.from_sq, self.to_sq, self.promotion.lower())
        return info_move.capture() if info_move else False

    def movimiento(self):
        return self.from_sq + self.to_sq + self.promotion.lower()

    def pgn_figurines(self):
        return self.base_pgn()

    def pgn_html_base(self, with_figurines):
        """
        Return the PGN text for this move formatted for HTML,
        optionally using figurines.
        """
        is_white = self.is_white()
        if not with_figurines:
            return self.pgn_translated()
        parts = []
        for c in self.base_pgn():
            if c in "NBRQKP":
                c = dicHTMLFigs[c if is_white else c.lower()]
            parts.append(c)
        return "".join(parts)

    def pgn_menu(self, with_figurines):
        if not with_figurines:
            return self.pgn_translated()
        base = self.base_pgn().replace("b", chr(0x185))
        if not self.is_white():
            parts = []
            for c in base:
                if c in "NBRQKP":
                    c = c.lower()
                parts.append(c)
            base = "".join(parts)
        return base

    def pgn_html(self, with_figurines):
        return self.pgn_html_base(with_figurines) + self.resto()

    def num_move(self):
        return self.position_before.num_moves

    def sounds_list(self):
        """
        Decompose the SAN move into a list of characters/symbols
        useful for generating move sounds.
        """
        pgn = self.base_pgn()
        middle_part = []
        final_part = []
        if pgn[0] == "O":
            if pgn[-1] in "#+":
                final_part = [
                    pgn[-1],
                ]
                pgn = pgn[:-1]
            initial_part = [pgn]

        else:
            if "=" in pgn:
                ult = pgn[-1]
                if ult.lower() in "qrnb":
                    final_part = ["=", pgn[-1]]
                    pgn = pgn[:-2]
                else:
                    final_part = ["=", pgn[-2], pgn[-1]]
                    pgn = pgn[:-3]
            elif pgn.endswith("e.p."):
                pgn = pgn[:-4]
            middle_part = [pgn[-2], pgn[-1]]
            pgn = pgn[:-2]
            initial_part = list(pgn)

        result = initial_part
        result.extend(middle_part)
        result.extend(final_part)
        return result

    def pgn_english(self):
        resto = self.resto()
        if not resto:
            return self.base_pgn()
        return self.base_pgn() + resto

    def pgn_translated(self):
        d_conv = TrListas.dic_conv()
        li = [d_conv.get(c, c) for c in self.base_pgn()]
        return "".join(li)

    def pgn_translated_extend(self):
        base = self.pgn_translated()
        resto = self.resto(translated=True)
        if not resto:
            return base
        return base + resto

    def resto(self, with_variations=True, with_nag_symbols=False, translated=False):
        """
        Build the suffix of the PGN move: NAGs, comments, time and variations.
        NAGs are written directly after the move without a leading space,
        as required by the PGN standard and expected by Lichess.
        """
        nag_part = ""
        suffix = ""

        if self.li_nags:
            self.li_nags.sort()
            if with_nag_symbols:
                nag_part = " ".join([html_nag_symbol(nag) for nag in self.li_nags])
            else:
                nag_part = " ".join([html_nag_txt(nag) for nag in self.li_nags])

        comment = self.comment
        if self.li_themes:
            comment += f"[%theme {','.join(self.li_themes)}]"
        if comment:
            suffix += " "
            for txt in comment.strip().split("\n"):
                if txt:
                    suffix += "{%s}" % txt.strip()
        if self.time_ms:
            s = self.time_ms / 1000
            if int(s * 100) > 0:
                h = int(s // 3600)
                s -= h * 3600
                m = int(s // 60)
                s -= m * 60
                suffix += "{[%%emt %02d:%02d:%02.2f]}" % (h, m, s)
        if self.clock_ms:
            s = self.clock_ms / 1000
            if int(s * 100) > 0:
                h = int(s // 3600)
                s -= h * 3600
                m = int(s // 60)
                s -= m * 60
                suffix += "{[%%clk %02d:%02d:%02.2f]}" % (h, m, s)
        if with_variations and len(self.variations):
            suffix += f" {self.variations.get_pgn(translated)}"

        suffix = suffix.strip()

        if nag_part:
            if nag_part[0] == "$":
                nag_part = f" {nag_part}"
            if suffix:
                return f"{nag_part} {suffix}"
            else:
                return nag_part
        elif suffix:
            return f" {suffix}"
        else:
            return ""

    def analysis_to_variations(self, alm_variations, delete_previous):
        if not self.analysis:
            return False
        mrm, pos = self.analysis
        if len(mrm.li_rm) == 0:
            return False

        return self.variations.analysis_to_variations(mrm, pos, alm_variations, delete_previous)

    def remove_all_variations(self):
        self.variations.remove_all()

    def remove_bad_variations(self):
        self.variations.remove_bad()

    def has_alternatives(self):
        return len(self.position_before.get_exmoves()) > 1

    def calc_elo(self):
        if self.analysis:
            mrm, pos = self.analysis
            rm_best = mrm.li_rm[0]
            rm_player = mrm.li_rm[pos]
            self.elo, self.questionable_move, self.bad_move, self.verybad_move = Code.analysis_eval.elo_bad_vbad(
                rm_best, rm_player
            )

        else:
            self.elo = 0
            self.questionable_move = False
            self.bad_move = False
            self.verybad_move = False

    def factor_elo(self):
        elo_factor = 1
        if self.analysis:
            if self.bad_move:
                elo_factor = Code.configuration.x_eval_elo_mistake_factor
            elif self.verybad_move:
                elo_factor = Code.configuration.x_eval_elo_blunder_factor
            elif self.questionable_move:
                elo_factor = Code.configuration.x_eval_elo_inaccuracy_factor
        return elo_factor

    def distancia(self):
        return Position.distancia(self.from_sq, self.to_sq)

    def save(self, with_variations: bool = True):
        dic = {"move": self.movimiento()}
        if len(self.variations) and with_variations:
            dic["variations"] = self.variations.save()
        if self.comment:
            dic["comment"] = self.comment
        if self.time_ms:
            dic["time_ms"] = self.time_ms
        if self.clock_ms:
            dic["clock_ms"] = self.clock_ms
        if self.li_nags:
            dic["li_nags"] = self.li_nags
        if self.li_themes:
            dic["li_themes"] = self.li_themes
        if self.analysis:
            mrm, pos = self.analysis
            save_mrm = mrm.save()
            dic["analysis"] = [save_mrm, pos]
        return Util.var2zip(dic)

    def restore(self, block):
        dic = Util.zip2var(block)

        move = dic["move"]
        self.from_sq, self.to_sq, self.promotion = move[:2], move[2:4], move[4:]

        cp = self.position_before.copia()
        cp.play(self.from_sq, self.to_sq, self.promotion.lower())
        self.position = cp

        if "variations" in dic:
            self.variations.restore(dic["variations"])
        if "comment" in dic:
            self.comment = dic["comment"]
        if "time_ms" in dic:
            self.time_ms = dic["time_ms"]
        if "clock_ms" in dic:
            self.clock_ms = dic["clock_ms"]
        if "li_nags" in dic:
            self.li_nags = dic["li_nags"]
        if "li_themes" in dic:
            self.li_themes = dic["li_themes"]
        if "analysis" in dic:
            save_mrm, pos = dic["analysis"]
            mrm = EngineResponse.MultiEngineResponse("", True)
            mrm.restore(save_mrm)
            self.analysis = mrm, pos
        else:
            self.analysis = None

    def clone(self, other_game, with_variations: bool = True):
        m = Move(other_game)
        m.position_before = self.position_before.copia()
        m.position = self.position.copia()
        m.restore(self.save(with_variations=with_variations))
        return m

    def add_variation(self, game):
        return self.variations.add_variation(game)

    def check_a1h8(self, a1h8):
        if a1h8 == self.movimiento():
            return True, False
        if self.position.is_mate():
            position = self.position_before.copia()
            position.play_pv(a1h8)
            if position.is_mate():
                return True, False
        for variation in self.variations.li_variations:
            move = variation.move(0)
            if move and move.movimiento() == a1h8:
                return False, True
        return False, False

    def list_all_moves(self):
        pos_current_move = next(
            (pos_move for pos_move, move in enumerate(self.game.li_moves) if move == self),
            0,
        )
        li = [(self, self.game, pos_current_move)]
        for game in self.variations.list_games():
            for move in game.li_moves:
                li.extend(move.list_all_moves())
        return li

    def refresh_nags(self):
        if not self.analysis:
            return

        mrm, pos = self.analysis
        rm = mrm.li_rm[pos]
        nag, _color = mrm.set_nag_color(rm)
        self.add_nag(nag)
        for game in self.variations.list_games():
            for move in game.li_moves:
                move.refresh_nags()

    def convert_variation_mainline(self, num_variation):
        self.game.convert_variation_mainline(self, num_variation)

    def set_phase(self, phase):
        self._phase = phase

    @property
    def phase(self):
        if self._phase == PHASE_NODEFINED:
            self._phase = self.position_before.phase()
        return self._phase

    def __eq__(self, other: "Move") -> bool:
        return self.position_before == other.position_before and self.movimiento() == other.movimiento()

    def get_num_in_game(self) -> int:
        for pos, mv in enumerate(self.game.li_moves):
            if mv == self:
                return pos
        return -1

    def get_wdl(self):
        if self.analysis:
            mrm, pos = self.analysis
            rm = mrm.li_rm[pos]
            return AnalysisWDL.cp_to_wdl(rm.puntos, rm.mate, self.position_before.fen())
        return 0, 0, 0


def get_game_move(game, position_before, from_sq, to_sq, promotion):
    position = position_before.copia()
    promotion = promotion.lower() if promotion else ""

    ok, mens_error = position.play(from_sq, to_sq, promotion)
    if ok:
        move = Move(game, position_before, position, from_sq, to_sq, promotion)

        return True, None, move
    else:
        return False, mens_error, None


class Variations:
    __slots__ = ("li_variations", "move_base")

    def __init__(self, move_base):
        """
        Manage a list of variation games attached to a base move.
        """
        self.move_base = move_base
        self.li_variations = []

    def add_pgn_variation(self, pgn):
        """
        Add a new variation game from a PGN string.
        """
        pgn_var = f'[FEN "{self.move_base.position_before.fen()}"]\n\n{pgn}'
        ok, game = PGNtoGame.pgn_to_game(pgn_var)
        if ok and len(game) > 0:
            self.li_variations.append(game)

    def save(self):
        """
        Serialize all variations to a list of bytes blocks.
        """
        return [variation.save() for variation in self.li_variations]

    def restore(self, li):
        """
        Restore the variation list from serialized games.
        """
        self.li_variations = []
        for sv in li:
            game = Code.Base.Game.Game()
            game.restore(sv)
            self.li_variations.append(game)

    def __len__(self):
        return len(self.li_variations)

    def __copy__(self, other_variations):
        self.li_variations = other_variations.li_variations

    def get(self, num_variation):
        return self.li_variations[num_variation] if len(self.li_variations) > num_variation else None

    def get_pgn(self, translated=False):
        """
        Return all variations concatenated as PGN strings in parentheses.
        """
        if self.li_variations:
            return " ".join([f"({v.pgn_base_raw(translated=translated)})" for v in self.li_variations])
        return ""

    def clear(self):
        """
        Remove all variations.
        """
        self.li_variations = []

    def list_games(self):
        """
        Return the list of variation games.
        """
        return self.li_variations

    def list_movimientos(self):
        return [variation.move(0).movimiento() for variation in self.li_variations]

    def change(self, num_variation, game):
        if num_variation == -1:
            self.li_variations.append(game.copia())
        else:
            self.li_variations[num_variation] = game.copia()

    def remove(self, num):
        del self.li_variations[num]

    def remove_all(self):
        """
        Remove all variations (alias for clear).
        """
        self.li_variations = []

    def remove_bad(self):
        def variation_bad(variation):
            return True if len(variation) == 0 else variation.li_moves[0].is_bad()

        self.li_variations = [variation for variation in self.li_variations if not variation_bad(variation)]

    def up_variation(self, num):
        if num:
            self.li_variations[num], self.li_variations[num - 1] = (
                self.li_variations[num - 1],
                self.li_variations[num],
            )

    def down_variation(self, num):
        if num < len(self.li_variations) - 1:
            self.li_variations[num], self.li_variations[num + 1] = (
                self.li_variations[num + 1],
                self.li_variations[num],
            )

    def analysis_to_variations(self, mrm, pos_move, alm_variations, delete_previous):
        """
        Convert engine analysis into one or more variation games.
        """
        if delete_previous:
            self.clear()

        if not mrm.li_rm:
            return False

        if alm_variations.info_variation:
            name = mrm.name
            if mrm.max_time:
                t = f"{float(mrm.max_time) / 1000.0:.2f}".rstrip("0").rstrip(".")
                info_suffix = f"{_('Second(s)')} {t}"
            elif mrm.max_depth:
                info_suffix = f"{_('Depth')} {mrm.max_depth}"
            else:
                info_suffix = ""
            info_suffix = f" {name} {info_suffix}"
        else:
            info_suffix = ""

        tmp_game = Code.Base.Game.Game()
        what_variations = alm_variations.what_variations
        include_played = alm_variations.include_played
        highest_score = mrm.li_rm[0].centipawns_abs()
        move_score = mrm.li_rm[pos_move].centipawns_abs()

        one_move_variation, with_pdt = alm_variations.one_move_variation, alm_variations.si_pdt

        position_before = self.move_base.position_before
        limit_score = alm_variations.limit_include_variations

        added_variations = False

        for pos, rm in enumerate(mrm.li_rm):
            if pos == pos_move:
                if not include_played:
                    continue
            elif limit_score and (highest_score - rm.centipawns_abs()) >= limit_score:
                continue
            elif what_variations == HIGHEST_VARIATIONS:
                if rm.centipawns_abs() < highest_score:
                    continue
            elif what_variations == BETTER_VARIATIONS:
                if rm.centipawns_abs() < move_score:
                    continue

            tmp_game.set_position(position_before)
            tmp_game.read_pv(rm.pv)
            if move := tmp_game.move(0):
                score_text = rm.abbrev_text_pdt() if with_pdt else rm.abbrev_text()
                move.set_comment(f"{score_text}{info_suffix}")
                gm = tmp_game.copia(0 if one_move_variation else None)
                self.li_variations.append(gm)
                added_variations = True

        return added_variations

    def add_variation(self, game):
        pv_add = game.pv()
        pos_add = None
        for pos, variation in enumerate(self.li_variations):
            pv = variation.pv()
            if (pv_add == pv) or (pv.startswith(pv_add)):
                return pos
            if pv_add.startswith(pv):
                pos_add = pos
                break

        gm = game.copia()
        if pos_add is None:
            self.li_variations.append(gm)
            return len(self.li_variations) - 1
        else:
            self.li_variations[pos_add] = gm
            return pos_add
