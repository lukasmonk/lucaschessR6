from PySide6 import QtCore, QtWidgets

import Code
from Code.Analysis import Analysis
from Code.Analysis.AnalysisShow import AnalysisIndexes
from Code.Analysis.AnalysisShow import GridSummary
from Code.Analysis.AnalysisShow import Histogram
from Code.Base import Move
from Code.Base.Constantes import ENDGAME, MIDDLEGAME, OPENING
from Code.Board import Board
from Code.Nags import Nags
from Code.Openings import OpeningsStd
from Code.QT import Colocacion, Columnas, Controles, Delegados, Grid, Iconos, LCDialog, QTMessages, ScreenUtils


class WAnalisisGraph(LCDialog.LCDialog):
    def __init__(self, wowner, manager, alm):
        titulo = _("Result of analysis")
        icono = Iconos.Estadisticas()
        extparam = "estadisticasv6"
        LCDialog.LCDialog.__init__(self, wowner, titulo, icono, extparam)
        self.setWindowFlags(
            QtCore.Qt.WindowType.WindowCloseButtonHint
            | QtCore.Qt.WindowType.Dialog
            | QtCore.Qt.WindowType.WindowTitleHint
            | QtCore.Qt.WindowType.WindowMinimizeButtonHint
        )

        self.alm = alm
        self.procesador = manager.procesador
        self.manager = manager
        self.configuration = manager.configuration
        self.with_figurines = self.configuration.x_pgn_withfigurines
        self.colorWhite = ScreenUtils.qt_color_rgb(231, 244, 254)

        self.dic_phases = {OPENING: "📖", MIDDLEGAME: "⚡", ENDGAME: "🎯"}

        self.with_time = False
        for move in alm.lijg:
            if move.time_ms:
                self.with_time = True
                break

        self.grid_summary = GridSummary.GridSummary(self, manager.game)

        def xcol():
            columns = Columnas.ListaColumnas()
            columns.nueva("PHASE", "", 26)
            columns.nueva("NUM", _("N."), 50, align_center=True)
            columns.nueva(
                "MOVE",
                _("Move"),
                120,
                align_center=True,
                edicion=Delegados.EtiquetaPGN(True if self.with_figurines else None),
            )
            columns.nueva(
                "BEST",
                _("Best move"),
                120,
                align_center=True,
                edicion=Delegados.EtiquetaPGN(True if self.with_figurines else None),
            )
            columns.nueva("DIF", _("Difference"), 80, align_center=True)
            if self.with_time:
                columns.nueva("TIME", _("Time"), 50, align_right=True)
            columns.nueva("PORC", _("Accuracy"), 80, align_center=True)
            columns.nueva("ELO", _("Elo"), 80, align_center=True)

            columns.nueva("pwin", f"% {_('Win')}", 80, align_center=True)
            columns.nueva("pdraw", f"% {_('Draw')}", 80, align_center=True)
            columns.nueva("ploss", f"% {_('Loss')}", 80, align_center=True)

            return columns

        self.dicLiJG = {"A": self.alm.lijg, "W": self.alm.lijgW, "B": self.alm.lijgB}
        self.grid_all = grid_all = Grid.Grid(self, xcol(), complete_row_select=True, xid="A", is_column_header_movable=False)
        ancho_grid = grid_all.width_columns_displayables()
        self.register_grid(grid_all)
        self.grid_w = grid_w = Grid.Grid(self, xcol(), complete_row_select=True, xid="W", is_column_header_movable=False)
        ancho_grid = max(grid_w.width_columns_displayables(), ancho_grid)
        self.register_grid(grid_w)
        self.grid_b = grid_b = Grid.Grid(self, xcol(), complete_row_select=True, xid="B", is_column_header_movable=False)
        ancho_grid = max(grid_b.width_columns_displayables(), ancho_grid) + 24
        self.register_grid(grid_b)

        font = Controles.FontType(puntos=Code.configuration.x_sizefont_infolabels, peso=800)

        self.emIndexes = Controles.EM(self, alm.indexesHTML).read_only().set_font(font)
        pb_save = Controles.PB(self, _("Save to game comments"), self.save_indexes, plano=False)
        pb_save.set_icono(Iconos.Grabar())
        ly0 = Colocacion.H().control(pb_save).relleno()
        ly = Colocacion.V().control(self.emIndexes).otro(ly0)
        w_idx = QtWidgets.QWidget()
        w_idx.setLayout(ly)

        self.em_elo = Controles.EM(self, alm.indexesHTMLelo).read_only().set_font(font)
        ly = Colocacion.V().control(self.em_elo)
        w_elo = QtWidgets.QWidget()
        w_elo.setLayout(ly)

        self.tab_grid = tab_grid = Controles.Tab()
        tab_grid.new_tab(grid_all, _("All moves"))
        tab_grid.new_tab(grid_w, _("White"))
        tab_grid.new_tab(grid_b, _("Black"))
        tab_grid.new_tab(w_idx, _("Indexes"))
        tab_grid.new_tab(w_elo, _("Elo"))
        tab_grid.new_tab(self.grid_summary.get_widget(), _("Summary"))
        tab_grid.dispatch_change(self.tab_changed)
        self.tabActive = 0

        config_board = Code.configuration.config_board("ANALISISGRAPH", 60)
        self.board = Board.Board(self, config_board)
        self.board.draw_window()
        self.board.set_side_bottom(alm.is_white_bottom)

        self.rbShowValues = Controles.RB(self, _("Values"), rutina=self.show_changed).activate(True)
        self.rbShowElo = Controles.RB(self, _("Elo average"), rutina=self.show_changed)
        self.chbShowLostPoints = Controles.CHB(self, _("Show pawns lost"), self.get_show_lost_points()).capture_changes(
            self.show_lost_points_changed
        )
        ly_rb = (
            Colocacion.H()
            .espacio(40)
            .control(self.rbShowValues)
            .espacio(20)
            .control(self.rbShowElo)
            .espacio(30)
            .control(self.chbShowLostPoints)
            .relleno(1)
        )
        ly_left = Colocacion.V().control(tab_grid).otro(ly_rb).margen(0)
        ly_up = Colocacion.H().otro(ly_left).control(self.board)

        Controles.Tab().set_position_west()
        ancho = self.board.width() + ancho_grid
        self.htotal = [
            Histogram.Histogram(self, alm.hgame, grid_all, ancho, True),
            Histogram.Histogram(self, alm.hwhite, grid_w, ancho, True),
            Histogram.Histogram(self, alm.hblack, grid_b, ancho, True),
            Histogram.Histogram(self, alm.hgame, grid_all, ancho, False, alm.eloT),
            Histogram.Histogram(self, alm.hwhite, grid_w, ancho, False, alm.eloW),
            Histogram.Histogram(self, alm.hblack, grid_b, ancho, False, alm.eloB),
        ]
        lh = Colocacion.V()

        f = Controles.FontType(puntos=10)
        bt_left = Controles.PB(self, "←", rutina=self.scale_left).set_font(f)
        bt_down = Controles.PB(self, "↓", rutina=self.scale_down).set_font(f)
        bt_reset = Controles.PB(self, "=", rutina=self.scale_reset).set_font(f)
        bt_up = Controles.PB(self, "↑", rutina=self.scale_up).set_font(f)
        bt_right = Controles.PB(self, "→", rutina=self.scale_right).set_font(f)
        ly_bt = Colocacion.H().relleno().control(bt_left).control(bt_down).control(bt_reset)
        ly_bt.control(bt_up).control(bt_right).margen(0)

        for x in range(6):
            lh.control(self.htotal[x])
            if x:
                self.htotal[x].hide()
        lh.espacio(-7).otro(ly_bt)

        w_up = QtWidgets.QWidget(self)
        w_up.setLayout(ly_up.margen(3))

        w_down = QtWidgets.QWidget(self)
        w_down.setLayout(lh.margen(3))

        splitter = QtWidgets.QSplitter()
        splitter.setOrientation(QtCore.Qt.Orientation.Vertical)
        splitter.addWidget(w_up)
        splitter.addWidget(w_down)
        splitter.setStyleSheet("QSplitter::handle { background-color: lightgray;}")
        self.register_splitter(splitter, "all")
        layout = Colocacion.V().margen(3).control(splitter)

        self.setLayout(layout)

        dic_def = {"_SIZE_": "1064,900", "SP_all": [536, 354]}
        self.restore_video(default_dic=dic_def)

        grid_all.gotop()
        grid_b.gotop()
        grid_w.gotop()
        self.grid_left_button(grid_all, 0, None)

        self.scale_init()

        grid_all.setFocus()

    def show_lost_points_value(self):
        # Llamada from_sq histogram
        return self.chbShowLostPoints.valor()

    def show_lost_points_changed(self):
        dic = {"SHOWLOSTPOINTS": self.show_lost_points_value()}
        self.configuration.write_variables("ANALISIS_GRAPH", dic)
        self.show_changed()

    def get_show_lost_points(self):
        dic = self.configuration.read_variables("ANALISIS_GRAPH")
        return dic.get("SHOWLOSTPOINTS", True) if dic else True

    def show_changed(self):
        self.tab_changed(self.tab_grid.currentIndex())

    def tab_changed(self, ntab):
        QtWidgets.QApplication.processEvents()
        tab_vis = 0 if ntab >= 3 else ntab
        if self.rbShowElo.isChecked():
            tab_vis += 3
        for n in range(6):
            self.htotal[n].setVisible(False)
        self.htotal[tab_vis].setVisible(True)
        self.tabActive = ntab

    def save_indexes(self):
        self.manager.game.set_first_comment(self.alm.indexesRAW, False)
        QTMessages.temporary_message(self, _("Saved"), 0.8)

    def grid_cambiado_registro(self, grid, row, column):
        if grid.id != "Summary":
            self.grid_left_button(grid, row, column)

    def set_board(self, move, ta, row):
        self.board.set_position(move.position)
        mrm, pos = move.analysis
        rm = mrm.li_rm[pos]
        self.board.put_arrow_sc(rm.from_sq, rm.to_sq)
        rm = mrm.li_rm[0]
        self.board.create_arrow_multi(rm.movimiento(), False)
        self.htotal[ta].set_point_active(row)
        self.htotal[ta + 3].set_point_active(row)
        if self.configuration.x_show_rating:
            self.manager.show_nags(move, self.board)

    def grid_left_button(self, grid, row, obj_column):
        if grid.id == "Summary":
            return self.grid_summary.grid_left_button(row, obj_column)
        self.board.remove_arrows()
        move = self.dicLiJG[grid.id][row]
        ta = self.tabActive if self.tabActive < 3 else 0
        self.set_board(move, ta, row)
        grid.setFocus()
        return None

    def grid_right_button(self, grid, row, obj_column, modif):
        if grid.id == "Summary":
            return self.grid_summary.grid_right_button(row, obj_column, modif)
        return None

    def grid_doble_click(self, grid, row, obj_column):
        if grid.id == "Summary":
            return self.grid_summary.grid_doble_click(row, obj_column)

        move = self.dicLiJG[grid.id][row]
        _mrm, pos = move.analysis
        Analysis.show_analysis(
            None,
            move,
            self.board.is_white_bottom,
            pos,
            main_window=self,
            must_save=False,
        )

    def grid_tecla_control(self, grid, k, _is_shift, _is_control, _is_alt):
        if grid.id == "Summary":
            return self.grid_summary.grid_tecla_control(k)

        nrecno = grid.recno()
        if k in (QtCore.Qt.Key.Key_Enter, QtCore.Qt.Key.Key_Return):
            self.grid_doble_click(grid, nrecno, None)
        elif k in (QtCore.Qt.Key.Key_Right,):
            if nrecno + 1 < self.grid_num_datos(grid):
                grid.goto(nrecno + 1, 0)
        elif k in (QtCore.Qt.Key.Key_Left, ):
            if nrecno > 0:
                grid.goto(nrecno - 1, 0)
        else:
            return True  # que siga con el resto de teclas
        return True

    def grid_color_fondo(self, grid, row, obj_column):
        if grid.id == "Summary":
            return self.grid_summary.grid_color_fondo(row, obj_column)
        return None

    def grid_color_texto(self, grid, row, obj_column):
        if grid.id == "Summary":
            return self.grid_summary.grid_color_texto(row, obj_column)
        if grid.id == "A":
            move = self.alm.lijg[row]
        elif grid.id == "W":
            move = self.alm.lijgW[row]
        elif grid.id == "B":
            move = self.alm.lijgB[row]
        else:
            return None
        if hasattr(move, "nag_color") and move.nag_color and len(move.nag_color) == 2:
            nagc = move.nag_color[1]
            return Nags.nag_qcolor(nagc)
        return None

    def grid_alineacion(self, grid, row, obj_column):
        if grid.id == "Summary":
            return self.grid_summary.grid_alineacion(row, obj_column)

        if obj_column.key == "PHASE":
            return None
        if grid.id == "A":
            if obj_column.key[0] != "p":  # no pwin/pdrw/ploss
                move = self.alm.lijg[row]
                return "i" if move.xsiW else "d"
        return None

    def grid_bold(self, grid, row, obj_column):
        if grid.id == "Summary":
            return self.grid_summary.grid_bold(row, obj_column)
        return False

    def grid_num_datos(self, grid):
        if grid.id == "Summary":
            return self.grid_summary.grid_num_datos()
        return len(self.dicLiJG[grid.id])

    def grid_dato(self, grid, row, obj_column):
        if grid.id == "Summary":
            return self.grid_summary.grid_dato(row, obj_column)
        column = obj_column.key
        move = self.dicLiJG[grid.id][row]

        if column == "NUM":
            return f"{move.xnum}"

        elif column in ("MOVE", "BEST"):
            return self._grid_dato_moves_best(obj_column, column, move)

        elif column == "TIME":
            ms = move.time_ms
            return f'{ms / 1000:0.02f}"' if ms else ""

        elif column == "DIF":
            return self._grid_dato_dif(move)

        elif column == "PORC":
            return f"{move.porcentaje:3.0f}%"

        elif column == "ELO":
            return f"{int(move.elo)}" if move.elo else ""

        elif column == "PHASE":
            return self.dic_phases.get(move.phase, "")

        elif column == "pwin":
            win, draw, lost = move.get_wdl()
            return f"{win / 10:.1f}%"

        elif column == "pdraw":
            win, draw, lost = move.get_wdl()
            draw = 100.0 - win / 10 - lost / 10
            return f"{draw:.1f}%"

        elif column == "ploss":
            win, draw, lost = move.get_wdl()
            return f"{lost / 10:.1f}%"

        return None

    def _grid_dato_moves_best(self, obj_column, column: str, move: Move.Move):
        if self.with_figurines:
            delegado = obj_column.edicion
            delegado.set_side_of_figurines(move.is_white())
        mrm, pos = move.analysis
        rm0 = mrm.li_rm[pos if column == "MOVE" else 0]
        pv1 = rm0.pv.split(" ")[0]
        from_sq = pv1[:2]
        to_sq = pv1[2:4]
        promotion = pv1[4] if len(pv1) == 5 else ""
        txt = rm0.abbrev_text_base()

        color = None
        if column == "MOVE":
            fenm2 = move.position.fenm2()
            nagc = move.nag_color[1]
            color = Nags.nag_color(nagc)
            st_nags = set(move.li_nags)
        else:
            pbefore = move.position_before.copia()
            pbefore.play(from_sq, to_sq, promotion)
            fenm2 = pbefore.fenm2()
            st_nags = set()
        is_book = OpeningsStd.ap.is_book_fenm2(fenm2)
        book = "O" if is_book else None

        pgn = move.position_before.pgn(from_sq, to_sq, promotion)

        # pgn = move.pgn_figurines() if Code.configuration.x_pgn_withfigurines else move.pgn_translated()
        return pgn, color, txt, book, st_nags

    @staticmethod
    def _grid_dato_dif(move):
        mrm, pos = move.analysis
        rm0 = mrm.li_rm[0]
        rm1 = mrm.li_rm[pos]
        if rm0.mate:
            if rm1.mate:
                return "" if rm0.mate == rm1.mate else f"M↓{-rm0.mate + rm1.mate}"
            else:
                return f"M↓{rm0.mate}"
        elif rm1.mate:
            return "⨠M"

        pts = rm0.score_abs5() - rm1.score_abs5()
        pts /= 100.0
        return f"{pts:0.2f}" if pts else ""

    def closeEvent(self, event):
        self.save_video()

    def hscale(self, p_width, p_height):
        key = "HISTOGRAM"
        dic = Code.configuration.read_variables(key)
        scale_width = p_width * dic.get("P_WIDTH", 0.90)
        scale_height = p_height * dic.get("P_HEIGHT", 0.80)
        dic["P_WIDTH"] = scale_width
        dic["P_HEIGHT"] = scale_height
        Code.configuration.write_variables(key, dic)

        for i in range(6):
            self.htotal[i].resetTransform()
            self.htotal[i].scale(scale_width, scale_height)

    def scale_reset(self):
        key = "HISTOGRAM"
        dic = Code.configuration.read_variables(key)
        dic["P_WIDTH"] = scale_width = 0.90
        dic["P_HEIGHT"] = scale_height = 0.80
        Code.configuration.write_variables(key, dic)

        for i in range(6):
            self.htotal[i].resetTransform()
            self.htotal[i].scale(scale_width, scale_height)

    def scale_left(self):
        self.hscale(0.995, 1.0)

    def scale_right(self):
        self.hscale(1.005, 1.0)

    def scale_up(self):
        self.hscale(1.0, 1.005)

    def scale_down(self):
        self.hscale(1.0, 0.995)

    def scale_init(self):
        self.hscale(1.0, 1.0)


def show_graph(wowner, manager):
    with QTMessages.one_moment_please(wowner):
        game = manager.game
        game.assign_phases()
        elos = game.calc_elos()
        alm = Histogram.gen_histograms(game)
        (
            alm.indexesHTML,
            alm.indexesHTMLelo,
            alm.indexesRAW,
            alm.eloW,
            alm.eloB,
            alm.eloT,
        ) = AnalysisIndexes.gen_indexes(game, elos, alm)
        alm.is_white_bottom = manager.board.is_white_bottom
    w = WAnalisisGraph(wowner, manager, alm)
    w.exec()
