import time

from Code.Base import Move, Position
from Code.Base.Constantes import (
    GT_TURN_ON_LIGHTS,
    ST_ENDGAME,
    ST_PLAYING,
    TB_ADVICE,
    TB_CLOSE,
    TB_CONFIG,
    TB_NEXT,
    TB_REINIT,
    TB_UTILITIES,
)
from Code.ManagerBase import Manager
from Code.QT import QTMessages, QTUtils
from Code.TurnOnLights import TurnOnLights


class ManagerTurnOnLights(Manager.Manager):
    reiniciando: bool
    num_theme: int
    num_block: int
    calculation_mode: bool
    lb_previous: str | None
    num_line: int
    num_lines: int
    num_moves: int
    ini_time: float | None
    tol: TurnOnLights.TurnOnLights
    block: TurnOnLights.TolBlock
    penalty_error: float
    penalty_help: float
    av_seconds: float | None
    total_time_used: float
    errores: int
    line: TurnOnLights.TolLine
    num_move: int
    base_time: float
    error: str
    dicFENayudas: dict
    penaltyError: float
    penaltyHelp: float

    def start(
            self,
            num_theme,
            num_block,
            tol,
            on_result=None,
            on_close=None,
            maximum_errors=None,
            maximum_hints=None,
    ):

        if hasattr(self, "reiniciando"):
            if self.reiniciando:
                return
        self.reiniciando = True

        self.num_theme = num_theme
        self.num_block = num_block
        self.tol = tol
        self.on_result = on_result
        self.on_close = on_close
        self.maximum_errors = maximum_errors
        self.maximum_hints = maximum_hints
        self.task_result = None
        self.block = self.tol.get_block(self.num_theme, self.num_block)
        self.block.shuffle()

        self.calculation_mode = self.tol.is_calculation_mode()
        self.penaltyError = self.block.penalty_error(self.calculation_mode)
        self.penaltyHelp = self.block.penalty_help(self.calculation_mode)
        # self.factorDistancia = self.block.factorDistancia() # No se usa es menor que 1.0

        self.av_seconds = self.block.av_seconds()
        if self.av_seconds:
            cat, ico = self.block.cqualification(self.calculation_mode)
            self.lb_previous = f'{cat} - {self.av_seconds:0.2f}"'
        else:
            self.lb_previous = None
        self.num_line = 0
        self.num_lines = len(self.block)
        self.num_moves = 0

        self.total_time_used = 0.0
        self.hints = 0
        self.errores = 0
        self.dicFENayudas = {}  # se muestra la arrow a partir de dos del mismo

        self.game_type = GT_TURN_ON_LIGHTS

        self.human_is_playing = False

        self.is_tutor_enabled = False
        self.main_window.set_activate_tutor(False)
        self.ayudas_iniciales = 0

        self.main_window.active_game(True, False)
        self.main_window.remove_hints(True, True)
        self.set_dispatcher(self.player_has_moved_dispatcher)
        self.show_side_indicator(True)

        self.reiniciando = False

        self.next_line_run()

    def pon_rotulos(self, xnext):
        r1 = _("Calculation mode") if self.calculation_mode else _("Memory mode")
        r1 += f"<br>{self.line.label}"

        if self.lb_previous:
            r1 += f"<br><b>{self.lb_previous}</b>"
        if self.num_line:
            av_secs, txt = self.block.calc_current(
                self.num_line - 1,
                self.total_time_used,
                self.errores,
                self.hints,
                self.calculation_mode,
            )
            r1 += f'<br><b>{_("Current")}: {txt} - {av_secs:0.2f}"'
        self.set_label1(r1)
        if xnext is not None:
            r2 = "<b>%d/%d</b>" % (self.num_line + xnext, self.num_lines)
        else:
            r2 = None
        self.set_label2(r2)

    def next_line(self):
        if self.num_line < self.num_lines:
            self.line = self.block.line(self.num_line)
            self.num_move = -1
            self.ini_time = None

            cp = Position.Position()
            cp.read_fen(self.line.fen)
            self.game.set_position(cp)

            is_white = cp.is_white
            self.is_human_side_white = is_white
            self.is_engine_side_white = not is_white
            self.set_position(self.game.last_position)
            self.put_pieces_bottom(is_white)
            self.pgn_refresh(True)

            self.game.pending_opening = False
            self.pon_rotulos(1)

    def next_line_run(self):
        li_options = [TB_CLOSE, TB_ADVICE, TB_REINIT]
        self.set_toolbar(li_options)

        self.next_line()

        QTUtils.refresh_gui()

        self.check_boards_setposition()

        self.state = ST_PLAYING

        self.play_next_move()

    def run_action(self, key):
        if key == TB_CLOSE:
            self.end_game()

        elif key == TB_ADVICE:
            self.get_help()

        elif key == TB_REINIT:
            self.reiniciar()

        elif key == TB_CONFIG:
            self.configurar(with_sounds=True)

        elif key == TB_UTILITIES:
            self.utilities()

        elif key == TB_NEXT:
            self.next_line_run()

        else:
            self.routine_default(key)

    def reiniciar(self):
        if self.state == ST_PLAYING:
            if self.ini_time:
                self.total_time_used += time.monotonic() - self.ini_time
        if self.total_time_used:
            self.block.new_reinit(self.total_time_used, self.errores, self.hints)
            self.total_time_used = 0.0
            TurnOnLights.write_tol(self.tol)
        self.main_window.active_information_pgn(False)
        self.start(
            self.num_theme,
            self.num_block,
            self.tol,
            on_result=self.on_result,
            on_close=self.on_close,
            maximum_errors=self.maximum_errors,
            maximum_hints=self.maximum_hints,
        )

    def play_next_move(self):
        if self.state == ST_ENDGAME:
            return

        self.state = ST_PLAYING

        self.human_is_playing = False
        self.put_view()

        is_white = self.game.last_position.is_white

        self.set_side_indicator(is_white)
        self.refresh()

        si_rival = is_white == self.is_engine_side_white

        self.num_move += 1
        if self.num_move >= self.line.total_moves():
            self.end_line()
            return

        if si_rival:
            pv = self.line.get_move(self.num_move)
            from_sq, to_sq, promotion = pv[:2], pv[2:4], pv[4:]
            self.rival_has_moved(from_sq, to_sq, promotion)
            self.play_next_move()

        else:
            self.human_is_playing = True
            self.base_time = time.monotonic()
            if not (
                self.calculation_mode and self.ini_time is None
            ):  # Se inicia salvo que sea el principio de la linea
                self.ini_time = self.base_time
            self.activate_side(is_white)
            if self.calculation_mode:
                self.board.set_dispatch_move(self.dispatch_move)

    def dispatch_move(self):
        if self.ini_time is None:
            self.ini_time = time.monotonic()

    def end_line(self):
        self.num_line += 1
        islast_line = self.num_line == self.num_lines
        if islast_line:
            # Previous
            ant_tm = self.block.av_seconds()
            ant_done = self.tol.done_level()
            ant_cat_level, nada = self.tol.cat_num_level()
            ant_cat_global = self.tol.cat_global()

            num_moves = self.block.num_movements()
            ta = self.total_time_used + self.errores * self.penaltyError + self.hints * self.penaltyHelp
            tm: float = ta / num_moves
            self.block.new_result(tm, self.total_time_used, self.errores, self.hints)
            TurnOnLights.write_tol(self.tol)
            cat_block, ico = TurnOnLights.qualification(tm, self.calculation_mode)
            cat_level, ico = self.tol.cat_num_level()
            cat_global = self.tol.cat_global()

            txt_more_time = ""
            txt_more_cat = ""
            txt_more_line = ""
            txt_more_global = ""
            if ant_tm is None or tm < ant_tm:
                txt_more_time = f'<span style="color:red">{_("New record")}</span>'
                done = self.tol.done_level()
                if done and (not ant_done):
                    if not self.tol.islast_level():
                        txt_more_line = f"{_('Open the next level')}<hr>"
                if cat_level != ant_cat_level:
                    txt_more_cat = f'<span style="color:red">{_("New")}</span>'
                if cat_global != ant_cat_global:
                    txt_more_global = f'<span style="color:red">{_("New")}</span>'

            c_errores = (
                '<tr><td align=right> %s </td><td> %d (x%d"=%d")</td></tr>'
                % (
                    _("Errors"),
                    self.errores,
                    self.penaltyError,
                    self.errores * self.penaltyError,
                )
                if self.errores
                else ""
            )
            c_ayudas = (
                '<tr><td align=right> %s </td><td> %d (x%d"=%d")</td></tr>'
                % (
                    _("Hints"),
                    self.hints,
                    self.penaltyHelp,
                    self.hints * self.penaltyHelp,
                )
                if self.hints
                else ""
            )
            mens = (
                f"<hr><center><big>{_('You have finished this block of positions')}</big><hr><table>"
                f'<tr><td align=right> {_("Time used")} </td><td> {self.total_time_used:0.2f}"</td></tr>'
                f"{c_errores}"
                f"{c_ayudas}"
                f'<tr><td align=right> {_("Time assigned")}: </td><td> {ta:0.2f}" {txt_more_time}</td></tr>'
                f'<tr><td align=right> {_("Total moves")}: </td><td> {num_moves}</td></tr>'
                f'<tr><td align=right> {_("Average time")}: </td><td> {tm:0.2f}"</td></tr>'
                f"<tr><td align=right> {_('Block qualification')}: </td><td> {cat_block}</td></tr>"
                f"<tr><td align=right> {_('Level qualification')}: </td><td> {cat_level} {txt_more_cat}</td></tr>"
                f"<tr><td align=right> {_('Global qualification')}: </td><td> {cat_global} {txt_more_global}</td></tr>"
                f"</table></center><hr>"
                f"{txt_more_line}"
            )
            self.pon_rotulos(None)
            QTMessages.message_bold(self.main_window, mens, _("Result"))
            success = (
                (self.maximum_errors is None or self.errores <= self.maximum_errors)
                and (self.maximum_hints is None or self.hints <= self.maximum_hints)
            )
            self.task_result = success
            if self.on_result is not None:
                self.on_result(success)
                self.on_result = None
            self.total_time_used = 0

        else:
            if (self.tol.go_fast is True) or ((self.tol.go_fast is None) and self.tol.work_level > 0):
                self.next_line_run()
                return
            QTMessages.temporary_message(self.main_window, _("Line completed"), 1.3)
            self.pon_rotulos(0)

        self.state = ST_ENDGAME
        self.disable_all()

        li_options = [TB_CLOSE, TB_REINIT, TB_CONFIG, TB_UTILITIES]

        if not islast_line:
            li_options.append(TB_NEXT)

        self.set_toolbar(li_options)

    def player_has_moved_dispatcher(self, from_sq, to_sq, promotion=""):
        if self.ini_time is None:
            self.ini_time = self.base_time
        end_time = time.monotonic()
        move = self.check_human_move(from_sq, to_sq, promotion)
        if not move:
            return False

        movimiento = move.movimiento().lower()
        if movimiento == self.line.get_move(self.num_move).lower():
            self.move_the_pieces(move.list_piece_moves)
            self.add_move(move, True)
            self.error = ""
            self.total_time_used += end_time - self.ini_time
            self.play_next_move()
            return True

        self.errores += 1
        self.continue_human()
        return False

    def add_move(self, move, is_player_move):
        self.game.add_move(move)
        self.check_boards_setposition()

        self.put_arrow_sc(move.from_sq, move.to_sq)
        self.beep_extended(is_player_move)

        self.pgn_refresh(self.game.last_position.is_white)
        self.refresh()

    def rival_has_moved(self, from_sq, to_sq, promotion):
        ok, mens, move = Move.get_game_move(self.game, self.game.last_position, from_sq, to_sq, promotion)
        self.move_the_pieces(move.list_piece_moves, True)
        self.add_move(move, False)
        self.error = ""

    def get_help(self):
        self.hints += 1
        mov = self.line.get_move(self.num_move).lower()
        self.board.mark_position(mov[:2])
        fen = self.game.last_position.fen()
        if fen not in self.dicFENayudas:
            self.dicFENayudas[fen] = 1
        else:
            self.dicFENayudas[fen] += 1
            if self.dicFENayudas[fen] > 2:
                self.put_arrow_sc(mov[:2], mov[2:4])

    def end_game(self):
        self.procesador.start()
        if self.task_result is None and self.on_result is not None:
            self.on_result(None)
            self.on_result = None
        if self.on_close is not None:
            self.on_close()
            return
        self.procesador.show_turn_on_ligths(self.tol.name)

    def final_x(self):
        self.procesador.start()
        return False

    def current_pgn(self):
        resp = f'[Event "{_("Turn on the lights")}"]\n'
        resp += f'[Site "{self.line.label.replace("<br>", " ").strip()}"]\n'
        resp += f'[FEN "{self.game.first_position.fen()}"\n'

        resp += f"\n{self.game.pgn_base()}"

        return resp
