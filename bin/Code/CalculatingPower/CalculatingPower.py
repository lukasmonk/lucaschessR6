import atexit
import datetime
import random

import Code
from Code.Base import Game, Position
from Code.SQL import Base
from Code.Z import Util


def lee_1_linea_mfn(linea):
    if "||" in linea:
        cabs, pv, move = linea.strip().split("||")
    else:
        return lee_1_fen(linea)

    dic = Util.SymbolDict()
    game = Game.Game()
    for x in cabs.split("|"):
        sp = x.index(" ")
        k = x[:sp]
        v = x[sp + 1:]
        dic[k] = v
        game.set_tag(k, v)
    game.read_pv(pv)
    event = dic.get("Event", "")
    site = dic.get("Site", "")
    if site and site != event:
        event += f"-{site}"
    date = dic.get("Date", "").replace(".?", "").replace("?", "")
    white = dic.get("White", "")
    black = dic.get("Black", "")
    result = dic.get("Result", "")
    info = f"<b>{white} - {black} ({result})</b>    {event} ({date}) "
    return game, dic, info, int(move), linea

def lee_1_fen(fen):
    p = Position.Position()
    if p.is_valid_fen(fen):
        fen = p.fen()
        dic = Util.SymbolDict()
        game = Game.Game(fen=fen)
        game.set_tag("FEN", fen)
        info = ""
        linea = fen
        return game, dic, info, -1, linea
    return None


def lee_1_linea_fns(fns_file: str):
    li_fns = []
    with open(fns_file, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if line:
                fen = line.split("|")[0]
                li_fns.append(fen.strip())
    fen = random.choice(li_fns)
    return lee_1_fen(fen)


def lee_linea_mfn(fns=None):
    if fns:
        resp = lee_1_linea_fns(fns)
        if resp is None:
            resp = lee_linea_mfn()
        return resp
    else:
        npos = random.randint(0, 15000 - 1)
        with open(Code.path_resource("IntFiles", "games.mfn"), "rt", encoding="utf-8") as f:
            for num, linea in enumerate(f):
                if num == npos:
                    return lee_1_linea_mfn(linea)
        return None


def lee_varias_lineas_mfn(nlineas):  # WindowDailyTest
    lipos = random.sample(range(9999), nlineas)
    lifen = []
    with open(Code.path_resource("IntFiles", "games.mfn"), "rt", encoding="utf-8") as f:
        for num, linea in enumerate(f):
            if num in lipos:
                cabs, pv, move = linea.strip().split("||")
                p = Game.Game()
                p.read_pv(pv)
                fen = p.move(int(move)).position.fen()
                lifen.append(fen)
    return lifen


class PotenciaHistorico:
    def __init__(self, file):
        self.file = file
        self.db = Base.DBBase(file)
        self.tabla = "datos"

        if not self.db.existeTabla(self.tabla):
            self.crea_tabla()

        self.dbf = self.db.dbf(
            self.tabla,
            "REF,FECHA,SCORE,ENGINE,SEGUNDOS,MIN_MIN,MIN_MAX,LINE",
            orden="FECHA DESC",
        )

        if not self.dbf.existe_column("ENGINE"):
            self.dbf.add_column_varchar("ENGINE")
            if self.dbf.existe_column("MOTOR"):
                self.dbf.copy_column("MOTOR", "ENGINE")
            self.dbf.cerrar()
            self.dbf = self.db.dbf(
                self.tabla,
                "REF,FECHA,SCORE,ENGINE,SEGUNDOS,MIN_MIN,MIN_MAX,LINE",
                orden="FECHA DESC",
            )

        self.dbf.leer()

        self.orden = "FECHA", "DESC"

        atexit.register(self.close)

    def close(self):
        if self.dbf:
            self.dbf.cerrar()
            self.dbf = None
        self.db.cerrar()

    def crea_tabla(self):
        tb = Base.TablaBase(self.tabla)
        tb.nuevoCampo("FECHA", "VARCHAR", notNull=True, primaryKey=True)
        tb.nuevoCampo("REF", "INTEGER")
        tb.nuevoCampo("SCORE", "INTEGER")
        tb.nuevoCampo("ENGINE", "VARCHAR")
        tb.nuevoCampo("SEGUNDOS", "INTEGER")
        tb.nuevoCampo("MIN_MIN", "INTEGER")
        tb.nuevoCampo("MIN_MAX", "INTEGER")
        tb.nuevoCampo("LINE", "TEXT")
        tb.nuevoIndice("IND_SCORE", "SCORE")
        self.db.generarTabla(tb)

    def __len__(self):
        return self.dbf.reccount()

    def goto(self, num):
        self.dbf.goto(num)

    def pon_orden(self, key):
        nat, orden = self.orden
        if key == nat:
            orden = "DESC" if orden == "ASC" else "ASC"
        else:
            nat = key
            orden = "DESC" if key == "FECHA" else "ASC"
        self.dbf.put_order(f"{nat} {orden}")
        self.orden = nat, orden

        self.dbf.leer()
        self.dbf.gotop()

    @staticmethod
    def fecha2txt(fecha):
        return f"{fecha.year:04d}{fecha.month:02d}{fecha.day:02d}{fecha.hour:02d}{fecha.minute:02d}{fecha.second:02d}"

    @staticmethod
    def txt2fecha(txt):
        def x(d, h):
            return int(txt[d:h])

        year = x(0, 4)
        month = x(4, 6)
        day = x(6, 8)
        hour = x(8, 10)
        minute = x(10, 12)
        second = x(12, 14)
        fecha = datetime.datetime(year, month, day, hour, minute, second)
        return fecha

    def append(self, fecha, score, engine, seconds, min_min, min_max, linea, ref):

        br = self.dbf.baseRegistro()
        if ref is None:
            ref = self.dbf.maxCampo("REF")
            if not ref:
                ref = 1
            else:
                ref += 1
        br.REF = ref
        br.FECHA = self.fecha2txt(fecha)
        br.SCORE = score
        br.ENGINE = engine
        br.SEGUNDOS = seconds
        br.MIN_MIN = min_min
        br.MIN_MAX = min_max
        br.LINE = linea
        self.dbf.insertar(br)

    def __getitem__(self, num):
        self.dbf.goto(num)
        reg = self.dbf.registroActual()
        reg.FECHA = self.txt2fecha(reg.FECHA)
        return reg

    def borrar_lista(self, linum):
        self.dbf.remove_list_recnos(linum)
        self.dbf.pack()
        self.dbf.leer()
