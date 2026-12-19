import collections
import itertools
import os
import shutil

from PySide6 import QtCore, QtGui, QtSvg
from PySide6.QtSvgWidgets import QSvgWidget

import Code
from Code.Base.Constantes import BLINDFOLD_BLACK, BLINDFOLD_CONFIG, BLINDFOLD_WHITE
from Code.QT import Colocacion, Controles, FormLayout, Iconos, LCDialog, QTDialogs
from Code.Translations import TrListas
from Code.Z import Util

DEFAULT_PIECES = "Cburnett"


def is_only_board(name) -> bool:
    fich = Code.path_resource("Pieces", name, "only_board")
    return os.path.isfile(fich)


class ConjuntoPiezas:
    def __init__(self, name):
        self.name = name
        self.dic_pieces = self.read_pieces(name)
        self._pixmap_cache = {}

    def is_only_board(self):
        return is_only_board(self.name)

    @staticmethod
    def get_default():
        return ConjuntoPiezas(DEFAULT_PIECES)

    def read_pieces(self, name):
        try:
            dic = {}
            for pieza in "rnbqkpRNBQKP":
                fich = Code.path_resource(
                    "Pieces",
                    name,
                    f"{'w' if pieza.isupper() else 'b'}{pieza.lower()}.svg",
                )
                with open(fich, "rb") as f:
                    qb = QtCore.QByteArray(f.read())
                dic[pieza] = qb
            return dic
        except:
            return self.read_pieces(DEFAULT_PIECES)

    def render(self, pieza):
        return QtSvg.QSvgRenderer(self.dic_pieces[pieza])

    def render_pixmap(self, pieza, size, dpr):
        key = (pieza, size, dpr)
        cached = self._pixmap_cache.get(key)
        if cached is not None:
            return cached

        supersample = 8
        physical = int(size * dpr)
        big_size = physical * supersample

        big = QtGui.QImage(big_size, big_size, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        big.fill(QtCore.Qt.GlobalColor.transparent)

        renderer = self.render(pieza)
        painter = QtGui.QPainter(big)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        renderer.render(painter)
        painter.end()

        # Escalar a el tamaño físico final
        pixmap = QtGui.QPixmap.fromImage(big)
        pixmap = pixmap.scaled(physical, physical, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                               QtCore.Qt.TransformationMode.SmoothTransformation)

        self._pixmap_cache[key] = pixmap
        return pixmap

    def clear_cache(self):
        """Invalidate all cached pixmaps. Call when piece size changes."""
        self._pixmap_cache.clear()

    def widget(self, pieza):
        w = QSvgWidget()
        w.load(self.dic_pieces[pieza])
        return w

    def pixmap(self, pieza, tam=24):
        supersample = 8
        big_size = tam * supersample

        big_img = QtGui.QImage(big_size, big_size, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        big_img.fill(QtCore.Qt.GlobalColor.transparent)

        render = self.render(pieza)
        painter = QtGui.QPainter(big_img)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        render.render(painter)
        painter.end()

        scaled_img = big_img.scaled(
            tam, tam,
            QtCore.Qt.AspectRatioMode.KeepAspectRatio,
            QtCore.Qt.TransformationMode.SmoothTransformation
        )
        return QtGui.QPixmap.fromImage(scaled_img)

    def label(self, owner, pieza, tam):
        pm = self.pixmap(pieza, tam)
        lb = Controles.LB(owner)
        lb.put_image(pm)
        lb.pieza = pieza
        lb.tam_pieza = tam
        return lb

    def change_label(self, lb, tam):
        if lb.tam_pieza != tam:
            pm = self.pixmap(lb.pieza, tam)
            lb.put_image(pm)

    def icono(self, pieza):
        icon = QtGui.QIcon(self.pixmap(pieza, 32))
        return icon

    def cursor(self, pieza):
        return QtGui.QCursor(self.pixmap(pieza))

    def change_set(self, new):
        self.name = new
        self.dic_pieces = self.read_pieces(new)
        self._pixmap_cache.clear()


class AllPieces:
    def __init__(self):
        self.dicConjuntos = {}
        self._dic_strip = {}

    def selecciona(self, name):
        if name in self.dicConjuntos:
            return self.dicConjuntos[name]
        else:
            return self.nuevo(name)

    def nuevo(self, name):
        self.dicConjuntos[name] = ConjuntoPiezas(name)
        return self.dicConjuntos[name]

    def icono(self, pieza, name, width=32):
        pm = self.pixmap(pieza, name, width)
        return QtGui.QIcon(pm)

    def strip_pixmap(self, name, piezas, px):
        key = (name, piezas, px)
        pm = self._dic_strip.get(key)
        if pm is not None:
            return pm
        pm = QtGui.QPixmap(len(piezas) * px, px)
        pm.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(pm)
        for n, p in enumerate(piezas):
            painter.drawPixmap(n * px, 0, self.pixmap(p, name, px))
        painter.end()
        self._dic_strip[key] = pm
        return pm

    def strip_icono(self, name, piezas, px):
        return QtGui.QIcon(self.strip_pixmap(name, piezas, px))

    @staticmethod
    def pixmap(pieza, name, width):
        fich = Code.path_resource("Pieces", name, f"{'w' if pieza.isupper() else 'b'}{pieza.lower()}.svg")

        img = QtGui.QImage(width, width, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(QtCore.Qt.GlobalColor.transparent)

        render = QtSvg.QSvgRenderer(fich)
        painter = QtGui.QPainter(img)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        render.render(painter)
        painter.end()

        return QtGui.QPixmap.fromImage(img)

    @staticmethod
    def save_all_png(name, px):
        if not name or is_only_board(name):
            name = DEFAULT_PIECES
        folder_to_save = Code.configuration.paths.folder_pieces_png()
        for pieza, color in itertools.product("pnbrqk", "wb"):
            path_file = Code.path_resource("Pieces", name, f"{color}{pieza}.svg")
            render = QtSvg.QSvgRenderer(path_file)

            img = QtGui.QImage(px, px, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(QtCore.Qt.GlobalColor.transparent)

            painter = QtGui.QPainter(img)
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
            render.render(painter)
            painter.end()

            path = Util.opj(folder_to_save, f"{color}{pieza}.png")
            img.save(path, "PNG")

    def default_icon(self, pieza, width=32):
        return self.icono(pieza, DEFAULT_PIECES, width)

    def default_pixmap(self, pieza, width):
        return self.pixmap(pieza, DEFAULT_PIECES, width)


HIDE, GREY, CHECKER, SHOW, TRANSPARENT_2, TRANSPARENT_5, TRANSPARENT_10, TRANSPARENT_30, TRANSPARENT_50 = range(9)

TRANSPARENCIES = {
    TRANSPARENT_2: 0.02,
    TRANSPARENT_5: 0.05,
    TRANSPARENT_10: 0.10,
    TRANSPARENT_30: 0.3,
    TRANSPARENT_50: 0.5,
}


def save_svg_with_opacity(source_file, dest_file, opacity):
    try:
        with open(source_file, "rt", encoding="utf-8", errors="ignore") as f:
            svg = f.read()
        import re

        match = re.search(r"(<svg\b[^>]*?)>", svg, re.DOTALL)
        if not match:
            raise ValueError("Invalid SVG source")
        header = match.group(1)
        if re.search(r'\bopacity\s*=\s*"[^"]*"', header):
            header = re.sub(
                r'\bopacity\s*=\s*"[^"]*"',
                f'opacity="{opacity}"',
                header,
                count=1,
            )
        else:
            header = f'{header} opacity="{opacity}"'
        svg = svg[: match.start(1)] + header + ">" + svg[match.end():]
        with open(dest_file, "wt", encoding="utf-8") as f:
            f.write(svg)
    except Exception:
        shutil.copy(source_file, dest_file)


class BlindfoldConfig:
    def __init__(self, nom_pieces_ori, dic_pieces=None):
        self.nom_pieces_ori = nom_pieces_ori
        if dic_pieces is None:
            self.restore()
        else:
            self.dic_pieces = dic_pieces

    def base_file(self, pz, is_white):
        pz = pz.lower()
        if is_white:
            pz_t = pz.upper()
        else:
            pz_t = pz
        tipo = self.dic_pieces[pz_t]
        if tipo in (SHOW, TRANSPARENT_2, TRANSPARENT_5, TRANSPARENT_10, TRANSPARENT_30, TRANSPARENT_50):
            pz = ("w" if is_white else "b") + pz
            return Code.path_resource("Pieces", self.nom_pieces_ori, f"{pz}.svg")
        if tipo == HIDE:
            fich = "h"
        elif tipo == GREY:
            fich = "g"
        elif tipo == CHECKER:
            fich = "w" if is_white else "b"
        else:
            return None
        return Code.path_resource("IntFiles/Svg", f"blind_{fich}.svg")

    def restore(self):
        self.dic_pieces = Code.configuration.read_variables("BLINDFOLD")
        if not self.dic_pieces:
            for pieza in "rnbqkpRNBQKP":
                self.dic_pieces[pieza] = HIDE

    def save(self):
        dic: dict = Code.configuration.read_variables("BLINDFOLD")
        dic.update(self.dic_pieces)
        Code.configuration.write_variables("BLINDFOLD", dic)

    def list_saved(self):
        return [k[1:] for k in self.dic_pieces if k.startswith("_")]

    def remove(self, name):
        del self.dic_pieces[f"_{name}"]
        Code.configuration.write_variables("BLINDFOLD", self.dic_pieces)

    def add_current(self, name):
        kdic = {k: v for k, v in self.dic_pieces.items() if not k.startswith("_")}
        self.dic_pieces[f"_{name}"] = kdic
        Code.configuration.write_variables("BLINDFOLD", self.dic_pieces)

    def saved(self, name):
        return self.dic_pieces[f"_{name}"]


class Blindfold(ConjuntoPiezas):
    config_bf = None

    def __init__(self, nom_pieces_ori, tipo=BLINDFOLD_CONFIG):
        self.name = "BlindFold"
        self.carpetaBF = Util.opj(Code.configuration.paths.folder_userdata(), "BlindFoldPieces")
        self.carpetaPZ = Code.path_resource("IntFiles")
        self.tipo = tipo
        self.reset(nom_pieces_ori)
        super().__init__(nom_pieces_ori)

    def read_pieces(self, name=None):  # name usado por compatibilidad
        dic = {}
        for pieza in "rnbqkpRNBQKP":
            fich = Util.opj(
                self.carpetaBF,
                f"{'w' if pieza.isupper() else 'b'}{pieza.lower()}.svg",
            )
            with open(fich, "rb") as f:
                qb = QtCore.QByteArray(f.read())
            dic[pieza] = qb
        return dic

    def reset(self, nom_pieces_ori):
        if self.tipo == BLINDFOLD_CONFIG:
            dic_t_piezas = None
        else:
            w = b = HIDE
            if self.tipo == BLINDFOLD_WHITE:
                b = SHOW
            elif self.tipo == BLINDFOLD_BLACK:
                w = SHOW
            dic_t_piezas = {}
            for pieza in "rnbqkp":
                dic_t_piezas[pieza] = b
                dic_t_piezas[pieza.upper()] = w
        self.config_bf = BlindfoldConfig(nom_pieces_ori, dic_pieces=dic_t_piezas)
        if not os.path.isdir(self.carpetaBF):
            Util.create_folder(self.carpetaBF)

        for siWhite in (True, False):
            for pieza in "rnbqkp":
                tipo = self.config_bf.dic_pieces[pieza.upper()] if siWhite else self.config_bf.dic_pieces[pieza]
                ori = self.config_bf.base_file(pieza, siWhite)
                bs = "w" if siWhite else "b"
                dest = Util.opj(self.carpetaBF, f"{bs}{pieza}.svg")
                if tipo in TRANSPARENCIES:
                    save_svg_with_opacity(ori, dest, TRANSPARENCIES[tipo])
                else:
                    shutil.copy(ori, dest)

        self.dic_pieces = self.read_pieces()


class WBlindfold(LCDialog.LCDialog):
    def __init__(self, owner, nom_pieces_ori):

        titulo = f"{_('Blindfold chess')} - {_('Configuration')}"
        icono = Iconos.Ojo()
        extparam = "wblindfold"
        LCDialog.LCDialog.__init__(self, owner, titulo, icono, extparam)

        self.config = BlindfoldConfig(nom_pieces_ori)
        self.nom_pieces_ori = nom_pieces_ori

        lb_white = Controles.LB(self, _("White")).set_font_type(peso=75, puntos=10)
        lb_black = Controles.LB(self, _("Black")).set_font_type(peso=75, puntos=10)

        self.dicWidgets = collections.OrderedDict()
        self.dicImgs = {}

        li_options = (
            (_("Hide"), HIDE),
            (_("Color"), GREY),
            (_("Checker"), CHECKER),
            (_("Show"), SHOW),
            (f"{_('Show')} 2%", TRANSPARENT_2),
            (f"{_('Show')} 5%", TRANSPARENT_5),
            (f"{_('Show')} 10%", TRANSPARENT_10),
            (f"{_('Show')} 30%", TRANSPARENT_30),
            (f"{_('Show')} 50%", TRANSPARENT_50),
        )
        dic_nom_piezas = TrListas.dic_nom_pieces()

        def haz(xpz):
            tp_w = self.config.dic_pieces[xpz.upper()]
            tp_b = self.config.dic_pieces[xpz]
            xlb_pz_w = Controles.LB(self)
            xcb_pz_w = Controles.CB(self, li_options, tp_w).capture_changes(self.reset)
            xlb_pz = Controles.LB(self, dic_nom_piezas[xpz.upper()]).set_font_type(peso=75, puntos=10)
            xlb_pz_b = Controles.LB(self)
            xcb_pz_b = Controles.CB(self, li_options, tp_b).capture_changes(self.reset)
            self.dicWidgets[xpz] = [
                xlb_pz_w,
                xcb_pz_w,
                xlb_pz,
                xlb_pz_b,
                xcb_pz_b,
                None,
                None,
            ]

        for pz in "kqrbnp":
            haz(pz)

        bt_all_w = Controles.PB(self, _("All White"), self.all_white, plano=False)
        self.cbAll = Controles.CB(self, li_options, HIDE)
        bt_all_b = Controles.PB(self, _("All Black"), self.all_black, plano=False)

        bt_swap = Controles.PB(self, _("Swap"), self.swap, plano=False)

        tb = QTDialogs.LCTB(self)
        tb.new(_("Save"), Iconos.Grabar(), self.grabar)
        tb.new(_("Cancel"), Iconos.Cancelar(), self.cancelar)
        tb.new(_("Configurations"), Iconos.Opciones(), self.configurations)

        ly = Colocacion.G()
        ly.controlc(lb_white, 0, 1).controlc(lb_black, 0, 3)
        row = 1
        for pz in "kqrbnp":
            lb_pz_w, cb_pz_w, lb_pz, lb_pz_b, cb_pz_b, tipo_w, tipo_b = self.dicWidgets[pz]
            ly.control(cb_pz_w, row, 0)
            ly.controlc(lb_pz_w, row, 1)
            ly.controlc(lb_pz, row, 2)
            ly.controlc(lb_pz_b, row, 3)
            ly.control(cb_pz_b, row, 4)
            row += 1

        ly.empty_row(row, 20)
        row += 1

        ly.controld(bt_all_w, row, 0, 1, 2)
        ly.control(self.cbAll, row, 2)
        ly.control(bt_all_b, row, 3, 1, 2)
        ly.controlc(bt_swap, row + 1, 0, 1, 5)
        ly.margen(20)

        layout = Colocacion.V().control(tb).otro(ly)

        self.setLayout(layout)

        self.reset()

    def closeEvent(self, event):
        self.save_video()

    def grabar(self):
        self.save_video()
        self.config.save()
        self.accept()

    def cancelar(self):
        self.save_video()
        self.reject()

    def configurations(self):
        menu = QTDialogs.LCMenu(self)
        li_saved = self.config.list_saved()
        for name in li_saved:
            menu.opcion((True, name), name, Iconos.PuntoAzul())
        menu.separador()
        menu.opcion((True, None), _("Save current configuration"), Iconos.PuntoVerde())
        if li_saved:
            menu.separador()
            menudel = menu.submenu(_("Remove"), Iconos.Delete())
            for name in li_saved:
                menudel.opcion((False, name), name, Iconos.PuntoNegro())

        resp = menu.lanza()
        if resp is None:
            return

        si, cual = resp

        if si:
            if cual:
                dpz = self.config.saved(cual)
                for pz in "kqrbnp":
                    lb_pz_w, cb_pz_w, lb_pz, lb_pz_b, cb_pz_b, tipo_w, tipo_b = self.dicWidgets[pz]
                    cb_pz_w.set_value(dpz[pz.upper()])
                    cb_pz_b.set_value(dpz[pz])
                self.reset()
            else:
                li_gen = [(None, None), (f"{_('Name')}:", "")]

                resultado = FormLayout.fedit(
                    li_gen,
                    title=_("Save current configuration"),
                    parent=self,
                    minimum_width=460,
                    icon=Iconos.TutorialesCrear(),
                )
                if resultado is None:
                    return

                accion, li_resp = resultado
                name = li_resp[0].strip()
                if not name:
                    return
                self.config.add_current(name)
        else:
            self.config.remove(cual)

    def all_white(self):
        tp = self.cbAll.valor()
        for pzB in "rnbqkp":
            lb_pz_w, cb_pz_w, lb_pz, lb_pz_b, cb_pz_b, tipo_w, tipo_b = self.dicWidgets[pzB]
            cb_pz_w.set_value(tp)
        self.reset()

    def all_black(self):
        tp = self.cbAll.valor()
        for pzB in "rnbqkp":
            lb_pz_w, cb_pz_w, lb_pz, lb_pz_b, cb_pz_b, tipo_w, tipo_b = self.dicWidgets[pzB]
            cb_pz_b.set_value(tp)
        self.reset()

    def swap(self):
        for pzB in "rnbqkp":
            lb_pz_w, cb_pz_w, lb_pz, lb_pz_b, cb_pz_b, tipo_w, tipo_b = self.dicWidgets[pzB]
            tp_b = cb_pz_b.valor()
            tp_w = cb_pz_w.valor()
            cb_pz_b.set_value(tp_w)
            cb_pz_w.set_value(tp_b)
        self.reset()

    def reset(self):
        for pzB in "kqrbnp":
            lb_pz_w, cb_pz_w, lb_pz, lb_pz_b, cb_pz_b, tipo_w, tipo_b = self.dicWidgets[pzB]
            tipo_nv = cb_pz_w.valor()
            if tipo_w != tipo_nv:
                pz_w = pzB.upper()
                self.config.dic_pieces[pz_w] = tipo_nv
                self.dicWidgets[pzB][5] = tipo_nv  # tiene que ser pzB que esta en misnusculas
                fich = self.config.base_file(pzB, True)
                if fich in self.dicImgs:
                    pm = self.dicImgs[fich]
                else:
                    pm = QTDialogs.fsvg2pm(fich, 32)
                    self.dicImgs[fich] = pm
                lb_pz_w.put_image(pm)
            tipo_nv = cb_pz_b.valor()
            if tipo_b != tipo_nv:
                self.config.dic_pieces[pzB] = tipo_nv
                self.dicWidgets[pzB][6] = tipo_nv
                fich = self.config.base_file(pzB, False)
                if fich in self.dicImgs:
                    pm = self.dicImgs[fich]
                else:
                    pm = QTDialogs.fsvg2pm(fich, 32)
                    self.dicImgs[fich] = pm
                lb_pz_b.put_image(pm)
