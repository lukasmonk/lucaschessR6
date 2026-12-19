import Code
from Code.Base import Game, Move
from Code.Base.Constantes import TACTICTHEMES
from Code.Engines import EngineResponse
from Code.Themes import (
    Th_AdvancedPawn,
    Th_AnastasiaMate,
    Th_ArabianMate,
    Th_Attraction,
    Th_BackRankMate,
    Th_BodenMate,
    Th_CapturingDefender,
    Th_Clearance,
    Th_Decoy,
    Th_Deflection,
    Th_DiscoveredAttack,
    Th_DoubleBishopMate,
    Th_DoubleCheck,
    Th_DovetailMate,
    Th_EpauletteMate,
    Th_Fork,
    Th_HangingPiece,
    Th_HookMate,
    Th_Interference,
    Th_KillBoxMate,
    Th_PassedPawn,
    Th_Pin,
    Th_Promotion,
    Th_Skewer,
    Th_SmotheredMate,
    Th_TrappedPiece,
    Th_UnderPromotion,
    Th_VukovicMate,
    Th_Zwischenzug,
)


class AssignThemes:
    def __init__(self):
        # El orden de li_themes_run importa: Deflection -> Decoy -> Attraction
        # son mutuamente excluyentes y se resuelven en este orden (Decoy mira
        # move.has_theme("deflection"), Attraction mira "deflection" y "decoy").
        self.li_themes_run = [
            Th_AdvancedPawn.AdvancedPawn(),
            Th_Deflection.Deflection(),
            Th_Decoy.Decoy(),
            Th_Attraction.Attraction(),
            Th_Pin.Pin(),
            Th_UnderPromotion.UnderPromotion(),
            Th_Promotion.Promotion(),
            Th_Skewer.Skewer(),
            Th_DoubleCheck.DoubleCheck(),
            Th_Fork.Fork(),
            Th_DiscoveredAttack.DiscoveredAttack(),
            Th_Clearance.Clearance(),
            # capturingDefender antes que hangingPiece: mutuamente excluyentes
            Th_CapturingDefender.CapturingDefender(),
            Th_HangingPiece.HangingPiece(),
            Th_Zwischenzug.Zwischenzug(),
            Th_TrappedPiece.TrappedPiece(),
            Th_Interference.Interference(),
            Th_PassedPawn.PassedPawn(),
        ]
        self.li_themes_mate_run = [
            Th_AnastasiaMate.AnastasiaMate(),
            Th_BodenMate.BodenMate(),
            Th_DoubleBishopMate.DoubleBishopMate(),
            Th_ArabianMate.ArabianMate(),
            Th_SmotheredMate.SmotheredMate(),
            Th_DovetailMate.DovetailMate(),
            Th_HookMate.HookMate(),
            Th_VukovicMate.VukovicMate(),
            Th_KillBoxMate.KillBoxMate(),
            Th_BackRankMate.BackRankMate(),
            Th_EpauletteMate.EpauletteMate(),
        ]

        self.all_themes = self.list_themes()

    def list_themes(self):
        li = []
        for chk_theme in self.li_themes_run:
            li.append(chk_theme.theme)
        for chk_theme in self.li_themes_mate_run:
            li.append(chk_theme.theme)
        return li

    def liblk80_themes(self, st_themes=None):
        themes = Code.get_themes()
        li = []
        tam = 0
        maxim = 74
        li_blk80 = []
        for key in self.list_themes():
            if st_themes and key not in st_themes:
                continue
            txt = themes.dic_standard[key]
            tam += len(txt) + 2
            if tam >= maxim:
                li_blk80.append(", ".join(li))
                li = [txt]
                tam = len(txt) + 2
            else:
                li.append(txt)
        if li:
            li_blk80.append(", ".join(li))
        return li_blk80

    def txt_all_themes(self, st_themes=None):
        themes = Code.get_themes()
        li = []
        for key in self.list_themes():
            if st_themes and key not in st_themes:
                continue
            txt = themes.dic_standard[key]
            li.append(txt)
        return ", ".join(li)

    def assign_game(self, game: Game.Game, with_tags: bool, reset: bool):
        move: Move.Move
        li_themes = []
        prev_move: Move.Move | None = None
        for move in game.li_moves:
            if reset and move.has_themes():
                move.clear_themes(self.all_themes)
            move_prev, prev_move = prev_move, move
            if move.in_the_opening:
                continue
            if move.analysis is None:
                continue
            mrm, pos = move.analysis
            if mrm is None or pos < 0:
                continue
            for theme_run in self.li_themes_run:
                theme_run.check_move(move, move_prev)

        # Deduplicación de mates: una secuencia (mate en N, N-1, ..., 1) hace
        # que varios movimientos reciban el mismo tema; el tag se queda en el
        # movimiento que da el mate real, no en el primero de la secuencia.
        st_themes: dict[str, Move.Move] = {}
        for move in game.li_moves:
            if move.analysis is None:
                continue
            mrm: EngineResponse.MultiEngineResponse
            pos: int
            mrm, pos = move.analysis
            if mrm is None or pos < 0:
                continue
            rm: EngineResponse.EngineResponse = mrm.li_rm[pos]
            if rm.mate:
                delivers_mate = move.position.is_mate()
                for theme_run in self.li_themes_mate_run:
                    theme = theme_run.check_move(move)
                    if theme:
                        holder = st_themes.get(theme)
                        if holder is None:
                            st_themes[theme] = move
                        elif delivers_mate:
                            holder.rem_theme(theme)
                            st_themes[theme] = move
                        else:
                            move.rem_theme(theme)
            elif st_themes:  # Si hay un corte saliendo del mate, vuelven a valer todos los mates
                st_themes = {}

            li_th_move = move.get_themes()
            if li_th_move:
                li_themes.extend(li_th_move)
        if with_tags:
            if li_themes:
                game.set_tag(TACTICTHEMES, ",".join(list(dict.fromkeys(li_themes))))
            else:
                game.del_tag(TACTICTHEMES)
