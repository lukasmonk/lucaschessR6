import random

import chess
from PySide6 import QtCore, QtWidgets

import Code
from Code.Board import WBoardColors
from Code.QT import (
    Colocacion,
    Controles,
    Iconos,
    LCDialog,
    QTDialogs,
)
from Code.Z import Util


class BoardVisualMenu:
    """
    Board menu controller.

    Responsibility:
    - Visual menus
    - Board appearance actions
    """

    def __init__(self, board):
        self._board = board

    def launch_visual_menu(self):
        board = self._board
        if not board.with_menu_visual:
            return

        menu = QTDialogs.LCMenu(board)

        menu.opcion("colors", _("Colors"), Iconos.Colores())
        menu.separador()
        menu.opcion("pieces", _("Pieces"), board.pieces.icono("K"))
        menu.separador()
        c = str(board.main_window)
        ok = True
        if "Main" in c:
            ok = not board.main_window.isMaximized()

        if ok:
            menu.opcion("size", _("Change board size"), Iconos.ResizeBoard())
            menu.separador()

        submenu = menu.submenu(_("By default"), Iconos.Defecto())
        submenu.opcion("def_todo1", "1", Iconos.m1())
        submenu.opcion("def_todo2", "2", Iconos.m2())
        submenu.opcion("def_todo3", "3", Iconos.m3())

        menu.separador()
        if board.with_director:
            menu.opcion("director", f"{_('Director')} [{_('F1-F10')}] ", Iconos.Director())
            menu.separador()

        if board.can_be_rotated:
            menu.opcion(
                "girar",
                f"{_('Flip the board')} [{_('ALT')}-F]",
                Iconos.JS_Rotacion(),
            )
            menu.separador()

        menu.opcion("keys", f"{_('Active keys')} [{_('ALT')}-K]", Iconos.Rename())
        menu.separador()

        resp = menu.lanza()
        if resp is None:
            return
        elif resp == "colors":
            menucol = QTDialogs.LCMenu(board)
            menucol.opcion("edit", _("Edit"), Iconos.EditarColores())
            menucol.separador()
            li_temas = Util.restore_pickle(Code.configuration.paths.file_themes())
            if li_temas:
                WBoardColors.add_menu_themes(menucol, li_temas, "tt_")
                menucol.separador()
            for entry in Util.listdir(Code.path_resource("Themes")):
                fich = entry.name
                if fich.lower().endswith(".lktheme3"):
                    board.fich_ = fich[:-9]
                    name = board.fich_
                    menucol.opcion(f"ot_{fich}", name, Iconos.Division())
            resp = menucol.lanza()
            if resp:
                if resp == "edit":
                    w = WBoardColors.WBoardColors(board)
                    w.exec()
                else:
                    self._set_colors(li_temas, resp)

        elif resp == "pieces":
            w = WChoosePieces(board, board.config_board.nomPiezas())
            if w.exec() == QtWidgets.QDialog.DialogCode.Accepted and w.nom_elegida:
                board.change_the_pieces(w.nom_elegida)

        elif resp == "size":
            self._change_size()

        elif resp == "girar":
            board.rotate_board()

        elif resp == "director":
            board.launch_director()

        elif resp == "keys":
            board.show_keys()

        elif resp.startswith("def_todo"):
            board.configuration.change_theme_num(int(resp[-1]))
            board.config_board = board.configuration.reset_conf_board(
                board.config_board.id(), board.config_board.width_piece()
            )
            if board.config_board.is_base:
                nom_pieces_ori = board.config_board.nomPiezas()
                board.change_the_pieces(nom_pieces_ori)
            board.reset(board.config_board)
            if hasattr(board.main_window.parent, "adjust_size"):
                board.main_window.parent.adjust_size()

    def _change_size(self):
        imp = WTamBoard(self._board)
        imp.colocate()
        imp.exec()

    def _set_colors(self, li_temas, resp):
        board = self._board
        if resp.startswith("tt_"):
            tema = li_temas[int(resp[3:])]

        else:
            fich = Code.path_resource(f"Themes/{resp[3:]}")
            tema = WBoardColors.elige_tema(board, fich)

        if tema:
            board.config_board.leeTema(tema["o_tema"])
            if "o_base" in tema:
                board.config_board.leeBase(tema["o_base"])

            board.config_board.guardaEnDisco()
            pac = board.pieces_are_active
            pac_sie = board.side_pieces_active
            board.draw_window()
            board.set_position(board.last_position)
            if pac and pac_sie is not None:
                board.activate_side(pac_sie)


