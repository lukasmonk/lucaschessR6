from __future__ import annotations

from Code.Base import Move
from Code.Base.Constantes import (
    GT_PATHTO2000,
    RS_DRAW,
    RS_WIN_OPPONENT,
    RS_WIN_PLAYER,
    ST_ENDGAME,
    ST_PLAYING,
    TB_ADJOURN,
    TB_CLOSE,
    TB_CONFIG,
    TB_RESIGN,
    TB_UTILITIES,
)
from Code.ManagerBase import Manager
from Code.PathTo2000 import Data2000
from Code.QT import QTMessages


class Manager2000(Manager.Manager):
    elo: int = 0
    result: int
    context: dict | None = None
    engine_key: str = "k30"
    on_end = None
    _end_notified: bool = False
    human_has_moved: bool = False
    opening_moves: tuple[str, ...] = ()
    play_style: str = "balanced"

    def start(
            self,
            elo=None,
            human_side=None,
            adjourn=None,
            context=None,
            on_end=None,
            engine_key="k30",
            starting_fen=None,
            opening_moves: list[str] | tuple[str, ...] | None = None,
            play_style: str | None = None,
    ):
        """Arranca una partida del Path to 2000.

        Al terminar por cualquier motivo (finalizada o aplazada) se llama a
        on_end(context, event); el control del flujo vive fuera de este manager.
        """
        self.context = context
        self.on_end = on_end
        self._end_notified = False
        self.human_has_moved = False
        self.engine_key = engine_key
        self.opening_moves = tuple(opening_moves or (context or {}).get("opening_moves", ()))
        self.play_style = str(play_style or (context or {}).get("play_style") or "balanced")
        if adjourn is not None:
            self.play_style = str(adjourn.get("PLAY_STYLE") or self.play_style)
        if self.play_style not in Data2000.PLAY_STYLES:
            raise ValueError(f"Invalid PlayStyle: {self.play_style}")

        if adjourn is not None:
            self.elo = adjourn.get("ELO")
            self.engine_key = adjourn.get("ENGINE_KEY", engine_key)
            self.is_human_side_white = adjourn.get("IS_HUMAN_SIDE_WHITE", adjourn.get("ISWHITE"))
            if not self.base_inicio():
                return
            game_save = adjourn.get("GAME_SAVE")
            if game_save:
                self.game.restore(game_save)
                legacy_move_count = len(self.game) > (0 if self.is_human_side_white else 1)
                self.human_has_moved = bool(adjourn.get("HUMAN_HAS_MOVED", legacy_move_count))
                self.goto_end()
                self.put_pieces_bottom(self.is_human_side_white)
        else:
            self.elo = elo or 0
            self.is_human_side_white = human_side
            if starting_fen:
                self.game.set_fen(starting_fen)
            if not self.base_inicio():
                return

        self.play_next_move()

    def _notify_end(self, event: dict):
        callback = self.on_end
        if callback is None:
            return
        if event["type"] in ("finished", "adjourn"):
            if self._end_notified:
                return
            self._end_notified = True
        callback(self.context, event)

    def base_inicio(self) -> bool:
        self.game_type = GT_PATHTO2000

        self.is_competitive = True

        self.human_is_playing = False
        self.state = ST_PLAYING

        self.is_engine_side_white = not self.is_human_side_white

        self.is_tutor_enabled = False
        self.main_window.set_activate_tutor(self.is_tutor_enabled)

        self.hints = 0
        self.ayudas_iniciales = self.hints

        if self.manager_rival is None:
            alias = self.engine_key if self.configuration.engines.search(self.engine_key) else "k30"
            rival = self.configuration.engines.search(alias)
            self.engine_key = alias
            self.manager_rival = self.procesador.create_manager_engine(rival, 0, 0, 0)
            self.manager_rival.run_engine_params.update_var_time(180, 180, 0)
        if self.engine_key == "k30":
            self.manager_rival.set_option("UCI_LimitStrength", "true")
            self.manager_rival.set_option("UCI_Elo", str(self.elo))
            self.manager_rival.set_option("PlayStyle", self.play_style)

        self.main_window.active_game(True, False)
        self.pon_toolbar()
        self.set_dispatcher(self.player_has_moved_dispatcher)
        self.set_position(self.game.last_position)
        self.put_pieces_bottom(self.is_human_side_white)
        self.remove_hints(True, remove_back=True)
        self.show_side_indicator(True)
        self.pgn_refresh(True)
        self.show_info_extra()

        self.check_boards_setposition()

        self.game.set_tag("Event", _("Path to 2000"))

        player = self.configuration.x_player
        other = f"K30 {self.elo}" if self.engine_key == "k30" else self.manager_rival.engine.name
        self.set_label1(f"{_('Opponent')}: <b>{other}</b>")

        w, b = player, other
        if self.is_engine_side_white:
            w, b = b, w
        self.game.set_tag("White", w)
        self.game.set_tag("Black", b)
        if self.engine_key == "k30":
            self.game.set_tag("WhiteElo", str(self.elo))
            self.game.set_tag("BlackElo", str(self.elo))

        self.game.add_tag_timestart()
        return True

    def adjourn(self) -> bool:
        if self.state == ST_ENDGAME:
            return False
        if not self.ask_question(_("Do you want to adjourn the game?")):
            return False

        dic = {
            "ELO": self.elo,
            "IS_HUMAN_SIDE_WHITE": self.is_human_side_white,
            "HUMAN_HAS_MOVED": self.human_has_moved,
            "GAME_SAVE": self.game.save(),
        }
        if self.engine_key != "k30":
            dic["ENGINE_KEY"] = self.engine_key
        if self.play_style != "balanced":
            dic["PLAY_STYLE"] = self.play_style

        self.set_end_game()
        self.autosave()
        self._notify_end({"type": "adjourn", "dic": dic})
        self.close()
        return True

    def pon_toolbar(self):
        """Barra según el estado: mientras se juega rendirse/adjornar, al terminar cerrar."""
        if self.state == ST_ENDGAME:
            self.set_toolbar((TB_CLOSE, TB_CONFIG, TB_UTILITIES))
        else:
            self.set_toolbar((TB_CLOSE, TB_RESIGN, TB_ADJOURN, TB_CONFIG, TB_UTILITIES))

    def set_end_game(self, with_takeback=False):
        # La base añade reiniciar/repetir: aquí solo cerrar, configurar y utilidades
        super().set_end_game(with_takeback)
        self.pon_toolbar()

    def run_action(self, key):
        if key == TB_RESIGN:
            self.rendirse()

        elif key == TB_ADJOURN:
            self.adjourn()

        elif key == TB_CONFIG:
            self.configurar(with_sounds=True)

        elif key == TB_UTILITIES:
            self.menu_utilities_elo()

        elif key == TB_CLOSE:
            if self.closed:
                return
            if self.state == ST_ENDGAME or len(self.game) < 2:
                self.close()
                self._notify_end({"type": "closed"})
            elif self.human_has_moved:
                # Antes de perder la partida, dejar oportunidad de guardar la aplazada
                if not self.adjourn():
                    self.rendirse()

        elif key in self.procesador.li_opciones_inicio:
            self.procesador.run_action(key)

        else:
            self.routine_default(key)

    def final_x(self):
        if self.state == ST_ENDGAME:
            return True
        if not self.human_has_moved:
            return False
        return self.adjourn() or self.rendirse()

    def rendirse(self):
        if self.state == ST_ENDGAME:
            return True
        if not QTMessages.pregunta(
                self.main_window,
                _("Do you want to resign?"),
        ):
            return False
        self.game.resign(self.is_human_side_white)
        self.show_result()
        return True

    def play_next_move(self):
        if self.state == ST_ENDGAME:
            return

        self.state = ST_PLAYING

        self.human_is_playing = False
        self.put_view()
        is_white = self.game.last_position.is_white

        if self.game.is_finished():
            self.show_result()
            return

        is_rival = is_white == self.is_engine_side_white
        self.set_side_indicator(is_white)

        self.refresh()

        if is_rival:
            opening_move = self._required_opening_move()
            if opening_move is not None:
                self.move_the_pieces(opening_move.list_piece_moves, True)
                self.add_move(opening_move, False)
                self.play_next_move()
                return

            self.thinking(True)
            self.disable_all()

            rm_rival = self.manager_rival.play_game(self.game)

            self.thinking(False)
            if self.rival_has_moved(rm_rival):
                self.lirm_engine.append(rm_rival)
                if self.evaluate_rival_rm():
                    self.play_next_move()
                else:
                    self.show_result()
                    return
            elif self.game.is_finished():
                self.show_result()
            else:
                pass
        else:
            self.human_is_playing = True
            self.activate_side(is_white)

    def _required_opening_move(self):
        """La jugada scripted que toca en el ply actual, o None si ya no hay libro o no es jugable.

        Un libro corrupto o una partida reabierta fuera de secuencia no debe romper la partida:
        simplemente se juega sin apertura dirigida.
        """
        opening_moves = self.opening_moves
        move_index = len(self.game)
        if move_index >= len(opening_moves):
            return None

        uci = opening_moves[move_index]
        if len(uci) not in (4, 5):
            return None
        ok, _, move = Move.get_game_move(
            self.game,
            self.game.last_position,
            uci[:2],
            uci[2:4],
            uci[4:5],
        )
        return move if ok else None

    def show_result(self):
        self.state = ST_ENDGAME
        self.disable_all()
        self.human_is_playing = False

        mensaje, beep, player_win = self.game.label_result_player(self.is_human_side_white)

        self.beep_result(beep)

        if player_win:
            self.result = RS_WIN_PLAYER
        elif self.game.is_draw():
            self.result = RS_DRAW
        else:
            self.result = RS_WIN_OPPONENT

        self.mensaje(mensaje)
        self.set_end_game()
        self.autosave()

        self._notify_end({
            "type": "finished",
            "result": self.result,
            "human_is_white": self.is_human_side_white,
            "elo": self.elo,
            "move_count": len(self.game),
            "game_save": self.game.save(),
        })

    def player_has_moved_dispatcher(self, from_sq, to_sq, promotion=""):
        move = self.check_human_move(from_sq, to_sq, promotion)
        if not move:
            return False

        required_move = self._required_opening_move()
        if required_move is not None and move.movimiento().lower() != required_move.movimiento().lower():
            self.board.put_arrow_scvar([(required_move.from_sq, required_move.to_sq)])
            self.continue_human()
            return False

        self.move_the_pieces(move.list_piece_moves)

        self.add_move(move, True)
        self.play_next_move()
        return True

    def add_move(self, move, is_player_move):
        self.game.add_move(move)
        if is_player_move:
            self.human_has_moved = True

        self.put_arrow_sc(move.from_sq, move.to_sq)
        self.beep_extended(is_player_move)

        self.pgn_refresh(self.game.last_position.is_white)
        self.refresh()

        self.check_boards_setposition()

        self.pon_toolbar()

    def rival_has_moved(self, engine_response):
        from_sq = engine_response.from_sq
        to_sq = engine_response.to_sq

        promotion = engine_response.promotion

        ok, mens, move = Move.get_game_move(self.game, self.game.last_position, from_sq, to_sq, promotion)
        if ok:
            self.move_the_pieces(move.list_piece_moves, True)
            self.add_move(move, False)
            return True
        else:
            return False
