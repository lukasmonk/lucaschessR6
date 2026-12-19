import time

from PySide6 import QtCore, QtGui, QtWidgets

import Code
from Code.Analysis import Analysis
from Code.Base import Game, Move, Position
from Code.Base.Constantes import MULTIPV_MAXIMIZE
from Code.Board import Board2
from Code.CalculatingPower import CalculatingPower
from Code.Engines import EngineManagerAnalysis
from Code.QT import Colocacion, Columnas, Controles, FormLayout, Grid, Iconos, LCDialog, QTDialogs, QTMessages, \
    ScreenUtils
from Code.SQL import UtilSQL
from Code.Z import Util


class EDCelda(Controles.ED):
    def focusOutEvent(self, event):
        self.parent.focusOut(self)
        Controles.ED.focusOutEvent(self, event)


class WEdMove(QtWidgets.QWidget):
    def __init__(self, owner, conj_piezas, si_blancas):
        QtWidgets.QWidget.__init__(self)

        self.owner = owner

        self.conj_piezas = conj_piezas

        self.filaPromocion = (7, 8) if si_blancas else (2, 1)

        self.menuPromocion = self.creaMenuPiezas("QRBN ", si_blancas)

        self.promocion = " "

        self.origen = (
            EDCelda(self, "")
            .caracteres(2)
            .controlrx("(|[a-h][1-8])")
            .relative_width(24)
            .align_center()
            .capture_changes(self.miraPromocion)
        )

        self.arrow = arrow = Controles.LB(self).put_image(Iconos.pmMover())

        self.destino = (
            EDCelda(self, "")
            .caracteres(2)
            .controlrx("(|[a-h][1-8])")
            .relative_width(24)
            .align_center()
            .capture_changes(self.miraPromocion)
        )

        self.pbPromocion = Controles.PB(self, "", self.pulsadoPromocion, plano=False).relative_width(24)

        ly = (
            Colocacion.H()
            .relleno()
            .control(self.origen)
            .espacio(2)
            .control(arrow)
            .espacio(2)
            .control(self.destino)
            .control(self.pbPromocion)
            .margen(0)
            .relleno()
        )
        self.setLayout(ly)

        self.miraPromocion()

    def focusOut(self, quien):
        self.owner.set_last_square(quien)

    def activate(self):
        self.setFocus()
        self.origen.setFocus()

    def activate_destino(self):
        self.setFocus()
        self.destino.setFocus()

    def resultado(self):
        from_sq = self.origen.texto()
        if len(from_sq) != 2:
            from_sq = ""

        to_sq = self.destino.texto()
        if len(to_sq) != 2:
            from_sq = ""

        return from_sq, to_sq, self.promocion.strip()

    def deshabilita(self):
        self.origen.set_disabled(True)
        self.destino.set_disabled(True)
        self.pbPromocion.setEnabled(False)
        if not self.origen.texto() or not self.destino.texto():
            self.origen.hide()
            self.destino.hide()
            self.pbPromocion.hide()
            self.arrow.hide()

    def miraPromocion(self):
        show = True
        ori, dest = self.filaPromocion
        txt_o = self.origen.texto()
        if len(txt_o) < 2 or int(txt_o[-1]) != ori:
            show = False
        if show:
            txt_d = self.destino.texto()
            if len(txt_d) < 2 or int(txt_d[-1]) != dest:
                show = False
        self.pbPromocion.setVisible(show)
        return show

    def pulsadoPromocion(self):
        if not self.miraPromocion():
            return
        resp = self.menuPromocion.exec(QtGui.QCursor.pos())
        if resp is not None:
            icono = self.conj_piezas.icono(resp.key) if resp.key else QtGui.QIcon()
            self.pbPromocion.set_icono(icono)
            self.promocion = resp.key

    def creaMenuPiezas(self, lista, is_white):
        menu = QtWidgets.QMenu(self)

        dic = {
            "K": _("King"),
            "Q": _("Queen"),
            "R": _("Rook"),
            "B": _("Bishop"),
            "N": _("Knight"),
            "P": _("Pawn"),
        }

        for pz in lista:
            if pz == " ":
                icono = QtGui.QIcon()
                txt = _("Remove")
            else:
                txt = dic[pz]
                if not is_white:
                    pz = pz.lower()
                icono = self.conj_piezas.icono(pz)

            accion = QtGui.QAction(icono, txt, menu)

            accion.key = pz.strip()
            menu.addAction(accion)

        return menu


