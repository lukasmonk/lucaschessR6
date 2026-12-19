import time

from PySide6 import QtCore, QtWidgets

import Code
from Code.Base import Position
from Code.Board import Board2
from Code.Coordinates import CoordinatesBasic
from Code.QT import Colocacion, Controles, Iconos, LCDialog, QTDialogs, QTMessages, QTUtils


class WRunCoordinatesBasic(LCDialog.LCDialog):
    square_object: str
    square_next: str

    def __init__(self, owner, db_coordinates, is_white, config, minimum_score=None,
                 time_limit=30, with_continue: bool=True):

        LCDialog.LCDialog.__init__(self, owner, _("Coordinates"), Iconos.Blocks(), "runcoordinatesbasic")

        self.configuration = Code.configuration
        self.is_white = is_white
        self.db_coordinates = db_coordinates
        self.coordinates = None
        self.current_score = 0
        self.working = False
        self.time_ini = None
        self.minimum_score = minimum_score
        self.time_limit = time_limit
        self.task_result = None
        self.with_continue = with_continue

        conf_board = self.configuration.config_board("RUNCOORDINATESBASIC", self.configuration.size_base())

        self.board = Board2.BoardEstaticoMensaje(self, conf_board, None, 0.6)
        self.board.draw_window()
        self.board.lock_rotation(True)
        self.board.set_side_bottom(self.is_white)
        if config.with_pieces:
            self.cp_initial = Position.Position()
            self.cp_initial.set_pos_initial()
            self.board.set_position(self.cp_initial)
        if not config.with_coordinates:
            self.board.show_coordinates(False)
        self.board.set_side_indicator(self.is_white)

        font = Controles.FontType(puntos=26, peso=500)

        lb_score_k = Controles.LB(self, _("Score")).set_font(font)
        self.lb_score = Controles.LB(self, self.score_text(0)).set_font(font)

        self.tb = QTDialogs.LCTB(self)
        self.tb.new(_("Close"), Iconos.MainMenu(), self.finalize)
        self.tb.new(_("Begin"), Iconos.Empezar(), self.begin)
        if self.with_continue:
            self.tb.new(_("Continue"), Iconos.Pelicula_Seguir(), self.seguir)

        self.show_tb(self.finalize, self.begin)

        ly_info = Colocacion.G()
        ly_info.controlc(lb_score_k, 0, 0).controlc(self.lb_score, 1, 0)

        ly_right = Colocacion.V().control(self.tb).relleno().otro(ly_info).relleno()

        w = QtWidgets.QWidget(self)
        w.setLayout(ly_right)
        w.setMinimumWidth(240)

        ly_center = Colocacion.H().control(self.board).control(w).margen(3)

        self.setLayout(ly_center)

        self.restore_video()
        self.adjustSize()

    def new_try(self):
        self.coordinates = CoordinatesBasic.CoordinatesBasic(self.is_white)
        self.coordinates.new_try()
        self.current_score = 0
        self.task_result = None
        self.lb_score.set_text(self.score_text(0))
        self.working = True
        self.time_ini = time.monotonic()
        QtCore.QTimer.singleShot(1000, self.comprueba_time)

    def score_text(self, score):
        if self.minimum_score is not None:
            return f"{score} / {self.minimum_score}"
        return str(score)

    def end_work(self):
        self.working = False
        self.coordinates.new_done(self.current_score)
        self.db_coordinates.save(self.coordinates)
        if self.minimum_score is not None:
            self.task_result = self.coordinates.score >= self.minimum_score
            result = f"{self.coordinates.score} / {self.minimum_score}"
        else:
            result = str(self.coordinates.score)
        QTMessages.message(self, f"{_('Ended')}\n\n{_('Result')}: {result}\n")
        self.board.pon_textos("", "", 1)
        if self.with_continue:
            self.show_tb(self.finalize, self.seguir)
        else:
            self.finalize()

    def comprueba_time(self):
        if self.working:
            dif_time = time.monotonic() - self.time_ini
            if dif_time >= self.time_limit:
                self.end_work()
            else:
                tm = 1000 if dif_time > 1.0 else dif_time * 1000
                QtCore.QTimer.singleShot(tm, self.comprueba_time)

    def begin(self):
        self.seguir()

    def seguir(self):
        self.new_try()
        self.show_tb(self.finalize)
        self.go_next()

    def go_next(self):
        if self.working:
            self.square_object, self.square_next = self.coordinates.next()
            self.board.pon_textos(self.square_object, self.square_next, 0.8)
            QTUtils.refresh_gui()

    def pulsada_celda(self, celda):
        if self.working:
            if celda == self.square_object:
                self.current_score += 1
                self.lb_score.set_text(self.score_text(self.current_score))
                if self.minimum_score is not None and self.current_score >= self.minimum_score:
                    self.end_work()
                else:
                    self.go_next()
            else:
                QTMessages.message_error(self, f"{_('Error')}: {celda} ≠ {self.square_object}")
                self.end_work()

    def closeEvent(self, event):
        self.working = False
        self.save_video()
        event.accept()

    def finalize(self):
        self.working = False
        self.save_video()
        self.reject()

    def show_tb(self, *lista):
        for opc in self.tb.dic_toolbar:
            self.tb.set_action_visible(opc, opc in lista)
        QTUtils.refresh_gui()
