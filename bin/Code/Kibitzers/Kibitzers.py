import os.path

from PySide6 import QtGui

import Code
from Code.Base.Constantes import (
    KIB_AFTER_MOVE,
    KIB_BEFORE_MOVE,
    KIB_BESTMOVE,
    KIB_BESTMOVE_ONELINE,
    KIB_CANDIDATES,
    KIB_DATABASES,
    KIB_DB_SUMMARY,
    KIB_GAVIOTA,
    KIB_INDEXES,
    KIB_POLYGLOT,
    KIB_STOCKFISH,
    KIB_THREATS,
    MULTIPV_BYDEFAULT,
)
from Code.Books import Books
from Code.Engines import Engines, Priorities
from Code.QT import Iconos
from Code.Z import Util


def cb_pointofview_options():
    li_options = [
        (_("Before current move"), KIB_BEFORE_MOVE),
        (_("After current move"), KIB_AFTER_MOVE),
    ]
    return li_options


class Tipos:
    def __init__(self):
        self.li_tipos = (
            (KIB_CANDIDATES, _("Candidates"), Iconos.pmKibitzer().scaledToWidth(16)),
            (KIB_BESTMOVE, _("Best move"), Iconos.pmKibitzer().scaledToWidth(16)),
            (KIB_INDEXES, f"{_('Indexes')} - RodentII", Iconos.pmIndex().scaledToWidth(16)),
            (KIB_BESTMOVE_ONELINE, _("Best move in one line"), Iconos.pmKibitzer().scaledToWidth(16)),
            (KIB_STOCKFISH, _("Stockfish evaluation"), Iconos.pmEval().scaledToWidth(16)),
            (KIB_THREATS, _("Threats"), Iconos.pmThreads().scaledToWidth(16)),
            (KIB_POLYGLOT, _("Polyglot book"), Iconos.pmBook().scaledToWidth(16)),
            (KIB_GAVIOTA, _("Gaviota Tablebases"), Iconos.pmFinales().scaledToWidth(16)),
            (KIB_DATABASES, _("Databases"), Iconos.pmDatabase().scaledToWidth(16)),
            (KIB_DB_SUMMARY, _("Database opening explorer"), Iconos.pmEstadisticas().scaledToWidth(16)),
        )

    def combo(self):
        return [(label, key) for key, label, pm in self.li_tipos]

    def combo_with_indices(self):
        return [
            (label, key)
            for key, label, pm in self.li_tipos
            if key not in (KIB_INDEXES, KIB_GAVIOTA, KIB_POLYGLOT, KIB_DATABASES, KIB_DB_SUMMARY)
        ]

    def texto(self, tipo):
        for tp, nom, pm in self.li_tipos:
            if tp == tipo:
                return nom
        return None

    def dict_delegado(self):
        return {tp: pm for tp, txt, pm in self.li_tipos}

    def dict_icons(self):
        return {tp: QtGui.QIcon(pm) for tp, txt, pm in self.li_tipos}


class Kibitzer(Engines.Engine):
    def __init__(self):
        Engines.Engine.__init__(self)

        self.tipo = None
        self.huella = None
        self.prioridad = Priorities.priorities.normal
        self.visible = True
        self.name = None
        self.pointofview = KIB_AFTER_MOVE

    def pon_huella(self, li_engines):
        li_huellas = [en.huella for en in li_engines if en != self]
        while True:
            self.huella = Util.huella()
            if self.huella not in li_huellas:
                return

    def clone_list(self, li_engines):
        otro = Kibitzer()
        otro.restore(self.save())
        otro.tipo = self.tipo
        otro.prioridad = self.prioridad
        otro.name = self.name
        otro.visible = True
        otro.pointofview = self.pointofview
        otro.pon_huella(li_engines)
        lista = [en.name for en in li_engines]
        d = 0
        while otro.name in lista:
            d += 1
            otro.name = f"{self.name}-{d}"
        return otro

    def ctipo(self):
        return Tipos().texto(self.tipo)

    def cpriority(self):
        return Priorities.priorities.texto(self.prioridad)

    def cpointofview(self):
        for txt, key in cb_pointofview_options():
            if self.pointofview == key:
                return txt
        return None

    def read_uci_options(self):
        if self.tipo in (KIB_GAVIOTA, KIB_POLYGLOT, KIB_DB_SUMMARY):
            return
        Engines.Engine.read_uci_options(self)

    def restore(self, txt):
        Util.restore_obj_pickle(self, txt)
        ok = True
        if self.tipo in (
            KIB_CANDIDATES,
            KIB_BESTMOVE,
            KIB_BESTMOVE_ONELINE,
            KIB_THREATS,
            KIB_STOCKFISH,
        ):
            if not os.path.isfile(self.path_exe):
                eng = Code.configuration.engines.search(self.key)
                if eng:
                    self.path_exe = eng.path_exe
                else:
                    ok = False

        elif self.tipo == KIB_POLYGLOT:
            if not os.path.isfile(self.path_exe):
                lbooks = Books.ListBooks()
                book = lbooks.seek_book(self.key)
                if book:
                    self.path_exe = book.path
                else:
                    ok = False
        return ok


