import contextlib
import csv
import os
import shutil

from PySide6 import QtCore, QtWidgets

import Code
from Code.Analysis import RunAnalysisControl, WindowAnalysisParam
from Code.Base import Game, Position
from Code.Base.Constantes import (
    BLACK,
    DBSHOW_FIRST_MOVE,
    DBSHOW_INITIAL_POSITION,
    DBSHOW_LAST_MOVE,
    FEN_INITIAL,
    TACTICTHEMES,
    WHITE,
)
from Code.Books import PolyglotImportExports
from Code.Databases import (
    DBgames,
    DBgamesMov,
    WDB_ExportPGN,
    WDB_ExternalImporter,
    WDB_Filters,
    WDB_GUtils,
    WDB_ImportPGN,
    WDB_RemComVariations,
    WDB_Trainings,
)
from Code.GM import GM
from Code.LearnGame import WindowLearnGame, WindowPlayGame
from Code.Odt import WOdt
from Code.Openings import OpeningsStd, WindowOpenings
from Code.QT import (
    Colocacion,
    Columnas,
    Controles,
    FormLayout,
    Grid,
    GridEditCols,
    Iconos,
    QTDialogs,
    QTMessages,
    QTProgressBars,
    QTUtils,
    SelectFiles,
)
from Code.SQL import UtilSQL
from Code.Themes import WDB_Theme_Analysis
from Code.Translations import TrListas
from Code.Voyager import Voyager
from Code.Z import Util, XRun
from Code.ZQT import WindowSavePGN


