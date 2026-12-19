import ast
import time

from PySide6 import QtGui

import Code
from Code.QT import (
    Colocacion,
    Columnas,
    Controles,
    Delegados,
    Grid,
    Iconos,
    LCDialog,
    QTDialogs,
    QTMessages,
    ScreenUtils,
)
from Code.TrainPositions import TrainPositions
from Code.TurnOnLights import TurnOnLights


class WTurnOnLights(LCDialog.LCDialog):
    num_theme: int
    num_block: int

    def __init__(self, procesador, name, title, icono, folder, li_tam_blocks, one_line, tol=None):
        self.one_line = one_line and tol is None
        if tol is not None:
            self.tol = tol
        elif one_line:
            self.tol = TurnOnLights.read_oneline_tol()
        else:
            self.tol = TurnOnLights.read_tol(name, title, folder, li_tam_blocks)
        self.reinit = False

        titulo = f"{_('Turn on the lights')}: {title}"
        if self.tol.is_calculation_mode():
            tipo = _("Calculation mode")
            background = "#88AA3A"
        else:
            tipo = _("Memory mode")
            background = "#BDDBE8"

        self.procesador = procesador
        extparam = "tol%s-%d" % (name, self.tol.work_level)

        LCDialog.LCDialog.__init__(self, procesador.main_window, titulo, icono, extparam)

        self.colorTheme = ScreenUtils.qt_color("#F0F0F0")

        lb = Controles.LB(self, tipo)
        lb.set_background(background).align_center().set_font_type(puntos=14)

        # Toolbar
        tb = QTDialogs.LCTB(self)
        tb.new(_("Close"), Iconos.MainMenu(), self.finalize)
        anterior, siguiente, terminado = self.tol.prev_next()
        if anterior:
            tb.new(_("Previous"), Iconos.Anterior(), self.goto_previous)
        if siguiente:
            tb.new(_("Next"), Iconos.Siguiente(), self.goto_next)
        tb.new(_("Config"), Iconos.Configurar(), self.config)
        tb.new(_("Information"), Iconos.Informacion(), self.colors)
        if terminado:
            tb.new(_("Rebuild"), Iconos.Reindexar(), self.rebuild)

        # Lista
        o_columns = Columnas.ListaColumnas()
        work_level = self.tol.work_level + 1
        o_columns.nueva("THEME", _("Level %d/%d") % (work_level, self.tol.num_levels), 175)

        edicion_iconos = Delegados.PmIconosColor()
        self.dict_icons = {}
        for k, pm in edicion_iconos.dicpmIconos.items():
            self.dict_icons[k] = QtGui.QIcon(pm)

        for x in range(self.tol.num_blocks):
            o_columns.nueva(
                "BLOCK%d" % x,
                "%d" % (x + 1,),
                42,
                align_center=True,
                edicion=edicion_iconos,
            )

        self.grid = grid = Grid.Grid(self, o_columns, heigh_row=42, background="white")
        self.grid.setAlternatingRowColors(False)
        self.grid.font_type(puntos=10, peso=500)
        n_ancho_pgn = self.grid.width_columns_displayables() + 20
        self.grid.setMinimumWidth(n_ancho_pgn)
        self.register_grid(grid)

        # Colocamos ---------------------------------------------------------------
        ly = Colocacion.V().control(lb).control(tb).control(self.grid)

        self.setLayout(ly)

        alto = self.tol.num_themes * 42 + 146
        self.restore_video(with_tam=True, default_height=alto, default_width=max(n_ancho_pgn, 480))

    def finalize(self):
        self.save_video()
        self.reject()

    def grid_num_datos(self, _grid):
        return self.tol.num_themes

    def grid_dato(self, _grid, row, obj_column):
        col = obj_column.key
        if col == "THEME":
            return f"  {self.tol.nom_theme(row)}"
        elif col.startswith("BLOCK"):
            block = int(col[5:])
            return self.tol.val_block(row, block)
        return None

    def grid_color_fondo(self, _grid, _row, obj_column):
        col = obj_column.key
        if col == "THEME":
            return self.colorTheme
        return None

    def grid_doble_click(self, _grid, row, obj_column):
        col = obj_column.key
        if col.startswith("BLOCK"):
            block = int(col[5:])
            self.num_theme = row
            self.num_block = block
            self.save_video()
            self.accept()

    def grid_right_button(self, _grid, row, obj_column, _modificadores):
        col = obj_column.key
        num_theme = row
        if col.startswith("BLOCK"):
            num_block = int(col[5:])
            self.right_button_block(num_theme, num_block)
        else:
            self.right_button_theme(num_theme)

    def right_button_theme(self, num_theme):
        tt = 0
        te = 0
        ta = 0
        nm = 0
        lt = 0
        for num_block in range(self.tol.num_blocks):
            block = self.tol.get_block(num_theme, num_block)
            litimes = block.times
            if not litimes and not block.reinits:
                continue
            lt += len(litimes)
            nm += block.num_movements()
            if litimes:
                for segs, fecha, time_used, errores, hints in litimes:
                    tt += time_used
                    te += errores
                    ta += hints
            if block.reinits:
                for segs, fecha, errores, hints in block.reinits:
                    tt += segs
                    te += errores
                    ta += hints
        menu = QTDialogs.LCMenu(self)
        menu.set_font_type(name=Code.font_mono, puntos=10)

        menu.separador()
        menu.opcion(None, "%16s %6d" % (_("Errors"), te))
        menu.separador()
        menu.opcion(None, "%16s %6d" % (_("Hints"), ta))
        menu.separador()
        menu.opcion(
            None,
            "%16s %15.02f  %s" % (_("Total time"), tt, time.strftime("%H:%M:%S", time.gmtime(tt))),
        )
        menu.lanza()

    def right_button_block(self, num_theme, num_block):
        block = self.tol.get_block(num_theme, num_block)
        litimes = block.times
        nmoves = block.num_movements()
        if not litimes and not block.reinits:
            return
        menu = QTDialogs.LCMenu(self)
        menu.set_font_type(name=Code.font_mono, puntos=10)
        tt = 0
        te = 0
        ta = 0
        mixed_results = False
        for dato in litimes:
            segs, fecha, time_used, errores, hints = dato
            txt, ico = TurnOnLights.qualification(segs, self.tol.is_calculation_mode())
            menu.opcion(
                None,
                "%d-%02d-%02d %02d:%02d %6.02f  %6.02f  %s"
                % (
                    fecha.year,
                    fecha.month,
                    fecha.day,
                    fecha.hour,
                    fecha.minute,
                    segs,
                    time_used,
                    txt,
                ),
                self.dict_icons[ico],
            )
            tt += time_used
            te += errores
            ta += hints

        if litimes:
            menu.separador()
            menu.opcion(None, "%16s %6.02f" % (_("Average"), tt / (nmoves * len(litimes))))
            menu.separador()
        plant = "%16s %15.02f  %s"
        if block.reinits:
            tr = 0.0
            for dato in block.reinits:
                segs, fecha, errores, hints = dato
                tr += segs
                tt += segs
                te += errores
                ta += hints
            menu.separador()
            menu.opcion(
                None,
                plant % (_("Restarts"), tr, time.strftime("%H:%M:%S", time.gmtime(tr))),
            )
        if not mixed_results:
            menu.separador()
            menu.opcion(None, "%16s %6d" % (_("Errors"), te))
            menu.separador()
            menu.opcion(None, "%16s %6d" % (_("Hints"), ta))
        menu.separador()
        menu.opcion(
            None,
            plant % (_("Total time"), tt, time.strftime("%H:%M:%S", time.gmtime(tt))),
        )

        menu.lanza()

    def goto_previous(self):
        self.tol.work_level -= 1
        TurnOnLights.write_tol(self.tol)
        self.reinit = True
        self.save_video()
        self.accept()

    def goto_next(self):
        self.tol.work_level += 1
        TurnOnLights.write_tol(self.tol)
        self.reinit = True
        self.save_video()
        self.accept()

    def config(self):
        menu = QTDialogs.LCMenu(self)
        if self.one_line:
            menu.opcion(
                "change",
                _("Change options and create new training"),
                Iconos.TOLchange(),
            )
            menu.separador()
        smenu = menu.submenu(_("What to do after solving"), Iconos.Tacticas())
        go_fast = self.tol.go_fast
        dico = {True: Iconos.Aceptar(), False: Iconos.PuntoAmarillo()}
        smenu.opcion("t_False", _("Stop"), dico[go_fast is False])
        smenu.opcion("t_True", _("Jump to the next"), dico[go_fast is True])
        smenu.opcion("t_None", _("Jump to the next from level 2"), dico[go_fast is None])
        menu.separador()
        menu.opcion("remove", _("Remove all results of all levels"), Iconos.Cancelar())

        resp = menu.lanza()
        if resp:
            if resp.startswith("t_"):
                self.tol.go_fast = ast.literal_eval(resp[2:])
                TurnOnLights.write_tol(self.tol)
            elif resp == "remove":
                self.rebuild()
            elif resp == "change":
                self.cambiar_one_line()

    def rebuild(self):
        if not QTMessages.pregunta(
            self,
            _("Are you sure you want to delete all results of all levels and start again from scratch?"),
        ):
            return
        if self.one_line:
            self.tol.new()
        else:
            TurnOnLights.remove_tol(self.tol)
        self.reinit = True
        self.save_video()
        self.accept()

    def cambiar_one_line(self):
        resp = config_oneline_tol(self, self.procesador)
        if resp:
            self.reinit = True
            self.save_video()
            self.accept()

    def colors(self):
        menu = QTDialogs.LCMenu(self)
        num, ultimo = TurnOnLights.num_color_minimum(self.tol)
        snum = str(num)
        think_mode = self.tol.is_calculation_mode()
        for txt, key, secs, secsThink in TurnOnLights.QUALIFICATIONS:
            label = f'{_F(txt)} < {(secsThink if think_mode else secs):0.2f}"'
            if key == snum and not ultimo:
                label += f" = {_('Minimum to access next level')}"
            menu.opcion(None, label, self.dict_icons[key])
            menu.separador()
        menu.lanza()


