"""
Replay guiada por el tablero fisico (eboard).

Para cada jugada se escribe en el tablero fisico la posicion resultante (igual que
cuando mueve un motor en una partida normal) y se espera: los reportes estables del
driver llegan desde el hilo del tablero, asi que un QTimer en el hilo Qt (POLL_MS)
los compara con la posicion jugada; al coincidir, se lanza la siguiente jugada.
"""

from PySide6 import QtCore

import Code
from Code.Base.Constantes import TB_CLOSE, TB_CONFIG
from Code.QT import QTDialogs, Iconos


class ReplayEboard:
    KEY_CONFIG = "REPLAY_EBOARD"
    POLL_MS = 40  # puente entre el hilo del driver (tablero) y el hilo de Qt
    beep_comment: bool
    beep_nags: bool
    beep_themes: bool

    def __init__(self, manager):
        self.manager = manager
        self.board = manager.board
        self.main_window = manager.main_window
        self.li_moves = manager.game.li_moves
        self.starts_with_black = manager.game.starts_with_black
        self.runSound = manager.runSound
        # self._debug = True

        self._terminado = False
        self.num = -1
        self._reporte = ""
        self._escribiendo = False

        # estado previo, para restaurarlo al terminar
        self._toolbar = self.main_window.get_toolbar()
        self._run_action = manager.run_action
        self._dispatcher = self.board.dispatcher
        self._takeback = self.board.allow_takeback
        self._allow_eboard = self.board.allow_eboard

        # enganches: jugadas de raton/teclado quedan neutralizadas mientras dura
        # la replay (board.dispatcher); las posiciones del tablero fisico llegan
        # a stable_board
        manager.run_action = self._accion_de_barra
        self.board.dispatcher = self.player_has_moved
        self.board.allow_takeback = lambda: False
        self.board.allow_eboard = True
        self.board.set_dispatch_stableboard(self.stable_board)
        self.main_window.pon_toolbar([TB_CLOSE, TB_CONFIG])

        self._timer = QtCore.QTimer()
        self._timer.setInterval(self.POLL_MS)
        self._timer.timeout.connect(self._comprueba)
        self._timer.start()

        self._read_config()

        # self._trace(f"INICIO jugadas={len(self.li_moves)}")
        self.run()

    # ------------------------------------------------------------------ config
    def _read_config(self):
        beep = Code.configuration.x_sound_beep
        dic = Code.configuration.read_variables(self.KEY_CONFIG)
        self.beep_comment = dic.get("BEEP_COMMENT", beep)
        self.beep_nags = dic.get("BEEP_NAGS", beep)
        self.beep_themes = dic.get("BEEP_THEMES", beep)

    def _write_config(self):
        dic = Code.configuration.read_variables(self.KEY_CONFIG)
        dic["BEEP_COMMENT"] = self.beep_comment
        dic["BEEP_NAGS"] = self.beep_nags
        dic["BEEP_THEMES"] = self.beep_themes
        Code.configuration.write_variables(self.KEY_CONFIG, dic)

    def _edit_config(self):
        menu = QTDialogs.LCMenu(self.main_window)
        submenu = menu.submenu(_("Sound a beep"), Iconos.SoundTool())

        def icono(option):
            return Iconos.Checked() if option else Iconos.Unchecked()

        submenu.opcion("comment", _("Comment"), icono(self.beep_comment))
        submenu.opcion("nag", _("NAG"), icono(self.beep_nags))
        submenu.opcion("theme", _("Theme"), icono(self.beep_themes))

        resp = menu.lanza()
        if resp:
            if resp == "comment":
                self.beep_comment = not self.beep_comment
            elif resp == "nag":
                self.beep_nags = not self.beep_nags
            elif resp == "theme":
                self.beep_themes = not self.beep_themes
            self._write_config()

    # def _trace(self, cad):
    #     if self._debug:
    #         prln(f"REPLAYEBOARD {cad}")

    # ------------------------------------------------------------------ driver
    def stable_board(self, fen):
        # El driver reporta desde su hilo solo la colocacion (sin espacios);
        # Eboard.write_position reenvia sin embargo la escritura propia con el
        # FEN completo: esos ecos se ignoran, si no la replay avanzaria sola
        if self._escribiendo or " " in fen:
            return 1
        self._reporte = fen
        return 1

    @staticmethod
    def player_has_moved(_from_sq, _to_sq, _promotion=""):
        # self._trace(f"IGNORADA jugada {from_sq}{to_sq}")
        return False

    # ------------------------------------------------------------------ avance
    def run(self):
        if not self.li_moves:
            self.finalize()
            return
        self.manager.goto_firstposition()
        self._muestra_siguiente()

    def _muestra_siguiente(self):
        self.num += 1
        self._reporte = ""
        if self.num >= len(self.li_moves):
            self.finalize()
            return

        move = self.li_moves[self.num]
        # self._trace(f"MOSTRAR {self.num} {move.from_sq}{move.to_sq}")
        self._escribiendo = True
        try:
            self.board.set_position(move.position)
        finally:
            self._escribiendo = False

        num = self.num + 1 if self.starts_with_black else self.num
        self.main_window.place_on_pgn_table(int(num / 2), move.position_before.is_white)
        self.main_window.base.pgn_refresh()

        if (self.beep_comment and move.comment
                or self.beep_nags and move.has_nags()
                or self.beep_themes and move.has_themes()):
            self.runSound.play_beep()

    def _comprueba(self):
        if self._terminado:
            return
        if self._reporte and self._reporte == self.board.last_position.fen().split()[0]:
            # self._trace(f"ACEPTADA {self.num}")
            self._muestra_siguiente()

    # ------------------------------------------------------------------ barra
    def _accion_de_barra(self, key):
        if key == TB_CLOSE:
            self.finalize()
        elif key == TB_CONFIG:
            self._edit_config()
        else:
            self._run_action(key)

    # ------------------------------------------------------------------ salida
    def finalize(self):
        if self._terminado:
            return
        self._terminado = True
        # self._trace("FIN")

        self._timer.stop()
        self.board.set_dispatch_stableboard(None)
        self.board.dispatcher = self._dispatcher
        self.board.allow_takeback = self._takeback
        self.board.allow_eboard = self._allow_eboard
        self.manager.run_action = self._run_action
        self.main_window.pon_toolbar(self._toolbar)
        self.manager.xpelicula = None
        self.runSound.reset()