class WTamBoard(QtWidgets.QDialog):
    def __init__(self, board):

        QtWidgets.QDialog.__init__(self, board.parent())

        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose, True)

        self.setWindowTitle(_("Change board size"))
        self.setWindowIcon(Iconos.ResizeBoard())
        self.setWindowFlags(
            QtCore.Qt.WindowType.WindowCloseButtonHint
            | QtCore.Qt.WindowType.Dialog
            | QtCore.Qt.WindowType.WindowTitleHint
        )

        self.dispatch_size = board.dispatch_size
        self.board = board
        self.config_board = board.config_board

        ap = self.config_board.width_piece()

        self.antes = ap

        li_tams = [
            (_("Very large"), 80),
            (_("Large"), 64),
            (_("Medium"), 48),
            (_("Medium-small"), 32),
            (_("Small"), 24),
            (_("Very small"), 16),
            (_("Custom size"), 0),
            (_("Initial size"), -1),
            (_("By default"), -2),
        ]

        self.cb = Controles.CB(self, li_tams, self.width_for_cb(ap)).capture_changes(self.changed_width_cb)

        minimo = self.board.minimum_size
        maximo = board.calc_width_mx_piece() + 30

        self.sb = Controles.SB(self, ap, minimo, maximo).capture_changes(self.cambiado_tam_sb)

        self.sl = Controles.SL(self, minimo, maximo, ap, self.cambiado_tam_sl, tick=0).set_width(180)

        bt_aceptar = Controles.PB(self, "", rutina=self.aceptar, plano=False).set_icono(Iconos.Aceptar())

        layout = Colocacion.G()
        layout.control(bt_aceptar, 0, 0).control(self.cb, 0, 1).control(self.sb, 0, 2)
        layout.controlc(self.sl, 1, 0, 1, 3).margen(5)
        self.setLayout(layout)

        self.siOcupado = False
        self.siCambio = False
        self.board.allowed_extern_resize(False)

    @staticmethod
    def width_for_cb(ap):
        return ap if ap in (80, 64, 48, 32, 24, 16) else 0

    def colocate(self):
        self.show()  # Necesario para que calcule bien el tama_o antes de colocar
        pos = self.board.parent().mapToGlobal(self.board.pos())

        y = pos.y() - self.frameGeometry().height()
        y = max(y, 0)
        pos.setY(y)
        self.move(pos)

    def aceptar(self):
        self.close()

    def change_width(self):
        self.board.change_the_width(self.sb.valor())

    def dispatch(self):
        t = self.board
        if t.dispatch_size:
            t.dispatch_size()
        self.siCambio = True

    def changed_width_cb(self):
        if self.siOcupado:
            return
        self.siOcupado = True
        ct = self.config_board
        tam = self.cb.valor()

        if tam == 0:
            ct.width_piece(self.board.width_piece)
        elif tam == -1:
            tpz = self.antes
            ct.width_piece(tpz)
            self.cb.set_value(self.width_for_cb(tpz))
        elif tam == -2:
            self.cb.set_value(self.width_for_cb(ct.ponDefAnchoPieza()))
        else:
            ct.width_piece(tam)

        self.sb.set_value(self.config_board.width_piece())
        self.sl.set_value(self.config_board.width_piece())
        self.change_width()
        self.siOcupado = False
        self.dispatch()

    def cambiado_tam_sb(self):
        if self.siOcupado:
            return
        self.siOcupado = True
        tam = self.sb.valor()
        self.config_board.width_piece(tam)
        self.cb.set_value(self.width_for_cb(tam))
        self.change_width()
        self.sl.set_value(tam)
        self.siOcupado = False
        self.dispatch()

    def cambiado_tam_sl(self):
        if self.siOcupado:
            return
        self.siOcupado = True
        tam = self.sl.valor()
        self.config_board.width_piece(tam)
        self.cb.set_value(self.width_for_cb(tam))
        self.sb.set_value(tam)
        self.change_width()
        self.siOcupado = False
        self.dispatch()

    def closeEvent(self, event):
        self.config_board.guardaEnDisco()
        self.close()
        if self.siCambio:
            self.dispatch()
        if self.config_board.is_base:
            self.board.allowed_extern_resize(self.config_board.is_base)


