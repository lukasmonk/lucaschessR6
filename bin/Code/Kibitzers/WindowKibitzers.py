from PySide6 import QtCore, QtGui, QtWidgets

import Code
from Code.Base.Constantes import (
    KIB_CANDIDATES,
    KIB_DATABASES,
    KIB_DB_SUMMARY,
    KIB_GAVIOTA,
    KIB_INDEXES,
    KIB_POLYGLOT,
)
from Code.Books import Books, WBooks
from Code.Engines import Priorities
from Code.Kibitzers import Kibitzers
from Code.QT import (
    Colocacion,
    Columnas,
    Controles,
    Delegados,
    FormLayout,
    Grid,
    Iconos,
    LCDialog,
    QTDialogs,
    QTMessages,
)

KIB_BEFORE_MOVE, KIB_AFTER_MOVE = True, False


class WKibitzers(LCDialog.LCDialog):
    me_control: str
    me_key: str

    def __init__(self, w_parent, kibitzers_manager):
        titulo = _("Kibitzers")
        icono = Iconos.Kibitzer()
        extparam = "kibitzer"
        LCDialog.LCDialog.__init__(self, w_parent, titulo, icono, extparam)

        self.kibitzers_manager = kibitzers_manager
        self.configuration = kibitzers_manager.configuration
        self.procesador = kibitzers_manager.procesador

        self.tipos = Kibitzers.Tipos()

        self.kibitzers = Kibitzers.Kibitzers()
        self.liKibActual = []

        self.grid_kibitzers = None

        li_acciones = (
            (_("Close"), Iconos.MainMenu(), self.finalize),
            None,
            (_("New"), Iconos.Nuevo(), self.nuevo),
            None,
            (_("Remove"), Iconos.Borrar(), self.remove),
            None,
            (_("Copy"), Iconos.Copiar(), self.copy),
            None,
            (_("Up"), Iconos.Arriba(), self.up),
            None,
            (_("Down"), Iconos.Abajo(), self.down),
            None,
            (_("Engines configuration"), Iconos.ConfEngines(), self.ext_engines),
            None,
        )
        tb = QTDialogs.LCTB(self, li_acciones)

        self.splitter = QtWidgets.QSplitter(self)
        self.register_splitter(self.splitter, "kibitzers")

        o_columns = Columnas.ListaColumnas()
        o_columns.nueva(
            "TYPE",
            "",
            30,
            align_center=True,
            edicion=Delegados.PmIconosBMT(self, dict_icons=self.tipos.dict_delegado()),
        )
        o_columns.nueva("NOMBRE", _("Kibitzer"), 209)
        self.grid_kibitzers = Grid.GridDragDrop(
            self, o_columns, complete_row_select=True, select_multiple=True, xid="kib"
        )
        self.grid_kibitzers.setAlternatingRowColors(False)

        p = self.grid_kibitzers.palette()
        p.setColor(
            QtGui.QPalette.ColorGroup.Active,
            QtGui.QPalette.ColorRole.Highlight,
            QtCore.Qt.GlobalColor.darkCyan,
        )
        p.setColor(
            QtGui.QPalette.ColorGroup.Inactive,
            QtGui.QPalette.ColorRole.Highlight,
            QtCore.Qt.GlobalColor.cyan,
        )
        self.grid_kibitzers.setPalette(p)

        self.register_grid(self.grid_kibitzers)

        w = QtWidgets.QWidget()
        ly = Colocacion.V().control(self.grid_kibitzers).margen(0)
        w.setLayout(ly)
        self.splitter.addWidget(w)

        o_columns = Columnas.ListaColumnas()
        o_columns.nueva("CAMPO", _("Label"), 152, align_right=True)
        o_columns.nueva("VALOR", _("Value"), 390, edicion=Delegados.MultiEditor(self))
        self.grid_values = Grid.Grid(self, o_columns, complete_row_select=False, xid="val", is_editable=True)
        # self.grid_values.font_type(puntos=self.configuration.x_pgn_fontpoints)
        self.register_grid(self.grid_values)

        w = QtWidgets.QWidget()
        ly = Colocacion.V().control(self.grid_values).margen(0)
        w.setLayout(ly)
        self.splitter.addWidget(w)

        self.splitter.setSizes([259, 562])  # por defecto

        ly = Colocacion.V().control(tb).control(self.splitter)
        self.setLayout(ly)

        self.restore_video(default_width=849, default_height=400)

        self.grid_kibitzers.gotop()

    def me_set_editor(self, parent):
        recno = self.grid_values.recno()
        key = self.liKibActual[recno][2]
        nk = self.krecno()
        kibitzer = self.kibitzers.kibitzer(nk)
        valor = control = lista = minimo = maximo = None
        if key is None:
            return None
        elif key == "name":
            control = "ed"
            valor = kibitzer.name
        elif key == "prioridad":
            control = "cb"
            lista = Priorities.priorities.combo()
            valor = kibitzer.prioridad
        elif key == "pointofview":
            control = "cb"
            lista = Kibitzers.cb_pointofview_options()
            valor = kibitzer.pointofview
        elif key == "visible":
            kibitzer.visible = not kibitzer.visible
            self.kibitzers.save()
            self.goto(nk)
        elif key == "info":
            control = "ed"
            valor = kibitzer.id_info
        elif key == "max_time":
            control = "ed"
            valor = str(kibitzer.max_time)
        elif key == "max_depth":
            control = "ed"
            valor = str(kibitzer.max_depth)
        elif key == "nodes":
            control = "ed"
            valor = str(kibitzer.nodes)
        elif key.startswith("opcion"):
            opcion = kibitzer.li_uci_options_editable()[int(key[7:])]
            tipo = opcion.tipo
            valor = opcion.valor
            if tipo == "spin":
                control = "sb"
                minimo = opcion.minimo
                maximo = opcion.maximo
            elif tipo in ("check", "button"):
                if valor == "true":
                    valor = "false"
                else:
                    valor = "true"
                kibitzer.set_uci_option(opcion.name, valor)
                self.kibitzers.save()
                self.goto(nk)
            elif tipo == "combo":
                lista = [(var, var) for var in opcion.li_vars]
                control = "cb"
            elif tipo == "string":
                control = "ed"

        self.me_control = control
        self.me_key = key

        if control == "ed":
            return Controles.ED(parent, valor)
        elif control == "cb":
            return Controles.CB(parent, lista, valor)
        elif control == "sb":
            return Controles.SB(parent, valor, minimo, maximo)
        return None

    def me_set_value(self, editor, valor):
        if self.me_control == "ed":
            editor.setText(str(valor))
        elif self.me_control in ("cb", "sb"):
            editor.set_value(valor)

    def me_readvalue(self, editor):
        if self.me_control == "ed":
            return editor.texto()
        elif self.me_control in ("cb", "sb"):
            return editor.valor()
        return None

    def grid_setvalue(self, _grid, _row, _obj_column, valor):
        nk = self.krecno()
        kibitzer = self.kibitzers.kibitzer(nk)
        if self.me_key == "name":
            valor = valor.strip()
            if valor:
                kibitzer.name = valor
        elif self.me_key == "tipo":
            kibitzer.tipo = valor
        elif self.me_key == "prioridad":
            kibitzer.prioridad = valor
        elif self.me_key == "pointofview":
            kibitzer.pointofview = valor
        elif self.me_key == "info":
            kibitzer.id_info = valor.strip()
        elif self.me_key == "max_time":
            try:
                kibitzer.max_time = float(valor)
            except ValueError:
                pass
        elif self.me_key == "max_depth":
            try:
                kibitzer.max_depth = int(valor)
            except ValueError:
                pass
        elif self.me_key == "nodes":
            try:
                kibitzer.nodes = int(valor)
            except ValueError:
                pass
        elif self.me_key.startswith("opcion"):
            opcion = kibitzer.li_uci_options_editable()[int(self.me_key[7:])]
            opcion.valor = valor
            if opcion == "MultiPV":
                kibitzer.set_multipv_var(opcion.valor)
                valor = str(kibitzer.multiPV)
            kibitzer.set_uci_option(opcion.name, valor)

        self.kibitzers.save()
        self.goto(nk)

    def ext_engines(self):
        self.procesador.external_engines()

    def finalize(self):
        self.save_video()
        self.accept()

    def closeEvent(self, event):
        self.save_video()

    def nuevo(self):
        menu = QTDialogs.LCMenu(self)
        menu.opcion(("engine", None), _("Engine"), Iconos.Engine())
        menu.separador()

        submenu = menu.submenu(_("Polyglot book"), Iconos.Book())
        list_books = Books.ListBooks()
        rondo = QTDialogs.rondo_puntos()
        for book in list_books.lista:
            submenu.opcion(("book", book), book.name, rondo.otro())
            submenu.separador()
        submenu.opcion(("installbook", None), _("Registered books"), Iconos.Nuevo())
        menu.separador()

        si_gaviota = True
        si_index = True
        for kib in self.kibitzers.lista:
            if kib.tipo == KIB_GAVIOTA:
                si_gaviota = False
            elif kib.tipo == KIB_INDEXES:
                si_index = False
        if si_index:
            menu.opcion(("index", None), f"{_('Indexes')} - RodentII", Iconos.Camara())
            menu.separador()
        if si_gaviota:
            menu.opcion(("gaviota", None), _("Gaviota Tablebases"), Iconos.Finales())
            menu.separador()

        submenu = menu.submenu(_("Database"), Iconos.Databases())
        QTDialogs.menu_db(
            submenu,
            Code.configuration,
            True,
        )
        menu.separador()

        submenu = menu.submenu(_("Database opening explorer"), Iconos.Arbol())
        QTDialogs.menu_db(
            submenu,
            Code.configuration,
            True,
            indicador_previo="dbs_",
        )
        menu.separador()

        resp = menu.lanza()
        if resp:
            if isinstance(resp, str):
                resp = ("dbsummary", resp[4:]) if resp.startswith("dbs_") else ("database", resp)

            orden, extra = resp

            if orden == "engine":
                self.nuevo_engine()
            elif orden in "book":
                num = self.kibitzers.new_polyglot(extra)
                self.goto(num)
            elif orden == "gaviota":
                num = self.kibitzers.new_gaviota()
                self.goto(num)
            elif orden == "index":
                num = self.kibitzers.new_indexes()
                self.goto(num)
            elif orden == "database":
                num = self.kibitzers.nuevo_database(extra)
                self.goto(num)
            elif orden == "dbsummary":
                num = self.kibitzers.nuevo_db_summary(extra)
                self.goto(num)
            elif orden in "installbook":
                self.polyglot_install()

    def polyglot_install(self):
        WBooks.registered_books(self)

    def nuevo_engine(self):
        form = FormLayout.FormLayout(self, _("Kibitzer"), Iconos.Kibitzer(), minimum_width=340)

        form.edit(_("Name"), "")
        form.separador()

        form.combobox(_("Engine"), self.configuration.engines.list_name_alias(), "stockfish")
        form.separador()

        li_tipos = Kibitzers.Tipos().combo_with_indices()
        form.combobox(_("Type"), li_tipos, KIB_CANDIDATES)
        form.separador()

        form.combobox(
            _("Process priority"),
            Priorities.priorities.combo(),
            Priorities.priorities.normal,
        )
        form.separador()

        form.combobox(_("Point of view"), Kibitzers.cb_pointofview_options(), KIB_AFTER_MOVE)
        form.separador()

        form.seconds(f"{_('Fixed time in seconds')} (0={_('all the time thinking')})", 0.0)
        form.separador()

        form.editbox(_("Fixed depth"), ancho=30, tipo=int, init_value=0)
        form.separador()

        resultado = form.run()

        if resultado:
            accion, resp = resultado

            name, engine, tipo, prioridad, pointofview, fixed_time, fixed_depth = resp

            # Indexes only with Rodent II
            if tipo == "I":
                engine = "rodentii"
                if not name:  # para que no repita rodent II
                    name = f"{_('Indexes')} - RodentII"

            name = name.strip()
            if not name:
                for label, key in li_tipos:
                    if key == tipo:
                        name = f"{label}: {engine}"
            num = self.kibitzers.new_engine(name, engine, tipo, prioridad, pointofview, fixed_time, fixed_depth)
            self.goto(num)

    def remove(self):
        if self.kibitzers.lista:
            num = self.krecno()
            kib = self.kibitzers.kibitzer(num)
            if QTMessages.pregunta(self, _("Are you sure you want to remove %s?") % kib.name):
                self.kibitzers.remove(num)
                self.grid_kibitzers.refresh()
                nk = len(self.kibitzers)
                if nk > 0:
                    if num > nk:
                        num = nk - 1
                    self.goto(num)
                else:
                    self.liKibActual = []
                    self.grid_values.refresh()

    def copy(self):
        num = self.krecno()
        if num >= 0:
            num = self.kibitzers.clone(num)
            self.goto(num)

    def goto(self, num):
        if self.grid_kibitzers:
            self.grid_kibitzers.goto(num, 0)
            self.grid_kibitzers.refresh()
            self.act_kibitzer()
            self.grid_values.refresh()

    def krecno(self):
        return self.grid_kibitzers.recno()

    def _update_move(self, target_row):
        self.kibitzers.save()
        self.goto(target_row)

    def up(self):
        num = self.krecno()
        if num > 0:
            lista = self.kibitzers.lista
            lista[num], lista[num - 1] = lista[num - 1], lista[num]
            self._update_move(num - 1)

    def down(self):
        num = self.krecno()
        lista = self.kibitzers.lista
        if num < (len(lista) - 1):
            lista[num], lista[num + 1] = lista[num + 1], lista[num]
            self._update_move(num + 1)

    def grid_mover_filas(self, _grid, li_rows, target_row):
        lic = self.kibitzers.lista

        # 1. Obtener los objetos/datos que se van a mover
        items_a_mover = [lic[i] for i in li_rows]

        # 2. Borrar las filas originales (en orden inverso para no alterar los índices)
        for i in sorted(li_rows, reverse=True):
            del lic[i]

        # 3. Ajustar el índice de destino si se han borrado elementos antes de él
        borrados_antes = sum(1 for i in li_rows if i < target_row)
        target_row -= borrados_antes

        # 4. Insertar los elementos en la nueva posición
        for item in reversed(items_a_mover):
            lic.insert(target_row, item)

        self._update_move(target_row)

        return True

    def grid_num_datos(self, grid):
        gid = grid.id
        if gid == "kib":
            return len(self.kibitzers)
        return len(self.liKibActual)

    def grid_dato(self, grid, row, obj_column):
        column = obj_column.key
        gid = grid.id
        if gid == "kib":
            return self.grid_data_kibitzers(row, column)
        elif gid == "val":
            return self.grid_data_values(row, column)
        return None

    def grid_data_kibitzers(self, row, column):
        me = self.kibitzers.kibitzer(row)
        if column == "NOMBRE":
            return me.name
        elif column == "TYPE":
            return me.tipo
        return None

    def grid_data_values(self, row, column):
        li = self.liKibActual[row]
        if column == "CAMPO":
            return li[0]
        else:
            return li[1]

    def grid_cambiado_registro(self, grid, row, _obj_column):
        if grid.id == "kib":
            self.goto(row)

    def grid_doble_click(self, grid, row, _obj_column):
        if grid.id == "kib":
            self.finalize()
            kibitzer = self.kibitzers.kibitzer(row)
            self.kibitzers_manager.run_new(kibitzer.huella)

    def act_kibitzer(self):
        self.liKibActual = []
        row = self.krecno()
        if row < 0:
            return

        me = self.kibitzers.kibitzer(row)
        tipo = me.tipo
        self.liKibActual.append((_("Name"), me.name, "name"))

        if tipo not in (KIB_POLYGLOT, KIB_GAVIOTA, KIB_INDEXES, KIB_DATABASES, KIB_DB_SUMMARY):
            self.liKibActual.append((_("Type"), me.ctipo(), "tipo"))
            self.liKibActual.append((_("Priority"), me.cpriority(), "prioridad"))

        self.liKibActual.append((_("Visible in menu"), str(me.visible), "visible"))
        self.liKibActual.append((_("Point of view"), me.cpointofview(), "pointofview"))

        if tipo not in (KIB_POLYGLOT, KIB_GAVIOTA, KIB_INDEXES, KIB_DATABASES, KIB_DB_SUMMARY):
            self.liKibActual.append((_("Engine"), me.name, None))

        if tipo not in (KIB_POLYGLOT, KIB_DATABASES, KIB_DB_SUMMARY):
            self.liKibActual.append((_("Author"), me.autor, None))

        if tipo not in (KIB_GAVIOTA, KIB_INDEXES):
            self.liKibActual.append((_("File"), me.path_exe, None))

        if tipo not in (KIB_POLYGLOT, KIB_GAVIOTA, KIB_INDEXES, KIB_DATABASES, KIB_DB_SUMMARY):
            self.liKibActual.append((_("Information"), me.id_info, "info"))
            self.liKibActual.append((_("Fixed time in seconds"), me.max_time, "max_time"))
            self.liKibActual.append((_("Fixed depth"), me.max_depth, "max_depth"))
            self.liKibActual.append((_("Fixed nodes"), me.nodes, "nodes"))

            li_options = me.li_uci_options_editable()
            for num, opcion in enumerate(li_options):
                default = opcion.label_default()
                label_default = f" ({default})" if default else ""
                valor = str(opcion.valor)
                if opcion.tipo in ("check", "button"):
                    valor = valor.lower()
                self.liKibActual.append((f"{opcion.name}{label_default}", valor, "opcion,%d" % num))