class WBlqMove(QtWidgets.QWidget):
    def __init__(self, owner, conj_piezas, is_white, position):
        QtWidgets.QWidget.__init__(self)

        self.owner = owner
        self.wm = WEdMove(self, conj_piezas, is_white)
        self.ms = Controles.LB(self, "")
        self.an = Controles.PB(self, "?", self.analizarUno, plano=False).relative_width(18)
        self.cancelar = Controles.LB(self, "").put_image(Iconos.pmCancelarPeque())
        self.aceptar = Controles.LB(self, "").put_image(Iconos.pmAceptarPeque())
        ly = (
            Colocacion.H()
            .control(self.aceptar)
            .control(self.cancelar)
            .control(self.wm)
            .control(self.an)
            .control(self.ms)
            .relleno()
            .margen(0)
        )
        self.setLayout(ly)

        self.ms.hide()
        self.an.hide()
        self.aceptar.hide()
        self.cancelar.hide()

        self.position = position

    def set_last_square(self, quien):
        self.owner.set_last_square(quien)

    def activate(self):
        self.setFocus()
        self.wm.activate()

    def analizarUno(self):
        self.owner.analizar(self.position)

    def deshabilita(self):
        self.wm.deshabilita()
        self.an.hide()
        self.ms.hide()
        self.aceptar.hide()
        self.cancelar.hide()

    def resultado(self):
        return self.wm.resultado()

    def set_score(self, puntos):
        self.ms.set_text(f"{_('Score')}: {puntos}/100")
        self.ms.show()
        self.an.show()

    def ponError(self, mensaje):
        self.ms.set_text(mensaje)
        self.ms.show()

    def siCorrecto(self, correcto):
        if correcto:
            self.aceptar.show()
        else:
            self.cancelar.show()


