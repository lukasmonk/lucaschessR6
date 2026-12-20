from __future__ import annotations

from collections import Counter

from PySide6 import QtCore, QtGui, QtWidgets

import Code
from Code.Base import Position
from Code.Board import Board, BoardTypes
from Code.Config import Configuration
from Code.PathTo2000.Campaign import (
    BOARD_CELLS,
    EXIT_TYPES,
    PLAY_TYPES,
    TASK_TYPE_COORDINATES,
    TASK_TYPE_ENDING,
    TASK_TYPE_MINIATURE,
    TASK_TYPE_REPLAY,
    TASK_TYPE_TAMER,
    TASK_TYPE_TURN_ON_LIGHTS,
    TASK_TYPE_UNSCRAMBLE_MOVES,
    TASK_TYPE_WRITING_DOWN,
)
from Code.PathTo2000.MoveOutcome import REASON_NO_CREDITS
from Code.PathTo2000.PendingTask import build_pending
from Code.PathTo2000.TransportInventory import TransportInventory
from Code.QT import Colocacion, Controles, Iconos, LCDialog, Piezas, QTDialogs, QTMessages
from Code.Translations import TrListas
from Code.Z import Util


def a1h8_to_cell(a1h8: str) -> int | None:
    if not a1h8 or len(a1h8) < 2:
        return None
    col = ord(a1h8[0].lower()) - ord("a")
    try:
        row = int(a1h8[1]) - 1
    except ValueError:
        return None
    if not (0 <= col < 8 and 0 <= row < 8):
        return None
    return row * 8 + col


def cell_to_a1h8(cell_id: int) -> str:
    row, col = divmod(int(cell_id), 8)
    return f"{chr(ord('a') + col)}{row + 1}"