def window_turn_on_lights(procesador, name, title, icono, folder, li_tam_blocks, one_line, tol=None):
    while True:
        w = WTurnOnLights(procesador, name, title, icono, folder, li_tam_blocks, one_line, tol=tol)
        if w.exec():
            if not w.reinit:
                return w.num_theme, w.num_block, w.tol
        else:
            break
    return None


class WConfigOneLineTOL(LCDialog.LCDialog):
    def __init__(self, owner, procesador):

        title = _("In one line")
        titulo = f"{_('Turn on the lights')}: {title}"
        extparam = "tolconfoneline"
        icono = Iconos.TOLchange()
        LCDialog.LCDialog.__init__(self, owner, titulo, icono, extparam)

        self.tol = TurnOnLights.read_oneline_tol()
        self.procesador = procesador

        lb_num_pos = Controles.LB2P(self, _("Number of positions"))
        li_blocks = [(str(x), x) for x in range(6, 60, 6)]
        self.cbNumPos = Controles.CB(self, li_blocks, self.tol.num_pos)

        lbtipo = Controles.LB2P(self, _("Mode"))
        li_tipos = [(_("Calculation mode"), True), (_("Memory mode"), False)]
        self.cbTipo = Controles.CB(self, li_tipos, self.tol.calculation_mode)

        lbfile = Controles.LB2P(self, _("File"))
        self.pbfile = Controles.PB(self, Code.relative_root(self.tol.fns), self.newfile, plano=False)
        lyfile = Colocacion.H().control(self.pbfile).relleno(1)

        self.chbauto = Controles.CHB(self, _("Redo each day automatically"), self.tol.auto_day)

        tb = QTDialogs.LCTB(self)
        tb.new(_("Accept"), Iconos.Aceptar(), self.aceptar)
        tb.new(_("Cancel"), Iconos.Cancelar(), self.cancelar)

        # Colocamos ---------------------------------------------------------------
        ly = Colocacion.G()
        ly.controld(lb_num_pos, 1, 0).control(self.cbNumPos, 1, 1)
        ly.controld(lbtipo, 2, 0).control(self.cbTipo, 2, 1)
        ly.controld(lbfile, 3, 0).otro(lyfile, 3, 1)
        ly.control(self.chbauto, 4, 0, 1, 2)

        layout = Colocacion.V().control(tb).espacio(10).otro(ly)

        self.setLayout(layout)

        self.restore_video(with_tam=False)

    def aceptar(self):
        num_positions = self.calc_lines_fns(self.tol.fns)
        if num_positions < self.cbNumPos.valor():
            QTMessages.message_error(
                self,
                _("This file has %d solved positions").replace("%d", str(num_positions)),
            )
            return
        self.tol.set_num_pos(self.cbNumPos.valor())
        self.tol.calculation_mode = self.cbTipo.valor()
        self.tol.auto_day = self.chbauto.valor()
        self.tol.new()
        self.save_video()
        self.accept()

    def cancelar(self):
        self.save_video()
        self.reject()

    @staticmethod
    def calc_lines_fns(fns):
        nl = 0
        with open(fns, "rt", encoding="utf-8", errors="ignore") as f:
            for linea in f:
                li = linea.split("|")
                if len(li) >= 3:
                    nl += 1
        return nl

    def newfile(self):
        fns = TrainPositions.select_one_fns(self)
        if fns:
            num_positions = self.calc_lines_fns(fns)
            if num_positions < self.cbNumPos.valor():
                QTMessages.message_error(
                    self,
                    _("This file has %d solved positions").replace("%d", str(num_positions)),
                )
                return
            self.tol.fns = fns
            self.pbfile.setText(Code.relative_root(fns))


def config_oneline_tol(owner, procesador):
    w = WConfigOneLineTOL(owner, procesador)
    return w.exec()