class WChoosePieces(LCDialog.LCDialog):
    """
    Selector visual de juegos de piezas: lista con tira de muestra por conjunto y
    tablero de previsualización (sin menu visual, para no abrir otro selector
    desde aqui) mostrando una posicion FEN aleatoria.
    """

    LISTA = "K"  # mini-tira mostrada en cada fila de la lista
    CELDA_LISTA = 22
    ANCHO_LISTA = len(LISTA) * CELDA_LISTA + 150

    def __init__(self, board, actual):
        from Code.Base import Position
        from Code.Board import Board2

        LCDialog.LCDialog.__init__(self, board.parent(), _("Pieces"), Iconos.EditarColores(), "WChoosePieces")
        self.nom_elegida = actual

        # Lista de conjuntos, cada uno con su tira de muestra
        self.lista = QtWidgets.QListWidget(self)
        self.lista.setViewMode(QtWidgets.QListView.ViewMode.ListMode)
        self.lista.setUniformItemSizes(True)
        self.lista.setAlternatingRowColors(True)
        self.lista.setIconSize(QtCore.QSize(len(self.LISTA) * self.CELDA_LISTA, self.CELDA_LISTA))
        self.lista.setFixedWidth(self.ANCHO_LISTA)

        li = [x.name for x in Util.listdir(Code.path_resource("Pieces")) if x.is_dir()]
        li.sort(key=lambda rx: rx.lower())
        for name in li:
            ico = Code.all_pieces.strip_icono(name, self.LISTA, self.CELDA_LISTA)
            self.lista.addItem(QtWidgets.QListWidgetItem(ico, name))

        # Panel de previsualizacion: tablero con copia de la configuracion actual,
        # para que el cambio de piezas no toque la configuracion real hasta aceptar.
        self.lb_nombre = Controles.LB(self, actual or "").align_center().set_font_type(puntos=14, peso=75)

        geo = self.screen().availableGeometry()
        ancho = min(int(geo.width() * 0.72), 1000)
        width_piece = max(24, min(64, (geo.height() - 340) // 9))

        conf = board.config_board.copia(board.config_board.id())
        conf.width_piece(width_piece)
        self.preview = Board2.BoardEstatico(self, conf, with_menu_visual=False, with_director=False)
        self.preview.allowed_extern_resize(False)
        self.preview.disable_hard_focus()
        self._pos = Position.Position().read_fen(self._fen_aleatoria())
        self._set_preview_pieces(actual)

        ly_dcha = (
            Colocacion.V()
            .control(self.lb_nombre)
            .espacio(6)
            .otro(Colocacion.H().relleno().control(self.preview).relleno())
            .relleno()
        )
        ly_cuerpo = Colocacion.H().control(self.lista).otro(ly_dcha).margen(6)

        li_acciones = [
            (_("Accept"), Iconos.Aceptar(), self.aceptar),
            None,
            (_("Cancel"), Iconos.Cancelar(), self.cancelar),
            None,
        ]
        self.tb = QTDialogs.LCTB(self, li_acciones)

        self.setLayout(Colocacion.V().control(self.tb).otro(ly_cuerpo).margen(3))

        self.lista.currentRowChanged.connect(self._cambia_preview)
        self.lista.itemDoubleClicked.connect(lambda *_: self.aceptar())
        self.lista.setCurrentRow(li.index(actual) if actual in li else 0)

        self.restore_video(
            default_width=ancho,
            default_height=width_piece * 9 + 180,
        )

    @staticmethod
    def _fen_aleatoria():
        board = chess.Board()
        for _ in range(random.randint(8, 20)):
            if board.is_game_over():
                break
            board.push(random.choice(list(board.legal_moves)))
        return board.fen()

    def _set_preview_pieces(self, name):
        if name:
            self.preview.config_board.change_the_pieces(name)
        self.preview.draw_window()
        self.preview.set_position(self._pos)

    def _cambia_preview(self, row):
        item = self.lista.item(row)
        if item is not None:
            self.nom_elegida = name = item.text()
            self.lb_nombre.setText(name)
            self._set_preview_pieces(name)

    def aceptar(self):
        self.accept()

    def cancelar(self):
        self.nom_elegida = None
        self.reject()
