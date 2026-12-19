from PySide6 import QtCore, QtWidgets

from Code.Databases import DBgames, WDB_Summary
from Code.Kibitzers import WKibCommon
from Code.QT import Colocacion, Controles, FormLayout, Iconos, QTMessages


class WKibDBSummary(WKibCommon.WKibCommon):
    def __init__(self, cpu):
        WKibCommon.WKibCommon.__init__(self, cpu, Iconos.Databases())

        self.db = DBgames.DBgames(self.kibitzer.path_exe)
        self.reccount = 0

        self.wsummary = WDB_Summary.WSummaryBase(self, self.db)
        self.grid = self.wsummary.grid
        self.grid.set_height_row(cpu.configuration.x_pgn_rowheight)
        self.grid.font_type(puntos=cpu.configuration.x_pgn_fontpoints)
        self.wsummary.grid_doble_click = self.grid_doble_click
        self.wsummary.grid_tecla_control = self.grid_tecla_control
        self.wsummary.grid_cambiado_registro = self.grid_cambiado_registro

        li_acciones = (
            (_("Quit"), Iconos.Kibitzer_Close(), self.finalize),
            (_("Continue"), Iconos.Kibitzer_Play(), self.play),
            (_("Pause"), Iconos.Kibitzer_Pause(), self.pause),
            (_("Original position"), Iconos.HomeBlack(), self.home),
            (_("Takeback"), Iconos.Kibitzer_Back(), self.takeback),
            (_("Manual position"), Iconos.Kibitzer_Voyager(), self.set_position),
            (_("Rebuild"), Iconos.Reindexar(), self.rebuild),
            (_("Show/hide board"), Iconos.Kibitzer_Board(), self.config_board),
            (
                f"{_('Enable')}: {_('window on top')}",
                Iconos.Pin(),
                self.window_top,
            ),
            (
                f"{_('Disable')}: {_('window on top')}",
                Iconos.Unpin(),
                self.window_bottom,
            ),
        )
        self.tb = Controles.TBrutina(self, li_acciones, with_text=False, icon_size=24)
        self.tb.set_action_visible(self.play, False)

        self.status = QtWidgets.QStatusBar(self)
        self.status.setFixedHeight(22)

        ly_data = Colocacion.V().control(self.wsummary).control(self.status)
        ly_board = Colocacion.H().control(self.board).otro(ly_data)
        layout = Colocacion.V().control(self.tb).espacio(-8).otro(ly_board).margen(3)
        self.setLayout(layout)

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.cpu.check_input)
        self.timer.start(500)

        self.restore_video(self.dic_video)
        self.set_flags()

        if not self.show_board:
            self.board.hide()

        self.show_status()

    def orden_game(self, game):
        self.game = game
        if self.siPlay:
            position = game.last_position
            self.is_white = position.is_white
            self.board.set_position(position)
            self.board.activate_side(self.is_white)
            self.wsummary.update_pv(game.pv())
            self.place_arrow(self.grid.recno())
            self.show_status()

        self.test_tb_home()

    def grid_doble_click(self, _grid, row, _obj_column):
        self.play_move(row)

    def grid_tecla_control(self, _grid, k, _is_shift, _is_control, _is_alt):
        if k in (QtCore.Qt.Key.Key_Enter, QtCore.Qt.Key.Key_Return):
            self.play_move(self.grid.recno())
        return True

    def play_move(self, row):
        if not self.game or not self.wsummary.isnt_row_with_totals(row):
            return
        dic = self.wsummary.liMoves[row]
        pvmove = dic.get("pvmove")
        if not pvmove:
            return
        self.game.read_pv(pvmove)
        self.reset()

    def grid_cambiado_registro(self, _grid, row, _obj_column):
        self.place_arrow(row)

    def place_arrow(self, row):
        pvmove = None
        if row >= 0 and self.wsummary.isnt_row_with_totals(row):
            pvmove = self.wsummary.liMoves[row].get("pvmove")
        if pvmove:
            self.board.put_arrow_sc(pvmove[:2], pvmove[2:4])
        elif self.board.arrow_sc:
            self.board.arrow_sc.hide()

    def rebuild(self):
        if not self.db.has_result_field():
            QTMessages.message_error(self, _("This database does not have a RESULT field"))
            return

        li_gen = [
            (None, None),
            (None, _("Select the number of half-moves <br> for each game to be considered")),
            (None, None),
        ]
        config = FormLayout.Spinbox(_("Depth"), 0, 999, 50)
        li_gen.append((config, self.db.depth_stat()))

        resultado = FormLayout.fedit(li_gen, title=_("Rebuild"), parent=self, icon=Iconos.Reindexar())
        if resultado is None:
            return
        _accion, li_resp = resultado
        depth = li_resp[0]

        self.db.all_reccount()  # rebuild_stat necesita tener leidos todos los rowids

        bp_tmp = QTMessages.ProgressBarWithTime(self, _("Rebuilding"))
        bp_tmp.mostrar()

        def dispatch(recno, reccount):
            if reccount != self.reccount:
                self.reccount = reccount
                bp_tmp.set_total(reccount)
            bp_tmp.pon(recno)
            return not bp_tmp.is_canceled()

        self.db.rebuild_stat(dispatch, depth)
        bp_tmp.cerrar()
        if self.game:
            self.reset()
        else:
            self.show_status()

    def show_status(self):
        if not self.db.with_db_stat:
            message = f"{_('Summary')}: {_('Rebuild')} ({_('Opening explorer')})"
        else:
            li = self.wsummary.liMoves
            games = li[-1]["games"] if li else 0
            message = f"{_('Games')}: {games}  ||  {_('Depth')}: {self.db.depth_stat()}"
        self.status.showMessage(message, 0)

    def finalizar(self):
        WKibCommon.WKibCommon.finalizar(self)
        if self.db is not None:
            self.db.close()
            self.db = None
        self.siPlay = False