class WCalculatingPowerBase(LCDialog.LCDialog):
    def __init__(self, procesador):

        LCDialog.LCDialog.__init__(
            self,
            procesador.main_window,
            _("Determine your calculating power"),
            Iconos.Potencia(),
            "potenciaBase",
        )

        self.procesador = procesador
        self.configuration = Code.configuration

        self.historico = CalculatingPower.PotenciaHistorico(self.configuration.paths.file_power())

        self.engine, self.seconds, self.min_min, self.min_max, self.fns = self.read_params()

        # Historico
        o_columns = Columnas.ListaColumnas()
        o_columns.nueva("REF", _("N."), 35, align_center=True)
        o_columns.nueva("FECHA", _("Date"), 120, align_center=True)
        o_columns.nueva("SCORE", _("Score"), 100, align_center=True)
        o_columns.nueva("ENGINE", _("Engine"), 120, align_center=True)
        o_columns.nueva("SEGUNDOS", _("Second(s)"), 80, align_center=True)
        o_columns.nueva("MIN_MIN", _("Observation time"), 100, align_center=True)
        o_columns.nueva("MIN_MAX", _("Total time"), 100, align_center=True)
        self.ghistorico = Grid.Grid(self, o_columns, complete_row_select=True, select_multiple=True)
        self.ghistorico.fix_min_width()

        # Tool bar
        li_acciones = (
            (_("Close"), Iconos.MainMenu(), self.finalize),
            None,
            (_("Start"), Iconos.Empezar(), self.empezar),
            (_("Remove"), Iconos.Borrar(), self.borrar),
            None,
            (_("Configuration"), Iconos.Opciones(), self.configurar),
            None,
            (_("Repeat"), Iconos.Pelicula_Repetir(), self.repetir),
            None,
        )
        self.tb = QTDialogs.LCTB(self, li_acciones)

        # Colocamos
        ly_tb = Colocacion.H().control(self.tb).margen(0)
        ly = Colocacion.V().otro(ly_tb).control(self.ghistorico).margen(3)

        self.setLayout(ly)

        self.register_grid(self.ghistorico)
        self.restore_video(with_tam=False)

        self.ghistorico.gotop()

    def grid_doubleclick_header(self, grid, obj_column):
        key = obj_column.key
        if key in ("FECHA", "SCORE", "REF"):
            self.historico.pon_orden(key)
            self.ghistorico.gotop()
            self.ghistorico.refresh()

    def grid_doble_click(self, _grid, row, _obj_column):
        if row >= 0:
            self.repeat_row(row)

    def repetir(self):
        row = self.ghistorico.recno()
        if row >= 0:
            self.repeat_row(row)

    def repeat_row(self, row):
        reg = self.historico[row]
        linea = reg.LINE
        if linea:
            w = WCalculatingPower(
                self,
                self.engine,
                self.seconds,
                self.min_min,
                self.min_max,
                linea=linea,
                ref=reg.REF,
            )
            w.exec()
            self.ghistorico.gotop()
            self.ghistorico.refresh()

    def read_params(self):
        param = UtilSQL.DictSQL(self.configuration.paths.file_power(), tabla="parametros")
        engine = param.get("ENGINE", "stockfish")
        seconds = param.get("SEGUNDOS", 5)
        min_min = param.get("MIN_MIN", 1)
        min_max = param.get("MIN_MAX", 5)
        fns = param.get("FNS", "")
        if not Util.exist_file(fns):
            fns = ""
        param.close()

        return engine, seconds, min_min, min_max, fns

    def grid_num_datos(self, grid):
        return len(self.historico)

    def grid_dato(self, grid, row, obj_column):
        col = obj_column.key
        reg = self.historico[row]
        if col == "FECHA":
            return Util.local_date_time(reg.FECHA)
        elif col == "SCORE":
            return str(reg.SCORE)
        elif col == "ENGINE":
            return reg.ENGINE
        elif col == "SEGUNDOS":
            return str(reg.SEGUNDOS)
        elif col == "MIN_MIN":
            return str(reg.MIN_MIN)
        elif col == "MIN_MAX":
            return str(reg.MIN_MAX)
        elif col == "REF":
            return str(reg.REF)

    def finalize(self):
        self.save_video()
        self.historico.close()
        self.reject()

    def borrar(self):
        li = self.ghistorico.list_selected_recnos()
        if len(li) > 0:
            if QTMessages.pregunta(self, _("Do you want to delete all selected records?")):
                self.historico.borrar_lista(li)
        self.ghistorico.gotop()
        self.ghistorico.refresh()

    def configurar(self):
        # Datos
        li_gen: list = [(None, None)]

        # # Motor
        mt = self.configuration.tutor_default if self.engine is None else self.engine

        li_combo = [mt]
        for name, key in self.configuration.engines.list_name_alias_multipv10():
            li_combo.append((key, name))

        li_gen.append((f"{_('Engine')}:", li_combo))

        # # Segundos a pensar el tutor
        config = FormLayout.Spinbox(_("Duration of engine analysis (secs)"), 1, 99, 50)
        li_gen.append((config, self.seconds))

        # Minutos
        config = FormLayout.Spinbox(_("Observation time in minutes"), 0, 99, 50)
        li_gen.append((config, self.min_min))

        config = FormLayout.Spinbox(_("Total time (observation + resolution) in minutes"), 0, 99, 50)
        li_gen.append((config, self.min_max))

        # Fichero
        config = FormLayout.Fichero(_("File"), f"{_('List of FENs')} (*.fns);",
                                    False,
                                    minimum_width=280,
                                    )
        li_gen.append((config, self.fns))

        # Editamos
        resultado = FormLayout.fedit(li_gen, title=_("Configuration"), parent=self, icon=Iconos.Opciones())
        if resultado:
            accion, li_resp = resultado
            self.engine = li_resp[0]
            self.seconds = li_resp[1]
            self.min_min = li_resp[2]
            self.min_max = li_resp[3]
            self.fns = li_resp[4]

            param = UtilSQL.DictSQL(self.configuration.paths.file_power(), tabla="parametros")
            param["ENGINE"] = self.engine
            param["SEGUNDOS"] = self.seconds
            param["MIN_MIN"] = self.min_min
            param["MIN_MAX"] = self.min_max
            param["FNS"] = self.fns
            param.close()

    def empezar(self):
        w = WCalculatingPower(self, self.engine, self.seconds, self.min_min, self.min_max, self.fns)
        w.exec()
        self.ghistorico.gotop()
        self.ghistorico.refresh()