class WPathTo2000(LCDialog.LCDialog):
    # Piezas negras: caballo, alfil y torre
    TRANSPORT_PIECES = {
        "horse": "n",
        "bishop": "b",
        "rook": "r",
    }

    def __init__(self, parent, campaign, board_state, save_callback):
        super().__init__(parent, _("Path to 2000"), Iconos.PathTo2000(), "PATHTO2000")
        self.campaign = campaign
        self.board_state = board_state
        self.save_callback = save_callback
        self.pending_game = None
        self.pending_gas_station = False
        self.pending_level = None
        self.pending_exam = False
        # Casilla de origen (alfanumérica) elegida al pulsar la ficha, o None
        self.token_origin = None

        configuration: Configuration.Configuration = Code.configuration
        config_board = configuration.config_board("PATHTO2000", configuration.size_base())
        _apply_level_theme(config_board, campaign.level_index)
        transparency = _board_square_transparency(campaign)
        config_board.transBlancas(transparency)
        config_board.transNegras(transparency)
        self.board = Board.Board(self, config_board)
        self.board.draw_window()
        self.board.set_dispatch_size(self.refresh)
        self.board.set_side_bottom(True)
        # Dispatch como en el resto del programa: el tablero entrega las casillas
        # de origen y destino, y aquí se valida el movimiento y los créditos.
        self.board.set_dispatcher(self._dispatch_move, self._on_square_pressed)

        self._svg_cache = self._load_svg_cache()
        self._pieces = Piezas.ConjuntoPiezas.get_default()

        main_layout = Colocacion.H()
        main_layout.control(self.board).espacio(20)
        main_layout.otro(self._build_side_panel(self.board.ancho))

        window_layout = Colocacion.V()
        window_layout.control(self._build_header())
        window_layout.otro(main_layout)
        self.setLayout(window_layout)

        self._repaint()
        self._place_token()

    def _build_side_panel(self, high_board):
        """Columna derecha: créditos de gasolina y las piezas de transporte."""
        right_layout = Colocacion.V()

        right_layout.espacio(high_board * 10 // 100)
        tam = high_board * 15 // 100
        fsvg = Code.path_resource("IntFiles", "Routes", "PathTo2000", "svg", "bateria.svg")
        # El botón de gasolina acumula los créditos ganados en la gasolinera
        self.btn_credits = Controles.PB(self, str(self.campaign.inventory.credits), self.open_gas_station, plano=False)
        self.btn_credits.set_icono(QTDialogs.fsvg2ico(fsvg, tam), tam)
        self.btn_credits.set_font_type(puntos=tam)
        self.btn_credits.setMinimumSize(tam * 25 // 10, tam * 15 // 10)
        right_layout.control(self.btn_credits)
        right_layout.espacio(high_board * 5 // 100)

        self.transport_buttons = {}
        for transport_name in TransportInventory.TRANSPORTS:
            btn = QtWidgets.QPushButton()
            pieza = self.TRANSPORT_PIECES[transport_name]
            pm = self._pieces.pixmap(pieza, tam)
            btn.setIcon(QtGui.QIcon(pm))
            btn.setIconSize(QtCore.QSize(tam, tam))
            btn.setSizePolicy(
                QtWidgets.QSizePolicy.Policy.Expanding,
                QtWidgets.QSizePolicy.Policy.Expanding,
            )
            btn.setToolTip(f"{_('Cost')} {TransportInventory.COSTS[transport_name]}")
            btn.setStyleSheet("font-size: 10px; font-weight: bold;")
            btn.clicked.connect(lambda checked=False, tn=transport_name: self.select_transport(tn))
            self.transport_buttons[transport_name] = btn

            right_layout.control(btn)
            right_layout.espacio(6)

        right_layout.relleno()
        return right_layout

    def _build_header(self):
        """Barra superior: botones de la ventana y rótulo del nivel."""
        self.tb = Controles.TBrutina(self)
        self.tb.new(_("Close"), Iconos.MainMenu(), self.accept)
        self.tb.new(_("Config"), Iconos.Configurar(), self.open_config_menu)
        self.tb.new(_("Inventory"), Iconos.Inventario(), self.show_inventory)
        self.tb.new(_("Help"), Iconos.AyudaGR(), self.show_help)

        self.lb_level = Controles.LB(self, TrListas.level(self.campaign.level_index)).align_right()
        self.lb_level.set_font_type(puntos=42, peso=700)

        w = QtWidgets.QWidget(self)
        w.setObjectName("headerWidget")

        top_layout = Colocacion.H(w)
        top_layout.control(self.tb)
        top_layout.relleno()
        top_layout.control(self.lb_level)
        top_layout.espacio(30)
        top_layout.margen(3)

        style = "#headerWidget { border-bottom: 1px solid gray; border-top: 1px solid gray; }"
        w.setStyleSheet(style)
        return w

    @staticmethod
    def _load_svg_cache():
        cache = {}
        for name in (
                "run",
                "run2",
                "doma",
                "certificado",
                "candado",
                "miniatura",
                "coordenadas",
                "escritura",
                "finales",
                "unscramblemoves",
                "bateria",
                "turnonlights",
        ):
            path = Code.path_resource("IntFiles", "Routes", "PathTo2000", "svg", f"{name}.svg")
            with open(path, encoding="utf-8") as f:
                cache[name] = f.read()
        return cache

    def open_gas_station(self):
        # Cierra el tablero sin partida pendiente; la gasolinera corre en la ventana principal.
        self.pending_gas_station = True
        self.accept()

    def open_config_menu(self):
        menu = QTDialogs.LCMenu(self, _("Config"))
        menu.opcion("exam", _("Placement exam"), Iconos.Aceptar())
        menu.separador()
        mens_reinit = f'{_("Reinit")} - {TrListas.level(self.campaign.level_index)}'
        menu.opcion("reinit", mens_reinit, Iconos.Reiniciar())
        key = menu.lanza()
        if key == "exam":
            if QTMessages.pregunta(self, f'{_("Placement exam")}:<br><br>{_("The current expedition progress will be lost. Continue?")}'):
                self.pending_exam = True
                self.accept()
        elif key == "reinit":
            self.reset_level()

    def show_help(self):
        help_path = Code.help_resource("PathTo2000")
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(help_path))

    def show_inventory(self):
        rows = help_rows(self.campaign)

        menu = QTDialogs.LCMenu(self, _("Help"), Iconos.Ayuda())
        font = Controles.FontTypeNew(point_size_delta=4)
        menu.set_font(font)

        header, entries = rows[0], rows[1:]
        menu.opcion(None, header[1], is_disabled=True)
        menu.separador()

        for icon_name, text in entries:
            _add_help_row(menu, font, icon_name, text)

        menu.lanza()

    def select_transport(self, transport_name):
        self.board_state.switch_transport(transport_name)
        self.save_callback()
        self.refresh()

    def reset_level(self):
        mens = (f'{_("Reinit")} - {TrListas.level(self.campaign.level_index)}:<br><br>'
                f'{_("The current expedition progress will be lost. Continue?")}')
        if not QTMessages.pregunta(self, mens):
            return
        self.campaign.build_default()
        self.board_state.current_cell = self.campaign.current_position
        self.board_state.white_exit = self.campaign.white_exit
        self.board_state.black_exit = self.campaign.black_exit
        self.save_callback()
        self.refresh()

    def _on_square_pressed(self, _position, a1h8):
        """Pulsación sobre una casilla.

        Board.mousePressEvent retira los movables (los iconos) antes de llamar
        aquí, así que siempre hay que volver a pintar, haya movimiento o no.
        """
        cell_id = a1h8_to_cell(a1h8) if a1h8 else None
        if cell_id is None:
            self._repaint()
            return

        origin = self.token_origin
        if origin is None:
            if cell_id == self.campaign.current_position:
                # Pulsar la ficha la marca como origen del movimiento
                self.token_origin = a1h8
                self.board.show_selection(a1h8)
            self._repaint()
            return

        if a1h8_to_cell(origin) == cell_id:
            # Segunda pulsada sobre la propia ficha: se anula la selección
            self.token_origin = None
            self.board.hide_selection()
            self._repaint()
            return

        if not self._move_token(cell_id):
            self._repaint()
            return
        if self.pending_game is None:
            self.board.move_piece(origin, a1h8)
            self._repaint()

    def _dispatch_move(self, from_sq, to_sq, promotion=""):
        """Dispatch del tablero (arrastre): recibe las casillas y decide.

        Devuelve True si el movimiento es válido (ficha ya movida), False si hay
        que devolver la ficha a su casilla.
        """
        from_cell = a1h8_to_cell(from_sq)
        to_cell = a1h8_to_cell(to_sq)
        if from_cell is None or to_cell is None or from_cell == to_cell:
            return False
        if from_cell != self.board_state.current_cell:
            return False
        if not self._move_token(to_cell):
            self._repaint()
            return False
        if self.pending_game is not None:
            return True
        self.board.move_piece(from_sq, to_sq)
        self._repaint()
        return True

    def _move_token(self, to_cell: int) -> bool:
        """Valida el movimiento (casilla alcanzable y créditos) y lo aplica al modelo."""
        self.token_origin = None
        self.board.hide_selection()

        inventory = self.campaign.inventory
        outcome = self.board_state.move_to(to_cell, inventory.active)
        if not outcome.legal:
            if outcome.reason == REASON_NO_CREDITS:
                message = _("Not enough credits. Open the energy station.")
            else:
                message = _("That square cannot be reached with the current piece.")
            QTMessages.message_bold(self, message)
            return False

        self.save_callback()
        if outcome.starts_activity:
            self._queue_game_for_cell(outcome.destination_cell)
        return True

    def _queue_game_for_cell(self, cell_id: int):
        pending = build_pending(self.campaign, cell_id)
        if pending is None:
            return
        self.pending_game = pending
        # Cierra el tablero; el juego se lanza tras exec() en _open_board_window.
        self.accept()

    def refresh(self):
        """Reconstruye el tablero completo (iconos y ficha) y actualiza los botones."""
        self.token_origin = None
        self.board.hide_selection()
        self._update_side_panel()

        position = Position.Position()
        self.board.set_position(position)
        self.board.last_position = position
        self._draw_cell_icons()
        self._place_token()
        self.board.escena.update()

    def _repaint(self):
        """Repinta iconos y botones sin reconstruir la ficha.

        A diferencia de refresh(), no toca las piezas, así que se puede llamar
        mientras el tablero arrastra una ficha. No repinta si la ventana está
        cerrándose para lanzar una partida.
        """
        if self.pending_game is not None or self.pending_gas_station:
            return
        self._update_side_panel()
        self.board.remove_movables()
        self._draw_cell_icons()
        self.board.escena.update()

    def _update_side_panel(self):
        self.btn_credits.setText(str(self.campaign.inventory.credits))

        for transport_name, button in self.transport_buttons.items():
            if transport_name == self.campaign.inventory.active:
                button.setStyleSheet("font-size: 16px; font-weight: bold; background-color: #d9ead3;")
            else:
                button.setStyleSheet("font-size: 16px; font-weight: bold;")

    def _place_token(self):
        """La ficha del jugador es una pieza activa del tablero: se puede arrastrar."""
        campaign = self.campaign
        piece_letter = self.TRANSPORT_PIECES.get(campaign.inventory.active, "n")
        self.board.ensure_piece_at(piece_letter, cell_to_a1h8(campaign.current_position))
        self.board.enable_all()

    def _draw_cell_icons(self):
        for cell_id, icon_name in WPathTo2000._active_task_icons(self.campaign):
            self._place_cell_svg(cell_id, icon_name)

    @staticmethod
    def _active_task_icons(campaign) -> list[tuple[int, str]]:
        """(celda, icono) de las tareas sin resolver que se dibujan en el tablero."""
        active_cell = campaign.next_active_cell()
        icons = []
        for cell_id, task in campaign.tasks.items():
            if task.solved:
                continue
            if task.task_type in EXIT_TYPES:
                # Los finales se muestran sin candado; solo se activan al desbloquear.
                if cell_id != campaign.current_position:
                    icons.append((cell_id, "certificado"))
            elif task.task_type in PLAY_TYPES:
                if cell_id != active_cell:
                    icons.append((cell_id, "candado"))
                elif task.task_type == TASK_TYPE_REPLAY:
                    icons.append((cell_id, "run2"))
                else:
                    icons.append((cell_id, "run"))
            elif task.task_type in TASK_ICONS:
                icons.append((cell_id, TASK_ICONS[task.task_type]))
        return icons

    def _place_cell_svg(self, cell_id, svg_name):
        sq = cell_to_a1h8(cell_id)
        reg_svg = BoardTypes.SVG()
        reg_svg.a1h8 = sq + sq
        reg_svg.xml = self._svg_cache[svg_name]
        reg_svg.siMovible = False
        svg = self.board.create_svg(reg_svg)
        svg.block_data.psize = 90
        self.board.register_movable(svg)

    def closeEvent(self, event):
        self.save_callback()
        super().closeEvent(event)


# Icono de cada tipo de tarea en el tablero (los de juego dependen de la celda activa)
TASK_ICONS = {
    TASK_TYPE_TAMER: "doma",
    TASK_TYPE_TURN_ON_LIGHTS: "turnonlights",
    TASK_TYPE_MINIATURE: "miniatura",
    TASK_TYPE_COORDINATES: "coordenadas",
    TASK_TYPE_WRITING_DOWN: "escritura",
    TASK_TYPE_ENDING: "finales",
    TASK_TYPE_UNSCRAMBLE_MOVES: "unscramblemoves",
}


# Etiquetas de los iconos que pueden aparecer en el tablero, en el orden del menú de ayuda
def task_icon_labels():
    return (
        ("run", _("Game")),
        ("run2", _("Replay")),
        ("candado", _("Locked game")),
        ("doma", _("Becoming a knight tamer")),
        ("miniatura", _("Miniature")),
        ("coordenadas", _("Coordinates")),
        ("escritura", _("Writing down moves of a game")),
        ("finales", _("Endgame")),
        ("unscramblemoves", _("Unscramble the moves")),
        ("turnonlights", _("Turn on the lights")),
        ("certificado", _("End of level")),
    )


def help_rows(campaign) -> list[tuple[str | None, str]]:
    """Filas del menú de ayuda: (None, cabecera) y (icono, etiqueta con recuento)."""
    icons = WPathTo2000._active_task_icons(campaign)
    counts = Counter(icon_name for _cell_id, icon_name in icons)
    porc = int(100 * len(icons) / 62)
    rows: list[tuple[str | None, str]] = [(None, f"{_('Active elements')}: {len(icons)} ({porc}%)")]
    rows += [
        (icon_name, f"{counts[icon_name]} {_SP(label)}")
        for icon_name, label in task_icon_labels()
        if counts[icon_name]
    ]
    return rows


def _add_help_row(menu, font, icon_name: str, text: str, icon_px: int = 64):
    """Fila con icono grande; al pulsarla se cierra el menú (no hay acción asociada)."""
    action = QtWidgets.QWidgetAction(menu)
    row = QtWidgets.QWidget(menu)
    layout = QtWidgets.QHBoxLayout(row)
    layout.setContentsMargins(10, 4, 14, 4)
    layout.setSpacing(12)

    label_icon = QtWidgets.QLabel(row)
    pixmap = QTDialogs.fsvg2ico(Code.path_resource("IntFiles", "Routes", "PathTo2000", "svg", f"{icon_name}.svg"),
                                icon_px).pixmap(QtCore.QSize(icon_px, icon_px))
    label_icon.setPixmap(pixmap)
    label_icon.setFixedSize(icon_px, icon_px)

    label_text = QtWidgets.QLabel(text, row)
    label_text.setFont(font)

    layout.addWidget(label_icon)
    layout.addWidget(label_text)
    layout.addStretch()

    action.setDefaultWidget(row)
    action.triggered.connect(menu.close)
    action.key = None
    menu.addAction(action)


def _apply_level_theme(config_board, level: int):
    theme_path = Code.path_resource("IntFiles", "Routes", "PathTo2000", "backgrounds.ltheme3")
    themes = Util.restore_pickle(theme_path)
    theme_names = [f"Level {level}", "Level 1"]
    theme = next(
        (item for name in theme_names for item in themes or [] if item.get("NOMBRE") == name),
        None,
    )
    if theme is None:
        return  # sin temas de expedición disponibles: se queda con el tema del tablero ya configurado

    config_board.leeTema(theme["o_tema"])
    if "o_base" in theme:
        config_board.leeBase(theme["o_base"])


def _board_square_transparency(campaign):
    progress = campaign.solved_tasks_count() / BOARD_CELLS
    return round(5 + 95 * progress)