class Kibitzers:
    def __init__(self):
        self.file = Code.configuration.paths.file_kibitzers()
        self.lista, self.lastfolder = self.read()

    def read(self):
        lista = []
        lastfolder = ""
        dic = Util.restore_pickle(self.file)

        if dic:
            lastfolder = dic.get("LASTFOLDER", "")
            lista_pk = dic.get("LISTA", [])
            if lista_pk:
                for txt in lista_pk:
                    kib = Kibitzer()
                    if kib.restore(txt):
                        lista.append(kib)
        return lista, lastfolder

    def number(self, huella):
        for num, kib in enumerate(self.lista):
            if kib.huella == huella:
                return num
        return None

    def save(self):
        dic = {"LISTA": [en.save() for en in self.lista], "LASTFOLDER": self.lastfolder}
        Util.save_pickle(self.file, dic)

    def new_engine(self, name, engine, tipo, prioridad, pointofview, fixed_time, fixed_depth):
        kib = Kibitzer()
        kib.pon_huella(self.lista)
        eng = Code.configuration.engines.search(engine)
        kib.restore(eng.save())
        kib.key = name
        kib.name = name
        kib.tipo = tipo
        if tipo == KIB_CANDIDATES:
            kib.set_multipv_var(MULTIPV_BYDEFAULT)
            kib.set_uci_option("MultiPV", kib.multiPV)
        kib.prioridad = prioridad
        kib.pointofview = pointofview
        kib.max_time = fixed_time
        kib.max_depth = fixed_depth
        self.lista.append(kib)
        self.save()
        return len(self.lista) - 1

    def new_polyglot(self, book):
        kib = Kibitzer()
        kib.pon_huella(self.lista)
        kib.name = f"{_('Book')}: {book.name}"
        kib.key = book.name
        kib.tipo = KIB_POLYGLOT
        kib.path_exe = book.path
        self.lista.append(kib)
        self.save()
        return len(self.lista) - 1

    def new_gaviota(self):
        for kib in self.lista:
            if kib.tipo == KIB_GAVIOTA:
                return None
        kib = Kibitzer()
        kib.pon_huella(self.lista)
        kib.name = _("Gaviota Tablebases")
        kib.key = kib.name
        kib.tipo = KIB_GAVIOTA
        kib.autor = "Miguel A. Ballicora"
        self.lista.append(kib)
        self.save()
        return len(self.lista) - 1

    def new_indexes(self):
        for kib in self.lista:
            if kib.tipo == KIB_INDEXES:
                return None
        kib = Kibitzer()
        eng = Code.configuration.engines.search("rodentii")
        kib.restore(eng.save())
        kib.pon_huella(self.lista)
        kib.name = f"{_('Indexes')} - RodentII"
        kib.key = kib.name
        kib.tipo = KIB_INDEXES
        kib.autor = "Michele Tumbarello"
        self.lista.append(kib)
        self.save()
        return len(self.lista) - 1

    def nuevo_database(self, path_database):
        kib = Kibitzer()
        kib.pon_huella(self.lista)
        kib.name = f"{_('Database')}: {os.path.basename(path_database)[:-5]}"
        kib.path_exe = path_database
        kib.key = kib.name
        kib.tipo = KIB_DATABASES
        kib.autor = ""
        self.lista.append(kib)
        self.save()
        return len(self.lista) - 1

    def nuevo_db_summary(self, path_database):
        kib = Kibitzer()
        kib.pon_huella(self.lista)
        kib.name = f'{_("Database opening explorer")}: {os.path.basename(path_database)[:-5]}'
        kib.path_exe = path_database
        kib.key = kib.name
        kib.tipo = KIB_DB_SUMMARY
        kib.autor = ""
        self.lista.append(kib)
        self.save()
        return len(self.lista) - 1

    def __len__(self):
        return len(self.lista)

    def kibitzer(self, num):
        return self.lista[num]

    def remove(self, num):
        del self.lista[num]
        self.save()

    def clone(self, num):
        kib = self.lista[num].clone_list(self.lista)
        self.lista.append(kib)
        self.save()
        return len(self.lista) - 1

    def lista_menu(self):
        d_ico = Tipos().dict_icons()
        li = []
        for kib in self.lista:
            if kib.tipo in (
                KIB_CANDIDATES,
                KIB_BESTMOVE,
                KIB_BESTMOVE_ONELINE,
                KIB_POLYGLOT,
                KIB_THREATS,
                KIB_STOCKFISH,
                KIB_DATABASES,
                KIB_DB_SUMMARY,
            ) and not os.path.isfile(kib.path_exe):
                continue
            li.append((kib.huella, kib.name, d_ico[kib.tipo]))
        return li
