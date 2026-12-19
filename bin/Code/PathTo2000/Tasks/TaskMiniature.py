from PySide6 import QtCore

from Code.Base import Game
from Code.Base.Constantes import (
    GT_LEARN_PLAY,
    ST_ENDGAME,
    ST_PLAYING,
    TB_CLOSE,
    TB_CONFIG,
    TB_REINIT,
    TB_UTILITIES,
)
from Code.ManagerBase import Manager
from Code.PathTo2000 import Utils2000
from Code.QT import QTMessages, QTUtils

PREVIEW_MOVE_DELAY_MS = {1: 4000, 2: 3500, 3: 3000, 4: 2500, 5: 2000, 6: 1500}
PREVIEW_START_DELAY_MS = 1000
PREVIEW_BEFORE_ATTEMPT_MS = 4000


class ManagerMiniature(Manager.Manager):
    def start(
            self,
            game_obj: Game.Game,
            human_is_white: bool,
            attempts_used: int,
            max_attempts: int,
            on_result,
            on_close,
            level: int = 1,
    ) -> None:
        self.source_game = game_obj
        self.human_is_white = human_is_white
        self.attempts_used = max(0, int(attempts_used))
        self.max_attempts = max(1, int(max_attempts))
        self.on_result = on_result
        self.on_close = on_close
        self.preview_delay_ms = PREVIEW_MOVE_DELAY_MS.get(int(level), PREVIEW_MOVE_DELAY_MS[6])
        self.result_sent = False
        self.closed = False
        self.repetition_generation = 0
        self.game_type = GT_LEARN_PLAY
        self.is_competitive = False
        self.is_tutor_enabled = False
        self.main_window.set_activate_tutor(False)
        self.set_toolbar((TB_CLOSE, TB_REINIT, TB_CONFIG, TB_UTILITIES))
        self._start_repetition()

    def _start_repetition(self, message=None) -> None:
        self.repetition_generation += 1
        generation = self.repetition_generation
        self.solution_index = 0
        self.result_sent = False
        self.input_enabled = False
        self.game = Game.Game()
        self.game.set_position(self.source_game.first_position)

        self.state = ST_PLAYING
        self.human_is_playing = False
        self.is_human_side_white = self.human_is_white
        self.is_engine_side_white = not self.human_is_white

        self.main_window.active_game(True, False)
        self.main_window.remove_hints(True, False)
        self.set_dispatcher(self.player_has_moved_dispatcher)
        self.disable_all()
        self.set_position(self.game.last_position)
        self.show_side_indicator(True)
        self.put_pieces_bottom(self.human_is_white)
        self.pgn_refresh(True)
        self.check_boards_setposition()

        white = self.source_game.get_tag("WHITE")
        black = self.source_game.get_tag("BLACK")
        self.set_label1(f"{white}-{black} · {self.attempts_used + 1}/{self.max_attempts}")
        self.set_label2("")

        if message is not None:
            QTMessages.message(self.main_window, message)
        QtCore.QTimer.singleShot(PREVIEW_START_DELAY_MS, lambda: self._play_preview_move(generation))

    def _play_preview_move(self, generation: int) -> None:
        if self.closed or generation != self.repetition_generation or self.result_sent:
            return

        if self.solution_index >= len(self.source_game):
            QtCore.QTimer.singleShot(PREVIEW_BEFORE_ATTEMPT_MS, lambda: self._begin_user_attempt(generation))
            return

        expected = self.source_game.move(self.solution_index).movimiento().lower()
        move = Utils2000.solution_move(self.game, expected)
        if move is None:
            QTMessages.message_bold(self.main_window, _("That's not the right move"))
            self._finish_repetition(False)
            return

        self.add_move_base(move, False, True)
        self.set_side_indicator(self.game.last_position.is_white)
        self.solution_index += 1
        last_move = self.solution_index == len(self.source_game)
        delay = PREVIEW_BEFORE_ATTEMPT_MS if last_move else self.preview_delay_ms
        callback = self._begin_user_attempt if last_move else self._play_preview_move
        QtCore.QTimer.singleShot(delay, lambda: callback(generation))

    def _begin_user_attempt(self, generation: int) -> None:
        if self.closed or generation != self.repetition_generation or self.result_sent:
            return

        self.solution_index = 0
        self.game = Game.Game()
        self.game.set_position(self.source_game.first_position)
        self.set_position(self.game.last_position)
        self.pgn_refresh(True)
        self.check_boards_setposition()
        self.input_enabled = True

        if not self._play_opponent_moves():
            return
        self._activate_current_side()
        QTUtils.refresh_gui()

    def _activate_current_side(self) -> None:
        self.state = ST_PLAYING
        self.human_is_playing = True
        self.activate_side(self.game.last_position.is_white)

    def _play_opponent_moves(self) -> bool:
        while self.solution_index < len(self.source_game):
            if self.game.last_position.is_white == self.human_is_white:
                break

            expected = self.source_game.move(self.solution_index).movimiento().lower()
            move = Utils2000.solution_move(self.game, expected)
            if move is None:
                QTMessages.message_bold(self.main_window, _("That's not the right move"))
                self._finish_repetition(False)
                return False

            self.add_move_base(move, False, True)
            self.solution_index += 1

        if self.solution_index == len(self.source_game):
            self._finish_repetition(True)
            return False
        return True

    def player_has_moved_dispatcher(self, from_sq, to_sq, promotion=""):
        if not self.input_enabled:
            return False

        move = self.check_human_move(from_sq, to_sq, promotion)
        if not move:
            return False

        expected = (
            self.source_game.move(self.solution_index).movimiento().lower()
            if self.solution_index < len(self.source_game)
            else ""
        )
        if move.movimiento().lower() != expected:
            self.beep_error()
            self._finish_repetition(False, _("Wrong move. Watch the complete game again."), retry=True)
            return False

        self.add_move_base(move, True, True)
        self.solution_index += 1
        if not self._play_opponent_moves():
            return True

        self._activate_current_side()
        return True

    def _finish_repetition(self, successful: bool, message=None, retry=False) -> None:
        if self.result_sent:
            return
        self.result_sent = True
        self.attempts_used += 1
        self.input_enabled = False
        if self.on_result:
            self.on_result(successful)

        if successful:
            message = _("Miniature completed")
        elif message is None:
            message = _("Repetition failed")

        if retry and self.attempts_used < self.max_attempts:
            self._start_repetition(message)
            return
        if retry:
            message = _("Wrong move. Maximum number of attempts reached.")

        self._finish_task(message)

    def _finish_task(self, message) -> None:
        self.repetition_generation += 1
        self.state = ST_ENDGAME
        self.human_is_playing = False
        self.disable_all()
        self.set_toolbar((TB_CLOSE, TB_CONFIG, TB_UTILITIES))
        QTMessages.temporary_message(self.main_window, message, 2)

    def run_action(self, key) -> None:
        if key == TB_CLOSE:
            self._close_task()
        elif key == TB_REINIT:
            self._start_repetition()
        elif key == TB_CONFIG:
            self.configurar(with_sounds=True)
        elif key == TB_UTILITIES:
            self.utilities()
        elif key in self.procesador.li_opciones_inicio:
            self.procesador.run_action(key)
        else:
            self.routine_default(key)

    def _close_task(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.repetition_generation += 1
        if not self.result_sent and self.on_result:
            self.on_result(None)
        callback = self.on_close
        self.on_result = None
        self.on_close = None
        self.procesador.start()
        if callback:
            callback()

    def final_x(self) -> bool:
        self._close_task()
        return False

    def end_game(self) -> None:
        self._close_task()