class WGames(QtWidgets.QWidget):
    def __init__(self, wb_database, db_games, wsummary, si_select):
        QtWidgets.QWidget.__init__(self)

        self.wb_database = wb_database
        self.db_games = db_games  # <--set_db_games
        self.procesador = Code.procesador
        self.configuration = Code.configuration

        self.key_columns = "columns_database"

        self.wsummary = wsummary
        self.infoMove = None  # <-- set_info_move
        self.summaryActivo = None  # movimiento activo en summary
        self.movenum = 0  # Se usa para indicarla al mostrar el pgn en infoMove

        self.si_select = si_select

        self.is_temporary = wb_database.is_temporary
        self.changes = False
        self.toolbar_save = False

        self.terminado = False  # singleShot

        self.ap = OpeningsStd.ap

        self.li_filter = []
        self.where = None

        self.last_opening = None

        # Grid
        o_columns = self.lista_columnas()
        self.grid = Grid.Grid(
            self,
            o_columns,
            complete_row_select=True,
            heigh_row=self.configuration.x_databases_rowheight,
            select_multiple=True,
            xid="wgames",

        )
        self.grid.set_tooltip_header(
            _("For a numerical sort, press Ctrl (Alt or Shift) while double-clicking on the header.")
        )

        # Status bar
        self.status = QtWidgets.QStatusBar(self)
        self.status.setFixedHeight(Controles.calc_fixed_width(22))

        # ToolBar
        self.tbWork = QTDialogs.LCTB(self)
        self.set_toolbar()

        ly_tb = Colocacion.H().control(self.tbWork)

        layout = Colocacion.V().otro(ly_tb).control(self.grid).control(self.status).margen(1)

        self.setLayout(layout)

    def set_toolbar(self):
        self.tbWork.clear()
        add_tb = self.tbWork.new
        if self.si_select:
            add_tb(_("Accept"), Iconos.Aceptar(), self.wb_database.tw_aceptar)
            add_tb(_("Cancel"), Iconos.Cancelar(), self.wb_database.tw_cancelar)
            add_tb(_("First"), Iconos.Inicio(), self.tw_gotop)
            add_tb(_("Last"), Iconos.Final(), self.tw_gobottom)
            add_tb(_("Filter"), Iconos.Filtrar(), self.tw_filtrar)
        else:
            add_tb(_("Close"), Iconos.MainMenu(), self.wb_database.tw_terminar)
            if self.changes and self.is_temporary:
                add_tb(_("Save"), Iconos.Grabar(), self.tw_exportar_pgn)

            add_tb(_("Edit"), Iconos.Modificar(), self.tw_edit)
            add_tb(_("New"), Iconos.Nuevo(), self.tw_nuevo, _("Add a new game"))
            add_tb(_("Filter"), Iconos.Filtrar(), self.tw_filtrar)
            add_tb(_("First"), Iconos.Inicio(), self.tw_gotop)
            add_tb(_("Last"), Iconos.Final(), self.tw_gobottom)
            add_tb(_("Remove"), Iconos.Borrar(), self.tw_remove_tb)
            add_tb(_("Config"), Iconos.Configurar(), self.tw_configure)
            add_tb(_("Utilities"), Iconos.Utilidades(), self.tw_utilities)
            add_tb(_("Import"), Iconos.Import8(), self.tw_import)
            add_tb(_("Export"), Iconos.Export8(), self.tw_export)
            add_tb(_("Train"), Iconos.TrainStatic(), self.tw_train)

    def set_changes(self, ok):
        if self.changes == ok:
            return
        self.changes = ok
        if self.is_temporary:
            self.set_toolbar()

    def tw_train(self):
        menu = QTDialogs.LCMenu(self)
        submenu = menu.submenu(_("Learn a game"), Iconos.School())
        submenu.opcion(self.tw_memorize, _("Memorizing their moves"), Iconos.LearnGame())
        submenu.separador()
        submenu.opcion(self.tw_play_against, _("Playing against"), Iconos.Law())
        menu.separador()

        submenu = menu.submenu(_("Create trainings"), Iconos.Entrenamiento())
        eti = f'"{_("Play like a Grandmaster")}"'
        submenu.opcion(self.tw_gm, _X(_("Create training to %1"), eti), Iconos.GranMaestro())
        submenu.separador()
        eti = f'"{_("Learn tactics by repetition")}"'
        submenu.opcion(self.tw_uti_tactic, _X(_("Create training to %1"), eti), Iconos.Tacticas())
        if self.db_games.has_positions():
            submenu.separador()
            eti = f'"{_("Training positions")}"'
            submenu.opcion(
                self.tw_training_positions,
                _X(_("Create training to %1"), eti),
                Iconos.Carpeta(),
            )
        resp = menu.lanza()
        if resp:
            resp()

    def tw_play_against(self):
        li = self.grid.list_selected_recnos()
        if li:
            db_play = WindowPlayGame.DBPlayGame(self.configuration.paths.file_play_game())
            recno = li[0]
            game = self.db_games.read_game_recno(recno)
            game.remove_info_moves()
            h = hash(game.xpv())
            recplay = db_play.recno_hash(h)
            if recplay is None:
                db_play.append_hash(h, game)
                recplay = db_play.recno_hash(h)
            db_play.close()

            XRun.run_lucas("-playagainst", str(recplay))

    def tw_memorize(self):
        li = self.grid.list_selected_recnos()
        if li:
            db_learn: WindowLearnGame.DBLearnGame
            with WindowLearnGame.DBLearnGame() as db_learn:
                with QTMessages.one_moment_please(self.wb_database):
                    recno = li[0]
                    game = self.db_games.read_game_recno(recno)
                    db_learn.append_game(game)

                w = WindowLearnGame.WLearn1(self, db_learn, 0)
                w.exec()

    def lista_columnas(self):
        drots = DBgames.drots
        dcabs = self.db_games.read_config("dcabs", drots.copy())
        o_columns = Columnas.ListaColumnas()
        o_columns.nueva("__num__", _("N."), 60, align_center=True)
        li_tags = self.db_games.li_tags()
        st100 = {"Event", "Site", "White", "Black"}
        for tag in li_tags:
            label = TrListas.pgn_label(tag)
            if label == tag:
                label = dcabs.get(tag, drots.get(label.upper(), label))
            align_center = tag not in ("EVENT", "SITE")
            ancho = 100 if tag in st100 else 80
            o_columns.nueva(tag, label, ancho, align_center=align_center)
        o_columns.nueva("rowid", _("Row ID"), 60, align_center=True)
        return o_columns

    def rehaz_columnas(self) -> bool:
        li_tags = self.db_games.li_tags()
        o_columns = self.grid.o_columns
        si_cambios = False

        li_remove = []
        for n, col in enumerate(o_columns.li_columns):
            key = col.key
            if key not in li_tags and key not in ("__num__", "rowid"):
                li_remove.append(n)
        if li_remove:
            si_cambios = True
            li_remove.sort(reverse=True)
            for n in li_remove:
                del o_columns.li_columns[n]

        drots = DBgames.drots
        dcabs = self.db_games.read_config("dcabs", drots.copy())
        st100 = {"Event", "Site", "White", "Black"}
        st_actual = {col.key for col in self.grid.o_columns.li_columns}
        for tag in li_tags:
            if tag not in st_actual:
                label = TrListas.pgn_label(tag)
                if label == tag:
                    label = dcabs.get(label, drots.get(label.upper(), label))
                o_columns.nueva(
                    tag,
                    label,
                    100 if tag in st100 else 70,
                    align_center=tag not in ("Event", "Site"),
                )
                si_cambios = True

        if si_cambios:
            self.db_games.reset_cache()
            self.grid.reread_columns()

        return si_cambios

    def set_db_games(self, db_games):
        self.db_games = db_games

    def set_info_move(self, info_move):
        self.infoMove = info_move
        self.graphic_board_reset()

    def update_status(self):
        if self.terminado:
            return
        recs = self.db_games.reccount()
        if self.summaryActivo:
            game = self.summaryActivo.get("game", Game.Game())
            nj = len(game)
            if nj > 1:
                p = game.copia(nj - 2)
                txt = f"{p.pgn_base_raw()} | "
            else:
                txt = ""
            si_pte = self.db_games.if_there_are_records_to_read()
            if not si_pte:
                if recs:
                    txt += f"{_('Games')}: {recs:,}"
            else:
                txt += f"{_('Reading')}..."
            if self.where:
                where = self.where
                wxpv = 'XPV LIKE "'
                while wxpv in where:
                    pos = where.index(wxpv)
                    otro = where[pos + len(wxpv) :]
                    pos_apos = otro.index('"')
                    xpv = otro[: pos_apos - 1]
                    g = Game.Game()
                    g.read_xpv(xpv)
                    pgn = g.pgn_base_raw(translated=True)
                    where = where[:pos] + pgn + where[pos + len(wxpv) + pos_apos + 1 :]
                txt += f" | {_('Filter')}: {where}"
        else:
            si_pte = self.db_games.if_there_are_records_to_read()
            txt = ""
            if not si_pte:
                if recs:
                    txt += "%s: %d" % (_("Games"), recs)
            else:
                txt += f"{_('Working...')}"

        if si_pte:
            QtCore.QTimer.singleShot(500, self.update_status)

        self.grid.refresh()

        self.status.showMessage(txt, 0)

    def grid_num_datos(self, _grid):
        return self.db_games.reccount()

    def grid_dato(self, _grid, nfila, ocol):
        key = ocol.key
        if key == "__num__":
            return str(nfila + 1)
        elif key == "rowid":
            return str(self.db_games.get_rowid(nfila))
        elif key == "__opening__":
            xpv = self.db_games.field(nfila, "XPV")
            if xpv[0] != "|":
                return self.ap.xpv(xpv)
            return ""
        return self.db_games.field(nfila, key)

    def grid_right_button(self, _grid, row, col, _modif):
        key = col.key
        if key.upper() in ("ROWID", "PLYCOUNT") or key.startswith("__"):
            return

        value = self.db_games.field(row, key)
        new_value = QTMessages.read_simple(self, _("Edit"), col.head, value, width=300, in_cursor=True)
        if new_value is None:
            return
        new_value = new_value.strip()
        self.set_changes(True)

        for row in self.grid.list_selected_recnos():
            self.db_games.set_field(row, key, new_value)

        self.grid.refresh()

    def grid_doble_click(self, _grid, _fil, _col):
        if self.si_select:
            self.wb_database.tw_aceptar()
        else:
            self.tw_edit()

    def grid_doubleclick_header(self, _grid, col):
        key = col.key
        if key in "__num__":
            return
        is_shift, is_control, is_alt = QTUtils.keyboard_modifiers()
        is_numeric = is_shift or is_control or is_alt
        li_order = self.db_games.get_order()
        if key == "opening":
            key = "XPV"
        is_already = False
        for n, (cl, tp, is_num) in enumerate(li_order):
            if cl == key:
                is_already = True
                if tp == "ASC":
                    li_order[n] = (key, "DESC", is_numeric)
                    col.head = f"{col.head.strip('🠕🠗')}🠗"
                    if n:
                        del li_order[n]
                        li_order.insert(0, (key, "DESC", is_numeric))

                elif tp == "DESC":
                    del li_order[n]
                    col.head = col.head[:-1]
                break
        if not is_already:
            li_order.insert(0, (key, "ASC", is_numeric))
            col.head += "🠕"
        self.db_games.put_order(li_order)
        self.grid.refresh()
        self.grid.gotop()
        self.update_status()
        self.grid_cambiado_registro(None, 0, None)

    def grid_tecla_control(self, _grid, k, _is_shift, is_control, is_alt):
        if k in (QtCore.Qt.Key.Key_Enter, QtCore.Qt.Key.Key_Return):
            self.tw_edit()
        elif k in (QtCore.Qt.Key.Key_Left, QtCore.Qt.Key.Key_Right):
            self.infoMove.tecla_pulsada(k)
            row, col = self.grid.current_position_num()
            if QtCore.Qt.Key.Key_Right:
                if col > 0:
                    col -= 1
            elif QtCore.Qt.Key.Key_Left:
                if col < len(self.grid.columnas().li_columns) - 1:
                    col += 1
            self.grid.goto(row, col)
        elif k == QtCore.Qt.Key.Key_Home:
            self.tw_gotop()
        elif k == QtCore.Qt.Key.Key_End:
            self.tw_gobottom()
        elif k == QtCore.Qt.Key.Key_G and is_control:
            self.goto_registro()
        elif k == QtCore.Qt.Key.Key_R and is_alt:
            self.tw_resize_columns()
        elif k == QtCore.Qt.Key.Key_Delete:
            self.tw_remove(False)
        elif is_alt and k == QtCore.Qt.Key.Key_C:
            self.tw_menu_columns()
        elif is_alt and k == QtCore.Qt.Key.Key_A:
            self.tw_massive_analysis()
        elif is_alt and k == QtCore.Qt.Key.Key_Up:
            self.tw_up()
        elif is_alt and k == QtCore.Qt.Key.Key_Down:
            self.tw_down()

        else:
            return True  # que siga con el resto de teclas
        return False

    def goto_registro(self):
        total = self.db_games.reccount()
        if total:
            registro = QTMessages.read_simple(self, self.db_games.get_name(), _("Go to the record"), "")
            if registro and registro.isdigit():
                num_registro = min(max(int(registro) - 1, 0), total - 1)
                self.grid.goto(num_registro, 0)

    def closeEvent(self, event):
        self.tw_terminar()

    def tw_terminar(self):
        if self.is_temporary and self.changes:
            if QTMessages.pregunta(
                self,
                _("Changes have been made, do you want to export them to a PGN file?"),
            ):
                self.tw_exportar_pgn(False)
        self.terminado = True
        self.db_games.close()

    def actualiza(self, is_mandatory=False):
        def pv_summary(summary):
            if summary is None:
                return ""
            xlipv = summary.get("pv", "").split(" ")
            return " ".join(xlipv[:-1])

        if self.wsummary:
            summary_activo = self.wsummary.active_move()
            if is_mandatory or pv_summary(self.summaryActivo) != pv_summary(summary_activo) or self.li_filter:
                self.where = None
                self.summaryActivo = summary_activo
                pv = ""
                if self.summaryActivo:
                    pv = self.summaryActivo.get("pv")
                    if pv:
                        lipv = pv.split(" ")
                        pv = " ".join(lipv[:-1])
                    else:
                        pv = ""
                self.db_games.filter_pv(pv)
                self.update_status()
                self.movenum = pv.count(" ")
                self.grid.refresh()
                self.grid.gotop()
        else:
            if is_mandatory or self.li_filter:
                self.where = None
                self.db_games.filter_pv("")
                self.update_status()
                self.grid.refresh()
                self.grid.gotop()

        self.show_current()

    def show_current(self):
        recno = self.grid.recno()
        if recno >= 0:
            self.grid_cambiado_registro(None, recno, None)
        else:
            self.infoMove.game_mode(Game.Game(), 0)

    def grid_cambiado_registro(self, grid, row, _ocol):
        if self.grid_num_datos(grid) > row >= 0:
            self.setFocus()
            self.grid.setFocus()
            fen, pv = self.db_games.get_pv(row)
            if fen:
                obj_game = Game.Game(fen=fen)
                obj_game.read_pv(pv)
                obj_game.is_finished()
                option = self.configuration.x_dbshow_positions
            else:
                obj_game = Game.Game()
                obj_game.read_pv(pv)
                obj_game.assign_opening()
                obj_game.is_finished()
                option = self.configuration.x_dbshow_completegames

            if option == DBSHOW_LAST_MOVE:
                pos = len(obj_game) - 1
            elif option == DBSHOW_INITIAL_POSITION:
                pos = -1
            else:
                pos = 0

            if fen:
                self.infoMove.fen_mode(obj_game, fen, pos)
            else:
                self.infoMove.game_mode(obj_game, pos)

    def tw_gobottom(self):
        self.grid.gobottom()

    def tw_gotop(self):
        self.grid.gotop()

    def tw_up(self):
        row = self.grid.recno()
        if row >= 0:
            fila_nueva = self.db_games.interchange(row, True)
            self.set_changes(True)
            if fila_nueva is not None:
                self.grid.goto(fila_nueva, 0)
                self.grid.refresh()

    def tw_down(self):
        row = self.grid.recno()
        if row >= 0:
            fila_nueva = self.db_games.interchange(row, False)
            self.set_changes(True)
            if fila_nueva is not None:
                self.grid.goto(fila_nueva, 0)
                self.grid.refresh()

    def edit_save(self, recno, game):
        if game is not None:
            resp = self.db_games.save_game_recno(recno, game)
            if resp.ok:
                if not resp.changed:
                    return None

                if self.wsummary and resp.summary_changed:
                    self.wsummary.redo_current()

                if resp.inserted:
                    self.update_status()

                if recno is None:
                    self.grid.gobottom()
                else:
                    resp.recno = recno
                    self.grid.goto(recno, 0)
                    self.grid_cambiado_registro(self, recno, None)
                self.rehaz_columnas()
                self.grid.refresh()
                self.set_changes(True)
                return resp

            else:
                QTMessages.message_error(self, resp.mens_error)
        return None

    def edit_previous_next(self, order, game):
        if not hasattr(game, "recno"):
            game.recno = self.grid.recno()
        if order == "save":
            self.edit_save(game.recno, game)
        elif order == "with_previous_next":
            return game.recno > 0, game.recno < self.grid_num_datos(self.grid)
        elif order == "previous":
            recno = game.recno - 1
            if recno >= 0:
                self.grid.goto(recno, 0)
                game, recno = self.current_game()
                game.recno = recno
            return game
        elif order == "next":
            recno = game.recno + 1
            if recno < len(self.db_games):
                self.grid.goto(recno, 0)
                game, recno = self.current_game()
                if game:
                    game.recno = recno
            return game
        return None

    def edit(self, recno, game):
        if recno is None:
            with_previous_next = None
        else:
            with_previous_next = self.edit_previous_next
        game.recno = recno
        game = self.procesador.manager_game(
            self,
            game,
            not self.db_games.allows_positions,
            False,
            self.infoMove.board,
            with_previous_next=with_previous_next,
            save_routine=self.edit_save,
        )
        if game:
            self.set_changes(True)
            self.edit_save(game.recno, game)

    def tw_nuevo(self):
        recno = None
        pc = self.db_games.blank_game()
        self.edit(recno, pc)

    def tw_edit(self):
        if self.grid.recno() >= 0:
            with QTMessages.one_moment_please(self.wb_database, _("Reading the game")):
                game, recno = self.current_game()
            if game is not None:
                self.edit(recno, game)
            elif recno is not None:
                QTMessages.message_bold(self, _("This game is wrong and can not be edited"))

    def current_game(self):
        li = self.grid.list_selected_recnos()
        if li:
            recno = li[0]

            game = self.db_games.read_game_recno(recno)
        else:
            recno = None
            game = None
        return game, recno

    def tw_filtrar(self):
        xpv = None
        if self.summaryActivo and "pv" in self.summaryActivo:
            li = self.summaryActivo["pv"].split(" ")
            if len(li) > 1:
                xpv = " ".join(li[:-1])

        def refresh():
            self.grid.refresh()
            self.grid.gotop()
            self.update_status()
            self.grid_cambiado_registro(None, 0, 0)

        def standard():
            w = WDB_Filters.WFiltrar(self, self.li_filter, self.db_games.path_file)
            if w.exec():
                self.li_filter = w.li_filter

                self.where = w.where()
                self.db_games.filter_pv(xpv, self.where)
                refresh()

        def raw_sql():
            w = WDB_Filters.WFiltrarRaw(self, self.grid.o_columns, self.where)
            if w.exec():
                self.where = w.where
                self.db_games.filter_pv(xpv, self.where)
                refresh()

        def opening():
            with QTMessages.one_moment_please(self.wb_database):
                w = WindowOpenings.WOpenings(self.wb_database, self.last_opening)
            if w.exec():
                self.last_opening = ap = w.resultado()
                pv = getattr(ap, "a1h8", "")
                self.db_games.filter_pv(pv)
                self.where = self.db_games.filter
                self.movenum = pv.count(" ")
                refresh()

        def remove_filter():
            self.db_games.filter_pv("")
            self.where = None
            if self.summaryActivo:
                self.summaryActivo["game"] = Game.Game()
                self.wsummary.start()
            refresh()

        menu = QTDialogs.LCMenu(self)
        menu.opcion(standard, _("Standard"), Iconos.Filtrar())
        menu.separador()
        menu.opcion(raw_sql, _("Advanced"), Iconos.SQL_RAW())
        menu.separador()
        menu.opcion(opening, _("Opening"), Iconos.Opening())
        menu.separador()
        menu.opcion(self.filter_position, _("By position"), Iconos.Board())
        if self.db_games.filter is not None and self.db_games.filter:
            menu.separador()
            menu.opcion(remove_filter, _("Remove filter"), Iconos.Cancelar())

        resp = menu.lanza()
        if resp:
            resp()

    def generate_positions_file(self):
        pb = QTProgressBars.ProgressBarWithTime(self, _("Indexing..."), formato1="%p%", show_time=True)
        pb.mostrar()
        pb.set_total(self.db_games.reccount())
        fp = DBgamesMov.DBgamesMov(self.db_games)
        resp = fp.generate(pb)
        pb.close()
        return resp

    def update_positions_file(self):
        fp = DBgamesMov.DBgamesMov(self.db_games)
        total = fp.pending()
        pb = QTProgressBars.ProgressBarWithTime(self, _("Indexing..."), formato1="%p%", show_time=True)
        pb.mostrar()
        pb.set_total(total)
        resp = fp.update(pb)
        pb.close()
        return resp

    def filter_position(self):
        fp = DBgamesMov.DBgamesMov(self.db_games)
        if fp.need_generate():
            if not QTMessages.pregunta(
                self,
                _("A position index file needs to be created, which can be a lengthy process, shall we continue?"),
            ):
                return
            if not self.generate_positions_file():
                return
        elif fp.pending() > 0:
            if not self.update_positions_file():
                return

        key = "LAST_FEN_SEARCHED"
        last_fen_searched = self.db_games.read_config(key, FEN_INITIAL)
        position = Position.Position()
        position.read_fen(last_fen_searched)
        position, is_white = Voyager.voyager_position(self, position)
        if position is None:
            return
        fen = position.fen()
        self.db_games.save_config(key, fen)
        resp = fp.filter(fen)
        if resp is None:
            QTMessages.message_bold(self, _("No game has been found with this position"))
            return
        li_seq, li_games = resp
        self.db_games.filter_positions(li_seq, [rowid for rowid, pos in li_games])
        self.grid.refresh()
        self.grid_cambiado_registro(None, 0, None)
        txt = f"{_('Games')}: {self.db_games.reccount()} | {_('Filter')}: {fen}"
        self.status.showMessage(txt, 0)

    def tw_remove_tb(self):
        self.tw_remove(True)

    def tw_remove(self, from_toolbar):
        li_selected = self.grid.list_selected_recnos()
        nli_selected = len(li_selected)
        if nli_selected == 0:
            return
        if nli_selected == 1:
            if self.db_games.reccount() > 1 and from_toolbar:
                menu = QTDialogs.LCMenu(self)
                menu.opcion("rem_actual", _("Delete the current record"), Iconos.DeleteRow())
                menu.separador()
                menu.opcion("rem_all", _("Delete all records"), Iconos.Delete())
                resp = menu.lanza()
                if resp is None:
                    return
                if resp == "rem_all":
                    if not QTMessages.pregunta(self, _("Are you sure?")):
                        return
                    li_selected = list(range(self.db_games.reccount()))

            else:
                if not QTMessages.pregunta(self, _("Would you like to delete the current record?")):
                    return

        else:
            if not QTMessages.pregunta(self, _("Do you want to delete all selected records?")):
                return

        um = QTMessages.working(self)
        self.set_changes(True)
        self.db_games.remove_list_recnos(li_selected)
        num_deleted = len(li_selected)

        if self.summaryActivo:
            self.summaryActivo["games"] -= num_deleted
            self.wsummary.reset()

        self.grid.refresh()
        self.update_status()

        self.show_current()
        recno = self.grid.recno()
        if recno >= 0:
            self.grid.goto(recno, 0)

        um.final()

    def tw_import(self):
        menu = QTDialogs.LCMenu(self)
        menu.opcion(self.tw_importar_pgn_unified, _("PGN"), Iconos.PGN())
        menu.separador()
        menu.opcion(self.tw_importar_db, _("From other database"), Iconos.Databases())
        menu.separador()
        if self.db_games.allows_positions and (self.db_games.reccount() == 0 or not self.db_games.allows_duplicates):
            menu.opcion(
                self.tw_importar_lichess_puzzles,
                _("From the Lichess Puzzle Database"),
                Iconos.Lichess(),
            )
        menu.separador()
        submenu = menu.submenu(_("Games of a user in"), Iconos.Usuarios())
        submenu.opcion(self.tw_importar_lichess_user, "lichess.org", Iconos.Lichess())
        submenu.separador()
        submenu.opcion(self.tw_importar_chesscom_user, "chess.com", Iconos.ChessCom())
        resp = menu.lanza()
        if resp:
            resp()

    def tw_export(self):
        if self.db_games.reccount() == 0:
            return
        li_sel = self.grid.list_selected_recnos()

        w = WDB_ExportPGN.WExportPGN(self, self.db_games, li_sel)
        w.exec()

    def tw_export_odt_list(self, li_registros):
        key_var = "ODT"
        dic = self.configuration.read_variables(key_var)
        folder = dic.get("FOLDER_SAVE", self.configuration.paths.folder_userdata())
        if not Util.exist_folder(folder):
            folder = self.configuration.paths.folder_userdata()
        path = os.path.join(folder, f"{self.db_games.get_name()}.odt")

        form = FormLayout.FormLayout(self, _("Export"), Iconos.ODT(), minimum_width=640)
        form.separador()
        form.file(_("Save as"), "odt", True, path)
        form.separador()
        form.checkbox(_("Skip the first move"), False)
        form.separador()

        resultado = form.run()
        if not resultado:
            return

        accion, li_gen = resultado

        path_odt = li_gen[0]
        if not path_odt:
            return
        dic["FOLDER_SAVE"] = os.path.dirname(path)
        self.configuration.write_variables(key_var, dic)

        skip_first = li_gen[1]

        with QTProgressBars.ProgressBarWithTime(self, _("Export"), show_time=True) as bar:
            li_fens_pgn = self.db_games.get_fens_pgn(li_registros, skip_first, bar)

            total = len(li_fens_pgn) if li_fens_pgn is not None else 0
            if total == 0:
                return

        dic = {"POS": 0, "TOTAL": total}

        wodt = WOdt.WOdt(self, path_odt)
        board = wodt.board
        tname = "Table3x2"
        wodt.create_document("", False, margins=(1.0, 1.0, 1.0, 1.0))
        wodt.odt_doc.register_table(tname, 2)
        dic["TABLE"] = wodt.odt_doc.create_table(tname)

        def run_data(xwodt):
            current_pos = dic["POS"]

            table = dic["TABLE"]

            xwodt.set_cpos("%d/%d" % (current_pos + 1, total))

            odt_doc = xwodt.odt_doc

            row = None

            for posx in range(current_pos, min(current_pos + 6, total)):
                xfen, xpgn = li_fens_pgn[posx]
                position = Position.Position()
                position.read_fen(xfen)

                board.set_position(position)
                # if board.is_white_bottom != position.is_white:
                #     board.rotate_board()
                path_img = self.configuration.temporary_file("png")
                board.save_as_img(path_img, "png", False, True)

                if posx % 2 == 0:
                    row = odt_doc.add_row(table)
                cell = odt_doc.add_cell(row)
                odt_doc.add_png(path_img, 6.6, align_center=True, parent=cell)
                odt_doc.add_linebreak(parent=cell)
                side = "_" if position.is_white else "■"
                odt_doc.add_paragraph(
                    f"{posx + 1:3d} {side}___________________________",
                    align_center=True,
                    parent=cell,
                )
                odt_doc.add_linebreak(parent=cell)

                dic["POS"] = posx + 1
            return dic["POS"] < total

        wodt.set_routine(run_data)
        if wodt.exec():
            wodt.odt_doc.add_pagebreak()
            for pos, (fen, pgn) in enumerate(li_fens_pgn, 1):
                if pgn:
                    wodt.odt_doc.add_paragraph(f"{pos:3d}:   {pgn}")
                    wodt.odt_doc.add_linebreak()

            wodt.odt_doc.create(path_odt)

    def tw_configure(self):
        menu = QTDialogs.LCMenu(self)

        if not self.is_temporary:
            menu.opcion(self.tw_options, _("Database options"), Iconos.Opciones())
            menu.separador()

        menu.opcion(
            self.tw_edit_columns,
            _("Configure the columns"),
            Iconos.EditColumns(),
            shortcut="Alt+C",
        )
        menu.separador()

        menu.opcion(
            self.tw_resize_columns,
            _("Resize all columns to contents"),
            Iconos.ResizeAll(),
            shortcut="Alt+R",
        )
        menu.separador()

        menu.opcion(self.tw_change_height, _("Change the height of each row"), Iconos.Height())
        menu.separador()

        submenu = menu.submenu(_("Graphic elements (Director)"), Iconos.Script())

        si_show = self.db_games.read_config("GRAPHICS_SHOW_ALLWAYS", False)
        submenu.opcion(self.tw_dir_show_change, _("Show always"), is_checked=si_show)
        submenu.separador()

        si_graphics_specific = self.db_games.read_config("GRAPHICS_SPECIFIC", False)
        submenu.opcion(
            self.tw_locale_change,
            _("Specific to this database"),
            Iconos.PuntoAzul(),
            is_checked=si_graphics_specific,
        )
        menu.separador()

        submenu = menu.submenu(_("First display on the board"), Iconos.Board())

        def add_subsubmenu(label, ico, xkey, xoption):
            subsubmenu = submenu.submenu(label, ico)
            subsubmenu.opcion(
                (xkey, DBSHOW_INITIAL_POSITION),
                _("Initial position"),
                is_checked=xoption == DBSHOW_INITIAL_POSITION,
            )
            subsubmenu.separador()
            subsubmenu.opcion(
                (xkey, DBSHOW_FIRST_MOVE),
                _("First movement"),
                is_checked=xoption == DBSHOW_FIRST_MOVE,
            )
            subsubmenu.separador()
            subsubmenu.opcion(
                (xkey, DBSHOW_LAST_MOVE),
                _("Last movement"),
                is_checked=xoption == DBSHOW_LAST_MOVE,
            )
            submenu.separador()

        add_subsubmenu(
            _("Positions"),
            Iconos.Board(),
            "show_positions",
            self.configuration.x_dbshow_positions,
        )
        add_subsubmenu(
            _("Complete games"),
            Iconos.Training_Games(),
            "show_completegames",
            self.configuration.x_dbshow_completegames,
        )

        resp = menu.lanza()
        if resp:
            if isinstance(resp, tuple):
                key, option = resp
                if key == "show_positions":
                    self.configuration.x_dbshow_positions = option
                else:
                    self.configuration.x_dbshow_completegames = option
                self.configuration.graba()
                if self.grid.recno() > -1:
                    self.grid_cambiado_registro(None, self.grid.recno(), None)
            else:
                resp()

    def tw_options(self):
        db = self.db_games
        dic_data = {
            "NAME": db.get_name(),
            "LINK_FILE": db.link_file,
            "FILEPATH": db.path_file,
            "EXTERNAL_FOLDER": db.external_folder,
            "SUMMARY_DEPTH": db.depth_stat(),
            "ALLOWS_DUPLICATES": db.read_config("ALLOWS_DUPLICATES", True),
            "ALLOWS_POSITIONS": db.read_config("ALLOWS_POSITIONS", True),
            "ALLOWS_COMPLETE_GAMES": db.read_config("ALLOWS_COMPLETE_GAMES", True),
            "ALLOWS_ZERO_MOVES": db.read_config("ALLOWS_ZERO_MOVES", True),
        }
        w = WDB_GUtils.WOptionsDatabase(self, self.configuration, dic_data)
        if not w.exec():
            return

        dic_data = w.dic_data_resp
        db.save_config("ALLOWS_DUPLICATES", dic_data["ALLOWS_DUPLICATES"])
        db.save_config("ALLOWS_POSITIONS", dic_data["ALLOWS_POSITIONS"])
        db.save_config("ALLOWS_COMPLETE_GAMES", dic_data["ALLOWS_COMPLETE_GAMES"])
        db.save_config("ALLOWS_ZERO_MOVES", dic_data["ALLOWS_ZERO_MOVES"])

        db.read_options()

        # Comprobamos depth
        new_depth = dic_data["SUMMARY_DEPTH"]
        if new_depth != self.db_games.depth_stat():
            self.wsummary.reindexar_question(new_depth, False)
            db.save_config("SUMMARY_DEPTH", new_depth)

        # Si ha cambiado la localización, se cierra, se mueve y se reabre en la nueva
        # Internal -> Internal
        old_is_internal = Util.same_path(self.db_games.path_file, self.db_games.link_file)
        old_is_external = not old_is_internal
        new_is_internal = len(dic_data["EXTERNAL_FOLDER"]) == 0
        new_is_external = not new_is_internal

        path_old_data = self.db_games.path_file
        path_new_data = dic_data["FILEPATH_WITH_DATA"]

        reinit = False
        must_close = True

        if new_is_external and old_is_external:
            new_link = dic_data["FILEPATH"]
            old_link = self.db_games.link_file
            if not Util.same_path(new_link, old_link):
                self.configuration.set_last_database(new_link)
                Util.remove_file(old_link)
                reinit = True
                must_close = True

        if new_is_internal and old_is_external:
            os.remove(self.db_games.link_file)

        if path_old_data != path_new_data:
            with contextlib.suppress(FileNotFoundError, PermissionError, OSError):
                self.db_games.close()
                shutil.move(path_old_data, path_new_data)
                shutil.move(f"{path_old_data}.st1", f"{path_new_data}.st1")
                self.configuration.set_last_database(dic_data["FILEPATH"])
            reinit = True
            must_close = False

        if reinit:
            self.wb_database.reinit_sinsalvar(must_close)  # para que no cree de nuevo al salvar configuración

    def tw_tags(self):
        w = WDB_GUtils.WTags(self, self.db_games)
        if w.exec():
            dic_cambios = w.dic_cambios

            while True:
                with QTMessages.working(self, with_cancel=True, with_progressbar=True) as um:
                    um.set_hide_progressbar()

                    dcabs = self.db_games.read_config("dcabs", {})
                    reinit = False

                    # 1 CREATE
                    for dic in dic_cambios["CREATE"]:
                        self.db_games.add_column(dic["KEY"])
                        dcabs[dic["KEY"]] = dic["LABEL"]
                        reinit = True

                    # 2 FILL
                    li_field_value = []
                    for dic in dic_cambios["FILL"]:
                        li_field_value.append((dic["KEY"], dic["VALUE"]))
                    if li_field_value:
                        self.db_games.fill(li_field_value)

                    if um.is_canceled():
                        break

                    # 3 FILL_PGN
                    li_fill_pgn = []
                    for dic in dic_cambios["FILL_PGN"]:
                        li_fill_pgn.append(dic["KEY"])
                    if li_fill_pgn:
                        for key in li_fill_pgn:
                            um.label(f"{key}: {w.fill_pgn}")
                            self.db_games.fill_pgn(key, um)

                    if um.is_canceled():
                        break

                    # 4 Opening
                    li_fill_opening = []
                    for dic in dic_cambios["FILL_OPENING"]:
                        li_fill_opening.append(dic["KEY"])
                    if li_fill_opening:
                        for key in li_fill_opening:
                            um.label(f"{key}: {w.fill_opening}")
                            self.db_games.fill_opening(key, um)

                    if um.is_canceled():
                        break

                    # 5 ECO
                    # li_fill_eco = []
                    # for dic in dic_cambios["FILL_ECO"]:
                    #     li_fill_eco.append(dic["KEY"])
                    # if li_fill_eco:
                    #     for key in li_fill_eco:
                    #         um.label(f"{key}: {w.fill_eco}")
                    #         self.db_games.fill_eco(key, um)

                    # 6 ECO-OPENING
                    li_fill_eco_opening = []
                    for dic in dic_cambios["FILL_ECO_OPENING"]:
                        li_fill_eco_opening.append(dic["KEY"])
                    if li_fill_eco_opening:
                        for key in li_fill_eco_opening:
                            um.label(f"{key}: {w.fill_eco_opening}")
                            self.db_games.fill_eco_opening(key, um)

                    if um.is_canceled():
                        break

                    # Tercero RENAME_LBL
                    for dic in dic_cambios["RENAME"]:
                        dcabs[dic["KEY"]] = dic["LABEL"]
                        reinit = True

                    self.db_games.save_config("dcabs", dcabs)

                    # Cuarto REMOVE
                    lir = dic_cambios["REMOVE"]
                    if len(lir) > 0:
                        lista = [x["KEY"] for x in lir]
                        self.db_games.remove_columns(lista)
                        self.set_changes(True)
                        reinit = True

                    break

            if reinit:
                self.wb_database.reinit_sinsalvar()  # para que no cree de nuevo al salvar configuración

            else:
                self.db_games.reset_cache()
                self.grid.refresh()

            um.final()

    def read_vars_config(self):
        show_always = self.db_games.read_config("GRAPHICS_SHOW_ALLWAYS")
        specific = self.db_games.read_config("GRAPHICS_SPECIFIC")
        return show_always, specific

    def graphic_board_reset(self):
        show_always, specific = self.read_vars_config()
        fich_graphic = self.db_games.path_file if specific else None
        self.infoMove.board.dbvisual_set_file(fich_graphic)
        self.infoMove.board.dbvisual_set_show_always(show_always)

    def tw_dir_show_change(self):
        previo = self.db_games.read_config("GRAPHICS_SHOW_ALLWAYS", False)
        self.db_games.save_config("GRAPHICS_SHOW_ALLWAYS", not previo)
        self.graphic_board_reset()

    def tw_locale_change(self):
        previo = self.db_games.read_config("GRAPHICS_SPECIFIC", False)
        self.db_games.save_config("GRAPHICS_SPECIFIC", not previo)
        self.graphic_board_reset()

    def tw_resize_columns(self):
        with QTMessages.one_moment_please(self.wb_database, _("Resizing")):
            self.grid.resizeColumnsToContents()

    def tw_change_height(self):
        cheight = QTMessages.read_simple(
            self,
            _("Databases"),
            _("Height"),
            str(self.configuration.x_databases_rowheight),
            mas_info=f"{_('By default')} = 24",
        )
        if cheight:
            if cheight.isdigit():
                height = int(cheight)
                if height > 0:
                    self.configuration.x_databases_rowheight = height
                    self.configuration.graba()
                    self.grid.set_height_row(height)

    def tw_utilities(self):
        is_empty = self.db_games.is_empty()

        menu = QTDialogs.LCMenu(self)
        if not is_empty:
            menu.opcion(self.tw_massive_analysis, _("Mass analysis"), Iconos.Analizar(), shortcut="Alt+A")
            menu.separador()
            menu.opcion(
                self.goto_registro,
                _('Go to the record'),
                Iconos.GoToNext(),
                shortcut="Ctrl+G",
            )
            menu.separador()
            menu.opcion(self.tw_polyglot, _("Create a polyglot book"), Iconos.Book())
            menu.separador()
            menu.opcion(self.tw_themes, _("Statistics on tactical themes"), Iconos.Tacticas())
            menu.separador()
            menu.opcion(self.tw_remove_duplicates, _("Remove duplicates"), Iconos.Remove1())
            menu.separador()
            submenu = menu.submenu(_("Remove comments/ratings/analysis"), Iconos.DeleteColumn())
            submenu1 = submenu.submenu(_("All elements"), Iconos.Borrar())
            submenu1.opcion(self.tw_remove_comments_all, _("All registers"), Iconos.PuntoVerde())
            li_sel = self.grid.list_selected_recnos()
            submenu1.separador()
            submenu1.opcion(
                self.tw_remove_comments_selected,
                f"{_('Only selected games')} [{len(li_sel)}]",
                Iconos.PuntoAzul(),
            )
            submenu.separador()
            submenu2 = submenu.submenu(_("Certain elements"), Iconos.Director())
            submenu2.opcion(
                self.tw_remove_comments_partial_all,
                _("All registers"),
                Iconos.PuntoVerde(),
            )
            submenu2.separador()
            submenu2.opcion(
                self.tw_remove_comments_partial_selected,
                f"{_('Only selected games')} [{len(li_sel)}]",
                Iconos.PuntoAzul(),
            )
            menu.separador()
            menu.opcion(
                self.generate_positions_file,
                _("Regenerate index positions file"),
                Iconos.Board(),
            )
            menu.separador()

        menu.opcion(self.tw_up, _("Move the active record up"), Iconos.MoveUp(), shortcut="Alt+Up")
        menu.separador()
        menu.opcion(self.tw_down, _("Move the active record down"), Iconos.MoveDown(), shortcut="Alt+Down")
        menu.separador()

        menu.opcion(self.tw_tags, _("Update tags"), Iconos.Tags())
        menu.separador()
        menu.opcion(self.tw_pack, _("Pack database"), Iconos.Pack())

        resp = menu.lanza()
        if resp:
            resp()

    def tw_gm(self):
        name = ""
        player = ""
        li_selected = self.grid.list_selected_recnos()
        selected = len(li_selected) > 1
        side = ""
        result = ""

        while True:
            title = _("Play like a Grandmaster")
            title = _X(_("Create training to %1"), title)
            form = FormLayout.FormLayout(self, title, Iconos.GranMaestro(), minimum_width=640)

            form.separador()

            form.edit(_("Training name"), name)
            form.separador()

            form.edit_np(
                '<div align="right">%s:<br>%s</div>'
                % (
                    _("Only the following players"),
                    _("(You can add multiple aliases separated by ; and wildcards with *)"),
                ),
                player,
            )
            form.separador()

            form.checkbox(_("Only selected games"), selected)
            form.separador()

            li = [(_("White & Black"), None), (_("White"), WHITE), (_("Black"), BLACK)]
            form.combobox(_("Side"), li, side)
            form.separador()

            li = [
                (_("Any"), None),
                (_("Win"), "Win"),
                (f"{_('Win')}+{_('Draw')}", "Win+Draw"),
                (_("Loss"), "Lost"),
                (f"{_('Loss')}+{_('Draw')}", "Lost+Draw"),
            ]
            form.combobox(_("Result"), li, result)
            form.separador()

            resultado = form.run()

            if resultado is None:
                return

            accion, li_gen = resultado
            name, player, selected, side, result = li_gen

            if not name:
                QTMessages.message_error(self, _("Name missing"))
                continue

            name = Util.valid_filename(name)

            li_players = player.upper().split(";") if player else None

            fgm = GM.FabGM(name, li_players, side, result)

            if not selected:
                li_selected = range(self.db_games.reccount())
            nregs = len(li_selected)
            mensaje = f"{_('Game')}  %d/{nregs!s}"
            tmp_bp = QTProgressBars.ProgressBarSimple(self, title, "", nregs).mostrar()

            for n, recno in enumerate(li_selected):
                if tmp_bp.is_canceled():
                    break

                game: Game.Game = self.db_games.read_game_recno(recno)
                if n:
                    tmp_bp.pon(n)
                tmp_bp.mensaje(mensaje % (n + 1,))

                if game.is_fen_initial():
                    fgm.other_game(game)

            _is_canceled = tmp_bp.is_canceled()
            tmp_bp.cerrar()

            if not _is_canceled:
                is_created = fgm.xprocesa()

                if is_created:
                    li_created = [name]
                    li_not_created = None
                else:
                    li_not_created = [name]
                    li_created = None
                WDB_Trainings.message_creating_trainings(self, li_created, li_not_created)

            return

    def tw_uti_tactic(self):
        def rutina_datos(recno, skip_first, max_depth):
            dic = {}
            for key in self.db_games.li_fields:
                dic[key] = self.db_games.field(recno, key)
            p: Game.Game = self.db_games.read_game_recno(recno)
            if skip_first:
                dic["PGN_REAL"] = p.pgn()
                p.skip_first()

            if max_depth:
                p.set_max_moves(max_depth)
            p.remove_bad_variations()
            fen = dic["FEN"] = p.first_position.fen()
            p.set_tag("FEN", fen)
            try:
                dic["PGN"] = p.pgn()
            except TypeError:
                return None
            dic["PLIES"] = len(p)
            return dic

        li_registros_selected = self.grid.list_selected_recnos()
        li_registros_total = range(self.db_games.reccount())

        WDB_Trainings.create_tactics(
            self,
            li_registros_selected,
            li_registros_total,
            rutina_datos,
            self.db_games.get_name(),
        )

    def tw_training_positions(self):
        def rutina_datos(recno, skip_first, max_depth):
            try:
                dic = {}
                for key in self.db_games.li_fields:
                    dic[key] = self.db_games.field(recno, key)
                p = self.db_games.read_game_recno(recno)
                if skip_first:
                    dic["PGN_REAL"] = p.pgn()
                    p.skip_first()
                    dic["FEN"] = p.get_tag("FEN")
                if max_depth:
                    p.set_max_moves(max_depth)
                p.remove_bad_variations()
                dic["PGN"] = p.pgn()
                dic["PLIES"] = len(p)
            except TypeError:
                QTMessages.message_error(self, f"{_('Error')}: {recno + 1}")
                return {}
            return dic

        li_registros_selected = self.grid.list_selected_recnos()
        li_registros_total = list(range(self.db_games.reccount()))

        WDB_Trainings.create_training_positions(
            self,
            li_registros_selected,
            li_registros_total,
            rutina_datos,
            self.db_games.get_name(),
        )

    def tw_pack(self):
        with QTMessages.one_moment_please(self.wb_database):
            self.db_games.pack()

    def tw_massive_analysis(self):
        li_seleccionadas = self.grid.list_selected_recnos()
        n_seleccionadas = len(li_seleccionadas)

        alm = WindowAnalysisParam.massive_analysis_parameters(
            self, self.configuration, n_seleccionadas, is_database=True
        )
        if not alm:
            return

        if alm.multiple_selected:
            nregs = n_seleccionadas
        else:
            nregs = self.db_games.reccount()
            li_seleccionadas = None

        self.setDisabled(True)
        RunAnalysisControl.lanzar_analisis_masivo(self, alm, nregs, li_seleccionadas)
        self.setDisabled(False)

        if alm.accuracy_tags or alm.themes_tags:
            if not self.rehaz_columnas():
                self.db_games.reset_cache()
                self.grid.refresh()

    def tw_themes(self):
        with QTMessages.one_moment_please(self.wb_database, _("Analyzing tactical themes"), with_cancel=True) as um:
            a = WDB_Theme_Analysis.SelectedGameThemeAnalyzer(self, um)
            if a.is_canceled():
                return

        if len(a.dic_themes) == 0:
            QTMessages.message(self, _("No themes were found in selected games!"))
            return
        wma = WDB_Theme_Analysis.WDBMoveAnalysis(self, a.li_output_dic, a.title, a.missing_tags_output)
        wma.exec()

    def tw_remove_duplicates(self):
        if not QTMessages.pregunta(self, f"{_('Remove duplicates')}\n{_('Are you sure?')}"):
            return

        with QTMessages.one_moment_please(self.wb_database, _("Remove duplicates")):
            self.db_games.remove_duplicates()

        self.grid.refresh()
        self.update_status()

    def tw_remove_comments_all(self):
        self.tw_remove_comments(None)

    def tw_remove_comments_selected(self):
        self.tw_remove_comments(self.grid.list_selected_recnos())

    def tw_remove_comments(self, li_regs):
        if not QTMessages.pregunta(self, f"{_('Remove comments/ratings/analysis')}\n{_('Are you sure?')}"):
            return

        with QTMessages.one_moment_please(self.wb_database, _("Remove comments/ratings/analysis")):
            self.db_games.remove_data(li_regs)

        QTMessages.temporary_message(self, _("Done"), 0.8, with_image=False)

    def tw_remove_comments_partial_all(self):
        self.tw_remove_comments_partial(None)

    def tw_remove_comments_partial_selected(self):
        self.tw_remove_comments_partial(self.grid.list_selected_recnos())

    def tw_remove_comments_partial(self, li_regs):
        w = WDB_RemComVariations.WRemoveCommentsVariations(self.wb_database, "databases_partial_remove2", False)
        if w.exec():
            if li_regs is None:
                li_regs = range(self.db_games.reccount())

            if len(li_regs) == 0:
                return

            rem_themes = w.rem.rem_themes if self.db_games.has_field(TACTICTHEMES) else False

            pb = QTProgressBars.ProgressBarWithTime(self, _("Remove comments and variations"), show_time=True)
            pb.set_total(len(li_regs))
            pb.mostrar()
            for pos, recno in enumerate(li_regs):
                if pb.is_canceled():
                    break
                pb.pon(pos)
                game = self.db_games.read_data(recno)
                if game is not None:
                    game, changed = w.run_game(game)
                    if changed:
                        self.set_changes(True)
                        if rem_themes:
                            game.del_tag(TACTICTHEMES)
                            self.db_games.modify(recno, game)
                        else:
                            self.db_games.save_data(recno, game)
            pb.close()
            self.grid.refresh()
            QTMessages.temporary_message(self, _("Done"), 0.8, with_image=False)

    def tw_polyglot(self):
        titulo = f"{self.db_games.get_name()}.bin"
        resp = PolyglotImportExports.export_polyglot_config(self, self.configuration, titulo)
        if resp is None:
            return
        path_bin, uniform = resp
        resp = PolyglotImportExports.import_polyglot_config(self, self.configuration, os.path.basename(path_bin), False)
        if resp is None:
            return
        (
            plies,
            in_opening,
            st_side,
            st_results,
            ru,
            min_games,
            min_score,
            li_players,
            calc_weight,
            save_score,
        ) = resp
        db = UtilSQL.DictBig()

        def fadd(keymove, count, pts_add):
            num, pts = db.get(keymove, (0, 0))
            num += count
            pts += pts_add
            db[keymove] = num, pts

        dltmp = PolyglotImportExports.ImportarPGNDB(self, titulo)
        dltmp.show()

        ok = PolyglotImportExports.add_db(
            self.db_games,
            plies,
            in_opening,
            st_results,
            st_side,
            li_players,
            ru,
            dltmp.dispatch,
            fadd,
        )
        dltmp.close()

        if ok:
            PolyglotImportExports.create_bin_from_dbbig(
                self,
                path_bin,
                db,
                min_games,
                min_score,
                calc_weight,
                save_score,
                uniform,
            )

    def tw_exportar_db(self, lista):
        dbpath = QTDialogs.select_db(self, self.configuration, False, True)
        if not dbpath:
            return
        if dbpath == ":n":
            name = os.path.basename(self.db_games.path_file) if self.is_temporary else ""
            dbpath = WDB_GUtils.new_database(self, self.configuration, name=name)
            if dbpath is None:
                return

        dl_tmp = QTDialogs.ImportarFicheroDB(self)
        dl_tmp.put_exported()
        dl_tmp.show()

        dbn = DBgames.DBgames(dbpath)
        if dbn.allows_duplicates:
            dl_tmp.hide_duplicates()
        dbn.append_db(self.db_games, lista, dl_tmp)
        dbn.close()
        if not self.is_temporary:
            self.changes = False

    def tw_exportar_pgn(self, only_selected=False):
        w = WindowSavePGN.WSaveVarios(self, with_remcomments=True)
        if w.exec():
            dic_result = w.dic_result
            remove_comments = dic_result["REMCOMMENTSVAR"]
            with_seventags = dic_result["SEVENTAGS"]
            ws = WindowSavePGN.FileSavePGN(self, dic_result)
            if ws.open():
                pb = QTProgressBars.ProgressBarWithTime(self, _("Saving..."), formato1="%v/%m (%p%)")
                pb.mostrar()
                if only_selected:
                    li_sel = self.grid.list_selected_recnos()
                else:
                    li_sel = list(range(self.db_games.reccount()))
                pb.set_total(len(li_sel))
                for n, recno in enumerate(li_sel):
                    pb.pon(n)
                    try:
                        game = self.db_games.read_game_recno(recno)
                    except AttributeError:
                        return
                    if pb.is_canceled():
                        break
                    if game is None:
                        continue
                    if remove_comments:
                        game.remove_info_moves()
                    if with_seventags:
                        game.add_seventags()
                    pgn = game.pgn()
                    result = game.resultado()
                    if n > 0 or not ws.is_new:
                        ws.write("\n\n")
                    if result in ("*", "1-0", "0-1", "1/2-1/2"):
                        if not pgn.endswith(result):
                            pgn += f" {result}"
                    ws.write(f"{pgn}\n")

                if not pb.is_canceled():
                    self.set_changes(False)
                pb.close()
                ws.close()
                QTMessages.temporary_message(self, _("Saved"), 1.2)

    def tw_exportar_csv(self, only_selected):
        dic_csv = self.configuration.read_variables("CSV")
        path_csv = SelectFiles.save_file(
            self,
            f"{_('Export')} - {_('To a CSV file')}",
            dic_csv.get("FOLDER", self.configuration.paths.folder_userdata()),
            "csv",
        )
        if not path_csv:
            return
        if not path_csv.lower().endswith(".csv"):
            path_csv = f"{path_csv.strip()}.csv"
        dic_csv["FOLDER"] = os.path.dirname(path_csv)
        self.configuration.write_variables("CSV", dic_csv)
        pb = QTProgressBars.ProgressBarWithTime(self, _("Saving..."))
        pb.setFixedWidth(360)
        pb.mostrar()
        if only_selected:
            li_sel = self.grid.list_selected_recnos()
        else:
            li_sel = list(range(self.db_games.reccount()))
        pb.set_total(len(li_sel))
        li_fields = []
        for col in self.grid.columns_displayables.li_columns:
            key = col.key
            if key.startswith("__") or key.upper() == "ROWID":
                continue
            li_fields.append((key, col.head))

        with open(path_csv, mode="w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            li_data = []
            for key, head in li_fields:
                li_data.append(head)
            li_data.append("PGN")
            writer.writerow(li_data)

            for n, recno in enumerate(li_sel):
                pb.pon(n)
                if pb.is_canceled():
                    break
                li_data = []
                for key, head in li_fields:
                    li_data.append(self.db_games.field(recno, key))
                game = self.db_games.read_game_recno_base(recno)
                pgn = game.pgn_base_raw()
                li_data.append(pgn)
                writer.writerow(li_data)

        canceled = pb.is_canceled()
        if not canceled:
            QTMessages.temporary_message(self, _("Saved"), 0.8)
            if not self.is_temporary:
                self.changes = False
        pb.close()
        if not canceled:
            Util.startfile(path_csv)

    def tw_export_pgn_list(self, lista):
        self.tw_export_pgn_list_impl(lista)

    def tw_export_csv_list(self, lista):
        self.tw_exportar_csv_impl(lista)

    def tw_export_db_list(self, lista):
        self.tw_exportar_db(lista)

    def tw_export_pgn_list_impl(self, lista):
        w = WindowSavePGN.WSaveVarios(self, with_remcomments=True)
        if w.exec():
            dic_result = w.dic_result
            remove_comments = dic_result["REMCOMMENTSVAR"]
            with_seventags = dic_result["SEVENTAGS"]
            ws = WindowSavePGN.FileSavePGN(self, dic_result)
            if ws.open():
                pb = QTProgressBars.ProgressBarWithTime(self, _("Saving..."), formato1="%v/%m (%p%)")
                pb.mostrar()
                pb.set_total(len(lista))
                for n, recno in enumerate(lista):
                    pb.pon(n)
                    try:
                        game = self.db_games.read_game_recno(recno)
                    except AttributeError:
                        return
                    if pb.is_canceled():
                        break
                    if game is None:
                        continue
                    if remove_comments:
                        game.remove_info_moves()
                    if with_seventags:
                        game.add_seventags()
                    pgn = game.pgn()
                    result = game.resultado()
                    if n > 0 or not ws.is_new:
                        ws.write("\n\n")
                    if result in ("*", "1-0", "0-1", "1/2-1/2"):
                        if not pgn.endswith(result):
                            pgn += f" {result}"
                    ws.write(f"{pgn}\n")

                if not pb.is_canceled():
                    self.set_changes(False)
                    pb.close()
                ws.close()
                QTMessages.temporary_message(self, _("Saved"), 1.2)

    def tw_exportar_csv_impl(self, lista):
        dic_csv = self.configuration.read_variables("CSV")
        path_csv = SelectFiles.save_file(
            self,
            f"{_('Export')} - {_('To a CSV file')}",
            dic_csv.get("FOLDER", self.configuration.paths.folder_userdata()),
            "csv",
        )
        if not path_csv:
            return
        if not path_csv.lower().endswith(".csv"):
            path_csv = f"{path_csv.strip()}.csv"
        dic_csv["FOLDER"] = os.path.dirname(path_csv)
        self.configuration.write_variables("CSV", dic_csv)
        pb = QTProgressBars.ProgressBarWithTime(self, _("Saving..."))
        pb.setFixedWidth(360)
        pb.mostrar()
        pb.set_total(len(lista))
        li_fields = []
        for col in self.grid.columns_displayables.li_columns:
            key = col.key
            if key.startswith("__") or key.upper() == "ROWID":
                continue
            li_fields.append((key, col.head))

        with open(path_csv, mode="w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            li_data = []
            for key, head in li_fields:
                li_data.append(head)
            li_data.append("PGN")
            writer.writerow(li_data)

            for n, recno in enumerate(lista):
                pb.pon(n)
                if pb.is_canceled():
                    break
                li_data = []
                for key, head in li_fields:
                    li_data.append(self.db_games.field(recno, key))
                game = self.db_games.read_game_recno_base(recno)
                pgn = game.pgn_base_raw()
                li_data.append(pgn)
                writer.writerow(li_data)

        canceled = pb.is_canceled()
        if not canceled:
            QTMessages.temporary_message(self, _("Saved"), 0.8)
            if not self.is_temporary:
                self.changes = False
        try:
            pb.close()
        except RuntimeError:
            pass
        if not canceled:
            Util.startfile(path_csv)

    def tw_importar_pgn(self, path_pgn=None, rem_comvar_run=None, filter_func=None):
        if path_pgn is None:
            files = SelectFiles.select_pgns(self)
            if not files:
                return
        else:
            if type(path_pgn) is list:
                files = path_pgn
            else:
                files = [
                    path_pgn,
                ]

        dl_tmp = QTDialogs.ImportarFicheroPGN(self)
        if self.db_games.allows_duplicates:
            dl_tmp.hide_duplicates()
        dl_tmp.show()
        self.db_games.import_pgns(files, dl_tmp, rem_comvar_run=rem_comvar_run, filter_func=filter_func)
        self.set_changes(True)

        self.rehaz_columnas()
        self.actualiza(True)
        if self.wsummary:
            self.wsummary.reset()

    def tw_importar_pgn_unified(self):
        w = WDB_ImportPGN.WImportPGN(self)
        if not w.exec():
            return

        files = w.files
        rem_comvar_run = w.get_rem_run()
        filter_func = w.filter_func

        self.tw_importar_pgn(path_pgn=files, rem_comvar_run=rem_comvar_run, filter_func=filter_func)

    def tw_importar_db(self):
        path = QTDialogs.select_db(self, self.configuration, False, False)
        if not path:
            return
        dl_tmp = QTDialogs.ImportarFicheroDB(self)
        if self.db_games.allows_duplicates:
            dl_tmp.hide_duplicates()
        dl_tmp.show()

        dbn = DBgames.DBgames(path)
        self.db_games.append_db(dbn, range(dbn.all_reccount()), dl_tmp)
        self.set_changes(True)

        self.rehaz_columnas()
        self.actualiza(True)
        if self.wsummary is not None:
            self.wsummary.reset()

    def tw_importar_lichess_puzzles(self):
        mens_base = _("You must follow the next steps")
        mens_puzzles = _("Download the puzzles in csv format from LiChess website")
        link_puzzles = "https://database.lichess.org/#puzzles"

        mens_7z = _("Uncompress this file with a tool like PeaZip")
        link_7z = "https://peazip.github.io/"
        mens_unzip = _("Uncompress this file")

        mens_eco = _(
            "If you want to include a field with the opening, you have to download and unzip in the same folder as the puzzle file, the file indicated below"
        )
        link_eco = "https://sourceforge.net/projects/lucaschessr/files/Version_R2/lichess_dict_pv_ids.zip/download"
        idea = _("Original idea and more information")
        link_idea = "https://cshancock.netlify.app/post/2021-06-23-lichess-puzzles-by-eco"

        mensaje = f"{mens_base}:"
        mensaje += "<ol>"

        mensaje += f"<li>{mens_puzzles}"
        mensaje += f'<ul><li><a href="{link_puzzles}">{link_puzzles}</a></li></ul>'
        mensaje += "</li>"

        if Util.is_windows():
            mensaje += f"<li>{mens_7z}"
            mensaje += f'<ul><li><a href="{link_7z}">{link_7z}</a></li></ul>'
            mensaje += "</li>"
        else:
            mensaje += f"<li>{mens_unzip}</li>"

        mensaje += f"<li>{mens_eco}"
        mensaje += "<ul>"
        mensaje += f'<li><a href="{link_eco}">{link_eco}</a></li>'
        mensaje += f'<li>{idea}: <a href="{link_idea}">{link_idea}</a></li>'
        mensaje += "</ul>"
        mensaje += "</li>"

        mensaje += "</ol>"
        mensaje += f"<br>{_('The import takes a long time.')}"

        if not QTMessages.pregunta(self, mensaje, label_yes=_("Continue"), label_no=_("Cancel")):
            return

        path = SelectFiles.read_file(
            self,
            self.configuration.paths.folder_userdata(),
            "csv",
            _("From the Lichess Puzzle Database"),
        )
        if not path:
            return

        tam = Util.filesize(path)
        if tam < 10:
            return

        dic_gid_pv = {}
        path_eco = Util.opj(os.path.dirname(path), "lichess_dict_pv_ids.sqlite")
        if Util.exist_file(path_eco):
            um = QTMessages.working(self)
            with UtilSQL.DictTextSQL(path_eco) as db_sqltext:
                dic = db_sqltext.as_dictionary()
                for pv, txt in dic.items():
                    opening = OpeningsStd.ap.assign_pv(pv)
                    if opening:
                        gids = txt.split("|")
                        for gid in gids:
                            dic_gid_pv[gid] = opening
            um.final()

        def url_id(url):
            liu = url.split("/")
            key = liu[-1]
            if "black" in key:
                key = liu[-2]
            if "#" in key:
                key = key.split("#")[0]
            return key

        with open(path, "r") as f:
            pb = QTProgressBars.ProgressBarWithTime(self, _("Importing"), formato1="%p%", show_time=False)
            pb.setFocus()
            pb.set_total(tam)
            pb.show()
            csv_reader = csv.reader(f)
            pos_ftell = 0
            for pos, row in enumerate(csv_reader):
                if len(row) < 9:
                    continue

                pos_ftell += sum(len(tag) for tag in row) + 1 + len(row)

                if pos == 0:
                    li_tags = [tag.upper() for tag in row]
                    pos_fen = li_tags.index("FEN")
                    pos_gameurl = li_tags.index("GAMEURL")
                    pos_moves = li_tags.index("MOVES")
                    del row[pos_moves]
                    if dic_gid_pv:
                        row.append("Opening")
                        row.append("ECO")
                    li_tags = [tag.upper() for tag in row]
                    sql = self.db_games.create_sql_insert(li_tags)
                    self.db_games.check_columns(row)
                    continue
                fen = row[pos_fen]
                pv = row[pos_moves]
                if dic_gid_pv:
                    gid = url_id(row[pos_gameurl])
                    opening = dic_gid_pv.get(gid)
                    if opening:
                        name = opening.tr_name
                        eco = opening.eco
                    else:
                        name = ""
                        eco = ""
                    row.append(name)
                    row.append(eco)
                del row[pos_moves]

                with_commit = pos % 100000 == 0
                self.db_games.add_reg_lichess(sql, fen, pv, row, with_commit)

                if pos % 10 == 0:
                    pb.pon(pos_ftell)
                    if pb.is_canceled():
                        break
            pb.cerrar()
        self.db_games.commit()
        self.set_changes(True)

        self.rehaz_columnas()
        self.actualiza(True)

    def tw_importar_lichess_user(self):
        iext = WDB_ExternalImporter.Lichess(self, self.db_games)
        if iext.params():
            if iext.import_games():
                self.rehaz_columnas()
                self.grid.refresh()
                self.update_status()
                self.grid.gotop()

    def tw_importar_chesscom_user(self):
        iext = WDB_ExternalImporter.ChessCom(self, self.db_games)
        if iext.params():
            if iext.import_games():
                self.rehaz_columnas()
                self.grid.refresh()
                self.update_status()
                self.grid.gotop()

    def tw_menu_columns(self):
        dic_conf = self.configuration.read_variables(self.key_columns)
        menu = QTDialogs.LCMenu(self)
        menu.opcion(self.tw_edit_columns, _("Configure the columns"), Iconos.EditColumns())
        menu.separador()

        st_letters = set()

        def set_name(x):
            for pos, c in enumerate(x):
                if c.upper() not in st_letters:
                    st_letters.add(c.upper())
                    return f"{x[:pos]}&{x[pos:]}"
            return x

        for name in dic_conf:
            menu.opcion(name, set_name(name), Iconos.PuntoAzul())
        menu.separador()
        menu.opcion(self.tw_reinit_columns, _("Reinit"), Iconos.Reiniciar())
        resp = menu.lanza()
        if resp is None:
            return
        if isinstance(resp, str):
            conf = dic_conf.get(resp)
            self.grid.o_columns.restore_dic(conf, self.grid)
            dcabs = self.db_games.read_config("dcabs", {})
            for col in self.grid.o_columns.li_columns:
                dcabs[col.key] = col.head
            self.db_games.save_config("dcabs", dcabs)
            self.grid.reread_columns()
        else:
            resp()

    def tw_reinit_columns(self):
        self.grid.o_columns = self.lista_columnas()
        self.grid.reread_columns()

    def tw_edit_columns(self):
        w = GridEditCols.EditCols(self.grid, self.key_columns, self.lista_columnas())
        if w.exec():
            o_columns = self.grid.o_columns
            dcabs = self.db_games.read_config("dcabs", {})
            for col in o_columns.li_columns:
                dcabs[col.key] = col.head
            self.db_games.save_config("dcabs", dcabs)
            self.grid.reread_columns()