class WCalculatingPower(LCDialog.LCDialog):
    manager_analysis: EngineManagerAnalysis.EngineManagerAnalysis

    def __init__(self, owner, name_engine, seconds, min_min, min_max,
                 fns=None, linea=None, ref=None):

        super().__init__(owner, _("Determine your calculating power"), Iconos.Potencia(), "potencia")

        self.game, self.dicPGN, info, self.jugadaInicial, self.linea = (
            CalculatingPower.lee_1_linea_mfn(linea) if linea else CalculatingPower.lee_linea_mfn(fns)
        )
        if self.jugadaInicial >= 0:
            self.fen = self.game.move(self.jugadaInicial).position.fen()
        else:
            self.fen = self.game.first_position.fen()
        self.ref = ref

        self.historico = owner.historico
        self.procesador = owner.procesador
        self.configuration = Code.configuration

        name_engine = name_engine.removeprefix("*")
        engine = self.configuration.engines.search_tutor(name_engine)
        self.manager_analysis = self.procesador.create_manager_analyzer_var(
            engine, seconds * 1000, 0, 0, MULTIPV_MAXIMIZE
        )

        # Board
        config_board = self.configuration.config_board("POTENCIA", 48)

        self.min_min = min_min
        self.min_max = min_max

        if self.jugadaInicial >= 0:
            cp = self.game.move(self.jugadaInicial).position
        else:
            cp = Position.Position()
            cp.read_fen(self.fen)

        self.board = Board2.BoardEstatico(self, config_board)
        self.board.draw_window()
        self.board.set_side_bottom(cp.is_white)
        self.board.set_position(cp)

        # Rotulo informacion
        self.lbInformacion = self.creaLBInformacion(info, cp)

        # Consultar la game
        self.btConsultar = Controles.PB(self, _("Show game"), self.consultar, plano=False)

        # Rotulo vtime
        self.lbTiempo = Controles.LB(self, "").align_center()

        self.liwm = []
        conj_piezas = self.board.pieces
        is_white = cp.is_white
        for i in range(12):
            wm = WBlqMove(self, conj_piezas, is_white, i)
            self.liwm.append(wm)
            is_white = not is_white

        # Tool bar
        li_acciones = (
            (_("Close"), Iconos.MainMenu(), self.finalize),
            (_("Cancel"), Iconos.Cancelar(), self.cancelar),
            (_("Verify"), Iconos.Check(), self.comprobar),
        )
        self.tb = QTDialogs.LCTB(self, li_acciones)

        # Layout
        ly_info = Colocacion.H().control(self.lbInformacion).control(self.btConsultar)
        ly_t = Colocacion.V().relleno().control(self.board).otro(ly_info).controlc(self.lbTiempo).relleno()

        ly_v = Colocacion.V()
        for wm in self.liwm:
            ly_v.control(wm)
        ly_v.relleno()
        f = Controles.FontType(puntos=10, peso=75)
        self.gbMovs = Controles.GB(self, _("Next moves"), ly_v).set_font(f)

        ly_tv = Colocacion.H().otro(ly_t).control(self.gbMovs).relleno()

        ly = Colocacion.V().control(self.tb).otro(ly_tv).relleno()

        self.setLayout(ly)

        self.restore_video()
        self.show()
        ScreenUtils.shrink(self)

        li_tb = [self.cancelar]

        # Tiempo
        self.timer = None
        if min_min or min_max:
            self.time_base = time.monotonic()
            if min_min:
                self.gbMovs.hide()
                self.start_clock(self.pensandoHastaMin)
            else:
                li_tb.insert(0, self.comprobar)
                self.start_clock(self.pensandoHastaMax)

        self.pon_toolbar(li_tb)

        self.liwm[0].activate()

        self.btConsultar.hide()

        self.last_square = None

    def consultar(self):
        self.procesador.manager_game(self, self.game, False, True, self.board)

    def pulsada_celda(self, celda):
        if self.last_square:
            self.last_square.set_text(celda)

            ucld = self.last_square
            for num, blq in enumerate(self.liwm):
                wm = blq.wm
                if wm.origen == ucld:
                    wm.miraPromocion()
                    wm.activate_destino()
                    self.last_square = wm.destino
                    return
                elif wm.destino == ucld:
                    wm.miraPromocion()
                    if num < (len(self.liwm) - 1):
                        x = num + 1
                    else:
                        x = 0
                    blq = self.liwm[x]
                    wm = blq.wm
                    wm.activate()
                    self.last_square = wm.origen
                    return

    def set_last_square(self, wmcelda):
        self.last_square = wmcelda

    def pensandoHastaMin(self):
        dif = self.min_min * 60 - int(time.monotonic() - self.time_base)
        if dif <= 0:
            self.pon_toolbar([self.comprobar, self.cancelar])
            self.stop_clock()
            if self.min_max:
                self.gbMovs.show()
                self.liwm[0].activate()
                self.time_base = time.monotonic()
                self.start_clock(self.pensandoHastaMax)
        else:
            self.lbTiempo.set_text(
                _X(
                    _("%1 seconds remain to think moves before you can indicate them"),
                    str(dif),
                )
            )

    def pensandoHastaMax(self):
        dif = (self.min_max - self.min_min) * 60 - int(time.monotonic() - self.time_base)
        if dif <= 0:
            self.stop_clock()
            self.comprobar()
        else:
            self.lbTiempo.set_text(_X(_("%1 seconds remain to indicate moves"), str(dif)))

    def start_clock(self, enlace, transicion=1000):
        if self.timer is not None:
            self.timer.stop()

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(enlace)
        self.timer.start(transicion)

    def stop_clock(self):
        self.lbTiempo.set_text("")
        if self.timer is not None:
            self.timer.stop()
            del self.timer
            self.timer = None

    def closeEvent(self, event):
        self.stop_clock()
        self.save_video()
        event.accept()

    def finalize(self):
        self.stop_clock()
        self.save_video()
        self.reject()

    def cancelar(self):
        self.finalize()

    def comprobar(self):
        self.stop_clock()
        self.pon_toolbar([self.cancelar])
        for wm in self.liwm:
            wm.deshabilita()

        with QTMessages.analizando(self):
            self.li_analysis = []
            cp = Position.Position()
            cp.read_fen(self.fen)
            si_error = False
            total_puntos = 0
            factor = 1
            previo = 100
            for wm in self.liwm:
                from_sq, to_sq, promotion = wm.resultado()
                if from_sq:
                    cp_nue = cp.copia()
                    ok, mensaje = cp_nue.play(from_sq, to_sq, promotion)
                    wm.siCorrecto(ok)
                    if not ok:
                        wm.ponError(_("Invalid move"))
                        si_error = True
                        break
                    game = Game.Game(first_position=cp)
                    move = Move.Move(game, cp, cp_nue, from_sq, to_sq, promotion)
                    game.add_move(move)
                    mrm, pos = self.manager_analysis.analyze_move(game, 0, None)
                    move.analysis = mrm, pos

                    self.li_analysis.append(move)

                    rm = mrm.li_rm[pos]
                    rj = mrm.li_rm[0]
                    dif = rj.centipawns_abs() - rm.centipawns_abs()
                    if dif >= 100:
                        puntos = 0
                    else:
                        puntos = 100 - dif
                    wm.set_score(puntos)
                    cp = cp_nue
                    total_puntos += int(puntos * factor * previo / 100)
                    previo = puntos * previo / 100
                    factor *= 2
                else:
                    break

        self.btConsultar.show()

        if not si_error:
            self.lbTiempo.set_text(f"<h2>{_('Result')}: {total_puntos} {_('pts')}</h2>")

            self.historico.append(
                Util.today(),
                total_puntos,
                self.manager_analysis.engine.key,
                int(self.manager_analysis.run_engine_params.fixed_ms / 1000),
                self.min_min,
                self.min_max,
                self.linea,
                self.ref,
            )

        self.pon_toolbar([self.finalize])

    def pon_toolbar(self, li_acciones):
        self.tb.clear()
        for k in li_acciones:
            self.tb.dic_toolbar[k].setVisible(True)
            self.tb.dic_toolbar[k].setEnabled(True)
            self.tb.addAction(self.tb.dic_toolbar[k])

        self.tb.li_acciones = li_acciones
        self.tb.update()

    def creaLBInformacion(self, info, cp):
        color, color_r = _("White"), _("Black")
        c_k, c_q, c_kr, c_qr = "K", "Q", "k", "q"

        mens = ""

        if cp.castles:

            def menr(ck, cq):
                xenr = ""
                if ck in cp.castles:
                    xenr += "O-O"
                if cq in cp.castles:
                    if xenr:
                        xenr += "  +  "
                    xenr += "O-O-O"
                return xenr

            enr = menr(c_k, c_q)
            if enr:
                mens += f"  {color} : {enr}"
            enr = menr(c_kr, c_qr)
            if enr:
                mens += f" {color_r} : {enr}"
        if cp.en_passant != "-":
            mens += f"     {_('En passant')} : {cp.en_passant}"

        if mens:
            mens = f"<b>{mens}</b><br>"
        mens += info

        mens = f"<center>{mens}</center>"

        lb = Controles.LB(self, mens)
        lb.set_wrap()
        return lb

    def analizar(self, position):

        move = self.li_analysis[position]
        is_white = move.position_before.is_white
        Analysis.show_analysis(
            self.manager_analysis,
            move,
            is_white,
            1,
            main_window=self,
            must_save=False,
        )


def launch_calculating_power(procesador):
    w = WCalculatingPowerBase(procesador)
    w.exec()