class WKibitzerLive(LCDialog.LCDialog):
    me_key: str
    me_control: str
    result_opciones: list
    result_xprioridad: Priorities.Priorities
    result_xpointofview: bool
    # result_posicionBase: Position
    result_max_time: float
    result_max_depth: int

    def __init__(self, w_parent, configuration, num_kibitzer):
        self.kibitzers = Kibitzers.Kibitzers()
        self.kibitzer = self.kibitzers.kibitzer(num_kibitzer)
        titulo = self.kibitzer.name
        icono = Iconos.Kibitzer()
        extparam = "kibitzerlive"
        LCDialog.LCDialog.__init__(self, w_parent, titulo, icono, extparam)

        self.configuration = configuration

        self.li_options = self.read_options()
        self.liOriginal = self.read_options()

        li_acciones = (
            (_("Save"), Iconos.Grabar(), self.grabar),
            None,
            (_("Cancel"), Iconos.Cancelar(), self.reject),
            None,
        )
        tb = QTDialogs.LCTB(self, li_acciones)

        o_columns = Columnas.ListaColumnas()
        o_columns.nueva("CAMPO", _("Label"), 152, align_right=True)
        o_columns.nueva("VALOR", _("Value"), 390, edicion=Delegados.MultiEditor(self))
        self.grid_values = Grid.Grid(self, o_columns, complete_row_select=False, xid="val", is_editable=True)
        self.grid_values.font_type(puntos=self.configuration.x_pgn_fontpoints)
        self.register_grid(self.grid_values)

        ly = Colocacion.V().control(tb).control(self.grid_values)
        self.setLayout(ly)

        self.restore_video(default_width=600, default_height=400)

        self.grid_values.gotop()

        # self.grid_values.resizeRowsToContents()

    def read_options(self):
        li = [
            [_("Priority"), self.kibitzer.cpriority(), "prioridad"],
            [_("Point of view"), self.kibitzer.cpointofview(), "pointofview"],
            [_("Fixed time in seconds"), self.kibitzer.max_time, "max_time"],
            [_("Fixed depth"), self.kibitzer.max_depth, "max_depth"],
            [_("Fixed nodes"), self.kibitzer.nodes, "nodes"],
        ]
        for num, opcion in enumerate(self.kibitzer.li_uci_options_editable()):
            default = opcion.label_default()
            label_default = f" ({default})" if default else ""
            valor = str(opcion.valor)
            if opcion.tipo in ("check", "button"):
                valor = valor.lower()
            li.append([f"{opcion.name}{label_default}", valor, "%d" % num])
        return li

    def grabar(self):
        self.kibitzers.save()
        lidif_opciones = []
        xprioridad = None
        xpointofview = None
        # xposicion_base = None
        xmax_time = self.kibitzer.max_time
        xmax_depth = self.kibitzer.max_depth
        for x in range(len(self.li_options)):
            if self.li_options[x][1] != self.liOriginal[x][1]:
                key = self.li_options[x][2]
                if key == "prioridad":
                    prioridad = self.kibitzer.prioridad
                    priorities = Priorities.priorities
                    xprioridad = priorities.value(prioridad)
                elif key == "pointofview":
                    xpointofview = self.kibitzer.pointofview
                elif key == "max_time":
                    xmax_time = self.kibitzer.max_time
                elif key == "max_depth":
                    xmax_depth = self.kibitzer.max_depth
                elif key == "nodes":
                    xmax_depth = self.kibitzer.nodes
                else:
                    opcion = self.kibitzer.li_uci_options_editable()[int(key)]
                    lidif_opciones.append((opcion.name, opcion.valor))

        self.result_opciones = lidif_opciones
        self.result_xprioridad = xprioridad
        self.result_xpointofview = xpointofview
        # self.result_posicionBase = xposicion_base
        self.result_max_time = xmax_time
        self.result_max_depth = xmax_depth
        self.save_video()
        self.accept()

    def me_set_editor(self, parent):
        recno = self.grid_values.recno()
        key = self.li_options[recno][2]
        control = lista = minimo = maximo = None
        if key == "prioridad":
            control = "cb"
            lista = Priorities.priorities.combo()
            valor = self.kibitzer.prioridad
        elif key == "pointofview":
            control = "cb"
            lista = Kibitzers.cb_pointofview_options()
            valor = self.kibitzer.pointofview
        elif key == "max_time":
            control = "ed"
            valor = str(self.kibitzer.max_time)
        elif key == "max_depth":
            control = "ed"
            valor = str(self.kibitzer.max_depth)
        elif key == "nodes":
            control = "ed"
            valor = str(self.kibitzer.nodes)
        else:
            opcion = self.kibitzer.li_uci_options_editable()[int(key)]
            tipo = opcion.tipo
            valor = opcion.valor
            if tipo == "spin":
                control = "sb"
                minimo = opcion.minimo
                maximo = opcion.maximo
            elif tipo in ("check", "button"):
                if valor == "true":
                    valor = "false"
                else:
                    valor = "true"
                opcion.valor = valor
                self.li_options[recno][1] = opcion.valor
                self.grid_values.refresh()
            elif tipo == "combo":
                lista = [(var, var) for var in opcion.li_vars]
                control = "cb"
            elif tipo == "string":
                control = "ed"

        self.me_control = control
        self.me_key = key

        if control == "ed":
            return Controles.ED(parent, valor)
        elif control == "cb":
            return Controles.CB(parent, lista, valor)
        elif control == "sb":
            return Controles.SB(parent, valor, minimo, maximo)
        return None

    def me_set_value(self, editor, valor):
        if self.me_control == "ed":
            editor.setText(str(valor))
        elif self.me_control in ("cb", "sb"):
            editor.set_value(valor)

    def me_readvalue(self, editor):
        if self.me_control == "ed":
            return editor.texto()
        elif self.me_control in ("cb", "sb"):
            return editor.valor()
        return None

    def grid_setvalue(self, _grid, _row, _obj_column, valor):
        if self.me_key == "prioridad":
            self.kibitzer.prioridad = valor
            self.li_options[0][1] = self.kibitzer.cpriority()
        elif self.me_key == "pointofview":
            self.kibitzer.pointofview = valor
            self.li_options[1][1] = self.kibitzer.cpointofview()
        elif self.me_key == "max_time":
            try:
                self.kibitzer.max_time = float(valor)
                self.li_options[2][1] = self.kibitzer.max_time
            except ValueError:
                pass

        elif self.me_key == "max_depth":
            try:
                self.kibitzer.max_depth = int(valor)
                self.li_options[3][1] = self.kibitzer.max_depth
            except ValueError:
                pass

        elif self.me_key == "nodes":
            try:
                self.kibitzer.nodes = int(valor)
                self.li_options[4][1] = self.kibitzer.nodes
            except ValueError:
                pass

        else:
            nopcion = int(self.me_key)
            opcion = self.kibitzer.li_uci_options_editable()[nopcion]
            opcion.valor = valor
            self.li_options[nopcion + 5][1] = valor
            self.kibitzer.set_uci_option(opcion.name, valor)

    def grid_num_datos(self, _grid):
        return len(self.li_options)

    def grid_dato(self, _grid, row, obj_column):
        column = obj_column.key
        li = self.li_options[row]
        if column == "CAMPO":
            return li[0]
        else:
            return li[1]
