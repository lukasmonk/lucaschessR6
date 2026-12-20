import time

from Code.Base import Game
from Code.Base.Constantes import (
    GT_NOTE_DOWN,
    ST_ENDGAME,
    ST_PLAYING,
    TB_CANCEL,
    TB_CLOSE,
    TB_CONFIG,
    TB_EBOARD,
    TB_REINIT,
    TB_UTILITIES,
)
from Code.ManagerBase import Manager
from Code.QT import QTDialogs
from Code.SQL import UtilSQL
from Code.Z import Util


class ManagerWritingDown(Manager.Manager):
    game_objetivo = None
    total_jugadas = 0
    jugada_actual = 0
    ayudas_recibidas = 0
    errores = 0
    canceled = False
    si_blancas_abajo = True
    si_terminar = False
    vtime = 0.0
    informacion_activable = False

    def start(self, game_objetivo: Game.Game, si_blancas_abajo: bool):
        self.game_type = GT_NOTE_DOWN
        self.game_objetivo = game_objetivo
        self.jugada_actual = -1
        self.total_jugadas = len(self.game_objetivo)
        self.board.show_coordinates(False)

        self.ayudas_recibidas = 0
        self.errores = 0
        self.canceled = False

        self.main_window.set_activate_tutor(False)
        self.si_blancas_abajo = si_blancas_abajo
        self.put_pieces_bottom(self.si_blancas_abajo)
        self.show_side_indicator(True)
        self.si_terminar = False
        self.main_window.pon_toolbar((TB_CLOSE,))
        self.main_window.show_option_toolbar(TB_CLOSE, False)
        self.main_window.show_option_toolbar(TB_EBOARD, False)
        self.informacion_activable = False
        self.main_window.active_information_pgn(False)
        self.main_window.active_game(False, False)
        self.set_activate_tutor(False)
        self.remove_hints()
        self.put_view()
        self.set_label1("")
        self.set_label2("")

        self.state = ST_PLAYING

        self.disable_all()

        self.vtime = 0.0

        self.play_next_move()

    def play_next_move(self):
        while True:
            if self.state == ST_ENDGAME:
                return False

            self.state = ST_PLAYING

            self.jugada_actual += 1
            if self.jugada_actual >= self.total_jugadas:
                self.finalizar()
                return False

            self.put_pieces_bottom(self.si_blancas_abajo)

            self.set_position(self.game.last_position)

            is_white = self.game.is_white()

            self.set_side_indicator(is_white)
            move = self.game_objetivo.move(self.jugada_actual)
            self.game.add_move(move)

            self.move_the_pieces(move.list_piece_moves, True)
            self.board.put_arrow_sc(move.from_sq, move.to_sq)

            tm = time.monotonic()

            w = QTDialogs.ReadAnnotation(self.main_window, move.pgn_translated())
            if not w.exec():
                self.canceled = True
                self.finalizar()
                return False

            self.vtime += time.monotonic() - tm
            con_ayuda, errores = w.resultado
            if con_ayuda:
                self.ayudas_recibidas += 1
            self.errores += errores

            self.refresh()

    def run_action(self, key: str):
        if key == TB_REINIT:
            self.game = Game.Game(first_position=self.game_objetivo.first_position)
            self.start(self.game_objetivo, self.si_blancas_abajo)

        elif key in (TB_CANCEL, TB_CLOSE):
            self.board.show_coordinates(True)
            self.procesador.start()
            self.procesador.show_anotar()

        elif key == TB_CONFIG:
            self.configurar()

        elif key == TB_UTILITIES:
            self.utilities()

        else:
            self.routine_default(key)

    def final_x(self):
        self.board.show_coordinates(True)
        return True

    def finalizar(self):
        self.informacion_activable = True
        self.board.show_coordinates(True)
        self.main_window.active_game(True, False)
        self.remove_hints()
        if self.is_competitive:
            self.set_toolbar((TB_CLOSE, TB_CONFIG, TB_UTILITIES))
        else:
            self.set_toolbar((TB_CLOSE, TB_REINIT, TB_CONFIG, TB_UTILITIES))
        if self.canceled:
            self.game = self.game_objetivo
        self.goto_end()
        blancas, negras, fecha, event, result = "", "", "", "", ""
        for key, value in self.game_objetivo.li_tags:
            key = key.upper()
            if key == "WHITE":
                blancas = value
            elif key == "BLACK":
                negras = value
            elif key == "DATE":
                fecha = value
            elif key == "EVENT":
                event = value
            elif key == "RESULT":
                result = value

        self.set_label1(
            "%s - %s<br> %s: <b>%s</b><br>%s: <b>%s</b><br>%s: <b>%s</b>"
            % (
                fecha,
                event,
                _("White"),
                blancas,
                _("Black"),
                negras,
                _("Result"),
                result,
            )
        )
        numjug = self.jugada_actual
        if numjug > 0:
            self.set_label2(
                '%s: <b>%d</b><br>%s: %0.2f"<br>%s: <b>%d</b><br>%s: <b>%d</b>'
                % (
                    _("Half-moves"),
                    numjug,
                    _("Average time"),
                    self.vtime / numjug,
                    _("Errors"),
                    self.errores,
                    _("Hints"),
                    self.ayudas_recibidas,
                )
            )
            if numjug > 2:
                db = UtilSQL.DictSQL(self.configuration.paths.file_writing_down())
                f = Util.today()
                key = "%04d-%02d-%02d %02d:%02d:%02d" % (
                    f.year,
                    f.month,
                    f.day,
                    f.hour,
                    f.minute,
                    f.second,
                )
                db[key] = {
                    "PC": self.game_objetivo.save(),
                    "MOVES": numjug,
                    "TIME": self.vtime / numjug,
                    "HINTS": self.ayudas_recibidas,
                    "ERRORS": self.errores,
                    "COLOR": self.si_blancas_abajo,
                    "TOTAL_MOVES": len(self.game_objetivo),
                }
                db.close()
