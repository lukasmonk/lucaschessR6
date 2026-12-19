import math
import os
import time

import FasterCode
from PySide6 import QtCore, QtWidgets

import Code
from Code.Base import Game, Position
from Code.Base.Constantes import (
    BLACK,
    CALCWEIGHT_NUMGAMES,
    CALCWEIGHT_NUMGAMES_SCORE,
    CALCWEIGHT_SCORE,
    FEN_INITIAL,
    WHITE,
)
from Code.Databases import DBgames
from Code.QT import Colocacion, Controles, FormLayout, Iconos, QTDialogs, QTMessages, QTProgressBars, QTUtils, \
    SelectFiles
from Code.SQL import UtilSQL
from Code.Z import Util


class WExportarPGN(QtWidgets.QDialog):
    def __init__(self, parent, path_white, path_black):
        QtWidgets.QDialog.__init__(self, parent)

        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose, True)

        self.setWindowFlags(
            QtCore.Qt.WindowType.WindowCloseButtonHint
            | QtCore.Qt.WindowType.Dialog
            | QtCore.Qt.WindowType.WindowTitleHint
        )

        self.setWindowTitle(f"{_('Export')} - {_('PGN')}")
        self.setWindowIcon(Iconos.Board())
        self.fontB = f = Controles.FontType(puntos=14)

        self._is_canceled = False

        lb_file = Controles.LB(self, f"{_('File')}: {os.path.basename(path_white)}").set_font(f)
        lb_positions = Controles.LB(self, f"{_('Positions')}:").set_font(f)
        self.lb_positions_white = Controles.LB(self, "0").set_font(f)
        ly_positions = Colocacion.H().control(lb_positions).control(self.lb_positions_white).margen(0)
        self.lb_games_white = Controles.LB(self, f"{_('Games')}:").set_font(f)
        self.lb_games_white_number = Controles.LB(self, "").set_font(f)
        ly_games = Colocacion.H().control(self.lb_games_white).control(self.lb_games_white_number).margen(0)
        ly = Colocacion.V().control(lb_file).otro(ly_positions).otro(ly_games)
        gb_white = Controles.GB(self, _("White"), ly)
        Code.configuration.set_property(gb_white, "1")

        lb_file = Controles.LB(self, f"{_('File')}: {os.path.basename(path_black)}").set_font(f)
        lb_positions = Controles.LB(self, f"{_('Positions')}:").set_font(f)
        self.lb_positions_black = Controles.LB(self, "0").set_font(f)
        ly_positions = Colocacion.H().control(lb_positions).control(self.lb_positions_black).margen(0)
        self.lb_games_black = Controles.LB(self, f"{_('Games')}:").set_font(f)
        self.lb_games_black_number = Controles.LB(self, "").set_font(f)
        ly_games = Colocacion.H().control(self.lb_games_black).control(self.lb_games_black_number).margen(0)
        ly = Colocacion.V().control(lb_file).otro(ly_positions).otro(ly_games)
        gb_black = Controles.GB(self, _("Black"), ly)
        Code.configuration.set_property(gb_black, "1")

        ly_datos = Colocacion.H().control(gb_white).control(gb_black)

        self.bt_cancel_continue = Controles.PB(self, _("Cancel"), self.cancelar, plano=False).set_icono(Iconos.Delete())
        ly_control = Colocacion.H().relleno().control(self.bt_cancel_continue)

        layout = Colocacion.V().otro(ly_datos).otro(ly_control)

        self.setLayout(layout)

        self.lb_positions = None
        self.lb_games = None

    def set_side(self, side):
        self.lb_positions = self.lb_positions_white if side == WHITE else self.lb_positions_black
        self.lb_games = self.lb_games_white_number if side == WHITE else self.lb_games_black_number

    def set_positions(self, num):
        self.lb_positions.setText(f"{num:,}".replace(",", "."))
        QTUtils.refresh_gui()

    def set_games(self, num):
        self.lb_games.setText(f"{num:,}".replace(",", "."))
        QTUtils.refresh_gui()

    def cancelar(self):
        self._is_canceled = True
        self.pon_continue()

    def is_canceled(self):
        return self._is_canceled

    def pon_saving(self):
        self.bt_cancel_continue.setEnabled(True)
        self.bt_cancel_continue.set_text(_("Saving..."))
        self.bt_cancel_continue.set_font(self.fontB)
        self.bt_cancel_continue.set_icono(Iconos.Grabar())
        QTUtils.refresh_gui()

    def pon_cancel(self):
        self.bt_cancel_continue.setEnabled(True)
        self.bt_cancel_continue.set_text(_("Cancel"))
        self.bt_cancel_continue.set_font(self.fontB)
        self.bt_cancel_continue.set_icono(Iconos.Delete())
        QTUtils.refresh_gui()

    def pon_continue(self):
        self.bt_cancel_continue.setEnabled(True)
        self.bt_cancel_continue.set_text(_("Continue"))
        self.bt_cancel_continue.to_connect(self.continuar)
        self.bt_cancel_continue.set_font(self.fontB)
        self.bt_cancel_continue.set_icono(Iconos.Aceptar())
        QTUtils.refresh_gui()

    def continuar(self):
        self.accept()


class PolyglotExport:
    def __init__(self, wpolyglot):
        self.wpolyglot = wpolyglot
        self.configuration = wpolyglot.configuration

    @property
    def db_entries(self):
        return self.wpolyglot.db_entries

    def export(self):
        menu = QTDialogs.LCMenu(self.wpolyglot)
        menu.separador()
        menu.opcion("polyglot", _("Polyglot book"), Iconos.BinBook())
        menu.separador()
        menu.opcion("pgn", _("PGN"), Iconos.Board())
        menu.separador()
        resp = menu.lanza()
        if resp == "pgn":
            self.export_pgn()
        elif resp == "polyglot":
            self.export_polyglot()

    def export_polyglot(self):
        resp = self.export_polyglot_config()
        if resp is None:
            return
        path_bin, uniform = resp
        self.export_create_polyglot(path_bin, uniform)

    def export_polyglot_config(self):
        return export_polyglot_config(self.wpolyglot, self.configuration, f"{self.wpolyglot.title}.bin")

    def export_create_polyglot(self, path_bin, uniform):
        total = len(self.db_entries)

        bp = QTProgressBars.ProgressBarSimple(self.wpolyglot, _("Create book"), os.path.basename(path_bin), total)
        wpoly = FasterCode.PolyglotWriter(path_bin)

        bp.mostrar()
        li_current = []
        key_current = 0

        def save():
            if not li_current:
                return

            merged = {}
            changed = False
            for xentry in li_current:
                pv = xentry.pv()
                if pv in merged:
                    merged[pv].weight += xentry.weight
                    merged[pv].score += xentry.score
                    changed = True
                else:
                    merged[pv] = xentry
            if changed:
                li_current[:] = list(merged.values())

            factor = None
            if not uniform:
                weight_max = max(xentry.weight for xentry in li_current)
                if weight_max >= 32767:
                    factor = 32767 / weight_max
                li_current.sort(key=lambda x: x.weight, reverse=True)
            for xentry in li_current:
                if xentry.weight > 0:
                    if uniform:
                        xentry.weight = 100
                    elif factor:
                        xentry.weight = max(int(factor * xentry.weight), 1)
                    xentry.score = min(xentry.score, 32767)
                    xentry.depth = min(xentry.depth, 255)
                    xentry.learn = min(xentry.learn, 255)
                    wpoly.write(xentry)

        cancelled = False
        for entry in self.db_entries.get_all():
            bp.inc()
            if entry is None:
                break
            if bp.is_canceled():
                cancelled = True
                break
            if entry.key != key_current:
                save()
                key_current = entry.key
                li_current = [entry]
            else:
                li_current.append(entry)
        save()

        wpoly.close()
        bp.close()
        if not cancelled:
            QTMessages.message_bold(self.wpolyglot, f"{_('Saved')}\n{path_bin}")

    def export_pgn(self):
        dir_salvados = Code.configuration.pgn_folder()
        path = SelectFiles.save_file(self.wpolyglot, _("File to save"), dir_salvados, "pgn", False)
        if not path:
            return
        folder = os.path.dirname(path)
        Code.configuration.save_pgn_folder(folder)

        path_white = f"{path[:-4]}_White.pgn"
        path_black = f"{path[:-4]}_Black.pgn"

        wexport = WExportarPGN(self.wpolyglot, path_white, path_black)
        wexport.show()
        QTUtils.refresh_gui()

        game = Game.Game()
        game.set_tag("Event", self.wpolyglot.title)

        control = [time.monotonic() + 0.8, 0]

        for side in (WHITE, BLACK):
            control[1] = 0
            wexport.set_side(side)
            wexport.pon_cancel()
            if wexport.is_canceled():
                break
            with UtilSQL.ListSQLBig(Code.configuration.temporary_file("sqlite")) as dblist:
                current_path = path_white if side == WHITE else path_black

                st_hash = set()
                st_fenm2 = set()

                control[0] = time.monotonic()

                def add_lipv(li_pv):
                    spv = " ".join(li_pv)
                    h = Util.md5_lc(spv)
                    if h in st_hash:
                        return
                    st_hash.add(h)

                    dblist.append(spv)
                    if time.monotonic() - control[0] > 1.0:
                        wexport.set_positions(control[1])
                        control[0] = time.monotonic()

                def is_already_fen(fen):
                    fenm2 = FasterCode.fen_fenm2(fen)
                    if fenm2 in st_fenm2:
                        return True
                    st_fenm2.add(fenm2)
                    return wexport.is_canceled()

                def add_entries(fen, li_pv):
                    if is_already_fen(fen):
                        return

                    li = self.db_entries.get_entries(fen)
                    if li:
                        # entry.rowid, entry.move, entry.weight, entry.score, entry.depth, entry.learn
                        for entry in li:
                            control[1] += 1
                            FasterCode.set_fen(fen)
                            li_pv_tmp = li_pv[:]
                            move = entry.pv()
                            li_pv_tmp.append(move)
                            FasterCode.make_move(move)
                            add_moves(FasterCode.get_fen(), li_pv_tmp)

                def add_moves(fen, li_pv):
                    if is_already_fen(fen):
                        return

                    if li_pv:
                        add_lipv(li_pv)
                    FasterCode.set_fen(fen)
                    li_moves = FasterCode.get_exmoves()
                    if li_moves:
                        for imove in li_moves:
                            FasterCode.set_fen(fen)
                            li_pv_tmp = li_pv[:]
                            move = imove.move()
                            li_pv_tmp.append(move)
                            FasterCode.make_move(move)
                            add_entries(FasterCode.get_fen(), li_pv_tmp)

                if side == WHITE:
                    add_entries(FEN_INITIAL, [])
                else:
                    add_moves(FEN_INITIAL, [])

                if not wexport.is_canceled():
                    wexport.set_positions(control[1])
                    previo = ""
                    with open(current_path, "at", encoding="utf-8") as q:
                        wexport.pon_saving()
                        result = "1-0" if side == WHITE else "0-1"
                        num_games = 0
                        control[0] = time.monotonic() + 0.8
                        for pv in dblist.lista(True):
                            if not previo.startswith(pv):
                                previo = pv
                                game = Game.Game()
                                game.set_tag("Event", self.wpolyglot.title)
                                game.set_tag("Result", result)
                                game.read_pv(pv)
                                q.write(f"{game.pgn()}\n\n\n")
                                num_games += 1
                                if time.monotonic() - control[0] > 1.0:
                                    control[0] = time.monotonic()
                                    wexport.set_games(num_games)
                                if wexport.is_canceled():
                                    break
                        wexport.set_games(num_games)

        wexport.pon_continue()


class PolyglotImport:
    def __init__(self, wpolyglot):
        self.wpolyglot = wpolyglot
        self.configuration = wpolyglot.configuration

    @property
    def db_entries(self):
        return self.wpolyglot.db_entries

    def importar(self):
        menu = QTDialogs.LCMenu(self.wpolyglot)
        menu.opcion("pgn", _("PGN"), Iconos.Board())
        menu.separador()
        menu.opcion("database", _("Database"), Iconos.Databases())
        menu.separador()
        menu.opcion("polyglot", _("Polyglot book"), Iconos.BinBook())
        menu.separador()
        resp = menu.lanza()
        if resp == "pgn":
            self.import_pgn()
        elif resp == "database":
            self.import_db()
        elif resp == "polyglot":
            self.import_polyglot()

    def menu_collisions(self):
        menu = QTDialogs.LCMenu(self.wpolyglot)
        menu.opcion(
            "",
            _("What to do in case of collisions"),
            is_disabled=True,
            font_type=Controles.FontType(peso=700),
        )
        menu.separador()
        menu.opcion("replace", _("Replace"), Iconos.Recuperar())
        menu.separador()
        menu.opcion("add", _("Add"), Iconos.Mas())
        menu.separador()
        menu.opcion("discard", _("Discard"), Iconos.Menos())
        return menu.lanza()

    def import_polyglot(self):
        dic = self.configuration.read_variables("POLYGLOT_IMPORT")

        folder = dic.get("FOLDER_BIN", "")

        path_bin = SelectFiles.read_file(self.wpolyglot, folder, "bin", titulo=_("Polyglot bin file name"))
        if not path_bin:
            return

        dic["FOLDER_BIN"] = os.path.dirname(path_bin)
        self.configuration.write_variables("POLYGLOT_IMPORT", dic)

        total = Util.filesize(path_bin) // 16
        if total <= 0:
            return

        collisions = "replace"
        if len(self.db_entries) > 0:
            collisions = self.menu_collisions()
            if not collisions:
                return

        bp = QTProgressBars.ProgressBarSimple(self.wpolyglot, _("Import"), os.path.basename(path_bin), total)

        pol_import = FasterCode.Polyglot(path_bin)
        canceled = False
        for entry in pol_import:
            bp.inc()
            if bp.is_canceled():
                canceled = True
                break
            self.db_entries.replace_entry(entry, collisions)
        if not canceled:
            self.db_entries.commit()
        pol_import.close()
        bp.close()
        if not canceled:
            QTMessages.message_bold(self.wpolyglot, f"{_('Imported')}\n{path_bin}")
        self.wpolyglot.set_position(self.wpolyglot.position, False)

    def import_polyglot_config(self, titulo):
        return import_polyglot_config(self.wpolyglot, self.configuration, titulo, True)

    def import_db(self):
        path_db = QTDialogs.select_db(self.wpolyglot, self.configuration, True, False)
        if not path_db:
            return

        titulo = f"{_('Import')} {os.path.basename(path_db)}"
        resp = self.import_polyglot_config(titulo)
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
            collisions,
        ) = resp

        db = UtilSQL.DictBig()

        def fadd(keymove, count, pts_add):
            num, pts = db.get(keymove, (0, 0))
            num += count
            pts += pts_add
            db[keymove] = num, pts

        dltmp = ImportarPGNDB(self.wpolyglot, os.path.basename(path_db))
        dltmp.show()
        db_games = DBgames.DBgames(path_db)

        ok = add_db(
            db_games,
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
        if not ok:
            db.close()
            db_games.close()
            return

        self.merge(db, min_games, min_score, calc_weight, save_score, collisions)

    def import_pgn(self):
        li_path_pgn = SelectFiles.select_pgns(self.wpolyglot)
        if not li_path_pgn:
            return
        pgns = ",".join(os.path.basename(path) for path in li_path_pgn)
        titulo = f"{_('Import')} {len(li_path_pgn)} {_('PGN')} = {pgns}"
        resp = self.import_polyglot_config(titulo)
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
            collisions,
        ) = resp

        db = UtilSQL.DictBig()
        for path_pgn in li_path_pgn:

            def fadd(keymove, count, pts_add):
                num, pts = db.get(keymove, (0, 0))
                num += count
                pts += pts_add
                db[keymove] = num, pts

            dltmp = ImportarPGNDB(self.wpolyglot, os.path.basename(path_pgn))
            dltmp.show()
            ok = self.add_pgn(
                path_pgn,
                plies,
                in_opening,
                st_results,
                st_side,
                li_players,
                ru.encode(),
                time.monotonic,
                0.1,
                dltmp.dispatch,
                fadd,
            )
            dltmp.close()
            if not ok:
                db.close()
                return

        self.merge(db, min_games, min_score, calc_weight, save_score, collisions)

    @staticmethod
    def add_pgn(
            path_pgn,
            plies,
            in_opening,
            st_results,
            st_side,
            li_players,
            bunknown_convert,
            ftime,
            time_dispatch,
            dispatch,
            fadd,
    ):
        time_prev = ftime()
        cancelled = False
        bfen_inicial = FEN_INITIAL.encode()
        # accumulator: keymove -> (count, pts_sum)
        acc = {}

        def flush_acc():
            if not acc:
                return
            for k, (ct, p) in acc.items():
                fadd(k, ct, p)
            acc.clear()

        with FasterCode.PGNreader(path_pgn, plies) as fpgn:
            bsize = fpgn.size
            dispatch(True, bsize, 0)
            num_games = 0
            for body, raw, pv, liFens, bdCab, bdCablwr, btell in fpgn:
                if len(liFens) == 0:
                    continue

                if (ftime() - time_prev) >= time_dispatch:
                    time_prev = ftime()
                    # flush buffered updates before UI dispatch/check
                    flush_acc()
                    if not dispatch(False, btell, num_games):
                        cancelled = True
                        break

                result = bdCab.get(b"RESULT", b"*")
                if result == b"*":
                    result = bunknown_convert
                if result not in st_results:
                    continue

                if result == b"1-0":
                    pw = 2
                    pb = 0
                elif result == b"0-1":
                    pw = 0
                    pb = 2
                else:  # if result == b"1/2-1/2":
                    pw = 1
                    pb = 1

                if li_players:
                    white = bdCab.get(b"WHITE", b"").decode("utf-8").upper()
                    black = bdCab.get(b"BLACK", b"").decode("utf-8").upper()
                    ok_white = test_players(li_players, white)
                    ok_black = test_players(li_players, black)
                else:
                    ok_black = ok_white = True

                if b"FEN" in bdCab:
                    bfen0 = bdCab[b"FEN"]
                else:
                    bfen0 = bfen_inicial
                lipv = pv.split(" ")
                is_white = b" w" in bfen0
                for pos, bfen in enumerate(liFens):
                    if in_opening and not Position.fen_in_opening(bfen.decode()):
                        break
                    ok = (is_white in st_side) and (ok_white if is_white else ok_black)
                    if ok:
                        mv = lipv[pos]
                        move = FasterCode.string_movepolyglot(mv)
                        key = FasterCode.hash_polyglot(bfen0)
                        keymove = FasterCode.keymove_str(key, move)
                        pt = pw if is_white else pb
                        # accumulate
                        c, s = acc.get(keymove, (0, 0))
                        acc[keymove] = (c + 1, s + pt)
                        # flush if buffer grows too large
                        if len(acc) > 5000:
                            flush_acc()

                    is_white = not is_white
                    bfen0 = bfen

                num_games += 1

            # final flush after reading file
            flush_acc()

        return not cancelled

    def merge(self, db, min_games, min_score, calc_weight, save_score, collisions):
        with QTMessages.one_moment_please(self.wpolyglot, _("Saving...")):
            g_nueva = iter(fuente_dbbig(db, min_games, min_score, calc_weight, save_score))

            for n_key, dic_data in g_nueva:
                if n_key is None:
                    break
                for move, entry in dic_data.items():
                    self.db_entries.replace_entry(entry, collisions)
            db.close()

            self.wpolyglot.set_position(self.wpolyglot.position, False)


class ImportarPGNDB(QtWidgets.QDialog):
    def __init__(self, parent, titulo):
        QtWidgets.QDialog.__init__(self, parent)

        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose, True)

        self.setWindowFlags(
            QtCore.Qt.WindowType.WindowCloseButtonHint
            | QtCore.Qt.WindowType.Dialog
            | QtCore.Qt.WindowType.WindowTitleHint
        )

        self._is_canceled = False

        self.setWindowTitle(titulo)
        self.setWindowIcon(Iconos.Import8())
        self.fontB = Controles.FontType(puntos=10, peso=75)

        self.lbgames_readed = Controles.LB(self).set_font(self.fontB)

        self.bp = QtWidgets.QProgressBar()
        self.bp.setFont(self.fontB)

        self.lb_previsto = Controles.LB(self)
        self.li_times = []
        self.time_inicial = None
        self.invalid_prevision = True
        self.total = None

        self.bt_cancelar = Controles.PB(self, _("Cancel"), self.cancelar, plano=False).set_icono(Iconos.Delete())

        ly_bt = Colocacion.H().relleno().control(self.bt_cancelar)

        layout = Colocacion.V()
        layout.control(self.lbgames_readed)
        layout.control(self.bp)
        layout.control(self.lb_previsto)
        layout.espacio(20)
        layout.otro(ly_bt)

        self.setLayout(layout)

        self.setMinimumWidth(480)

    def test_invalid_prevision(self):
        if len(self.li_times) < 5:
            return
        ntm = len(self.li_times[-5:])
        media = 0.0
        for tm in self.li_times:
            media += tm
        media /= ntm
        sdev = 0
        for tm in self.li_times:
            sdev += (tm - media) ** 2
        sdev = math.sqrt(sdev / (ntm - 1))

        if sdev < media / 10:
            self.invalid_prevision = False

    def cancelar(self):
        self._is_canceled = True

    def is_canceled(self):
        return self._is_canceled

    def dispatch(self, is_total, valor, num_games):
        if is_total:
            self.bp.setRange(0, 100)
            self.time_inicial = time.monotonic()
            self.total = valor
        elif valor > 0 and self.total > 0:
            porc_valor = valor * 100 / self.total
            self.bp.setValue(porc_valor)
            self.lbgames_readed.set_text("%s: %d" % (_("Games read"), num_games))
            tm = time.monotonic() - self.time_inicial

            tm1 = tm / valor
            if self.invalid_prevision:
                self.li_times.append(tm1)
                self.test_invalid_prevision()
            else:
                previsto = int(tm1 * (self.total - valor))
                time_message = QTMessages.time_message(previsto)
                self.lb_previsto.set_text(f"{_('Pending time')}: {time_message}")

        QTUtils.refresh_gui()
        return not self._is_canceled


def fuente_dbbig(db, min_games, min_score, calc_weight, save_score):
    db_iter = iter(db.items())
    current_key = None
    dic = None

    def pasa_filtro(dic_act):
        li = []
        max_weight = 0
        for imove, (num, suma) in dic_act.items():
            if (num < min_games) or ((suma / num) < (min_score / 50)):
                li.append(imove)
            elif suma > max_weight:
                max_weight = suma
        if len(li) > 0:
            if len(li) == len(dic_act):
                return False
            for imove in li:
                del dic_act[imove]
        if max_weight > 32767:
            factor = max_weight / 32767
            for imove, (num, suma) in dic.items():
                dic_act[imove] = (
                    int(round(num / factor, 0)),
                    int(round(suma / factor, 0)),
                )
        return True

    def dic_entry(xkey, dic_act):
        d = {}
        for imove, (num, xsum) in dic_act.items():
            e = FasterCode.Entry()
            e.key = xkey
            e.move = imove
            score = (xsum / num) / 2.0 if num > 0.0 else 0.0
            if calc_weight == CALCWEIGHT_NUMGAMES:
                e.weight = num
            elif calc_weight == CALCWEIGHT_NUMGAMES_SCORE:
                e.weight = int(xsum * score)
            else:
                e.weight = int(score * 10_000)
            if save_score:
                e.score = int(score * 10_000)
            d[imove] = e
        return d

    while True:
        k, v = next(db_iter, (None, None))
        if k is None:
            break
        key, move = FasterCode.str_keymove(k)
        if key != current_key:
            if current_key is not None and pasa_filtro(dic):
                yield current_key, dic_entry(current_key, dic)
            current_key = key
            dic = {}
        dic[move] = v
    if current_key is not None:
        if pasa_filtro(dic):
            yield current_key, dic_entry(current_key, dic)

    yield None, None


def create_bin_from_dbbig(owner, path_bin, db, min_games, min_score, calc_weight, save_score, uniform):
    g_nueva = iter(fuente_dbbig(db, min_games, min_score, calc_weight, save_score))

    with QTMessages.one_moment_please(owner, _("Saving...")):
        wpoly = FasterCode.PolyglotWriter(path_bin)

        for n_key, dic_data in g_nueva:
            if n_key is not None:
                li = list(dic_data.keys())
                li.sort(key=lambda x: dic_data[x].weight, reverse=True)
                weight = 0
                if uniform:
                    s = 0
                    n = 0
                    for imv in li:
                        ent = dic_data[imv]
                        if ent.weight > 0:
                            s += ent.weight
                            n += 1
                    if n == 0:
                        continue
                    weight = s // n

                for imv in li:
                    ent = dic_data[imv]
                    if ent.weight > 0:
                        if uniform:
                            ent.weight = weight
                        wpoly.write(ent)

        wpoly.close()

    QTMessages.message_bold(owner, f"{_('Saved')}\n{path_bin}")


def import_polyglot_config(owner, configuration, titulo, with_collisions):
    key = "POLYGLOT_IMPORT"
    dic = configuration.read_variables(key)

    form = FormLayout.FormLayout(owner, titulo, Iconos.Import8(), minimum_width=440)
    form.line()
    form.spinbox(_("Maximum movements"), 1, 999, 60, dic.get("PLIES", 50))
    form.checkbox(_("Only in the opening phase"), dic.get("IN_OPENING", False))
    form.edit(_("Only the following players"), dic.get("PLAYERS", ""))
    form.apart_simple_np(
        "&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<small>%s</small>"
        % _("(You can add multiple aliases separated by ; and wildcards with *)")
    )
    form.line()
    li_options = (
        (f"{_('White')} + {_('Black')}", {True, False}),
        (_("White"), {True}),
        (_("Black"), {False}),
    )
    form.combobox(_("Side to include"), li_options, dic.get("SIDE", {True, False}))
    form.line()

    form.apart_simple(_("Include games when result is"))
    form.checkbox("1-0", dic.get("1-0", True))
    form.checkbox("0-1", dic.get("0-1", True))
    form.checkbox("1/2-1/2", dic.get("1/2-1/2", True))
    li_options = (
        (_("Discard"), ""),
        ("1-0", "1-0"),
        ("0-1", "0-1"),
        ("1/2-1/2", "1/2-1/2"),
    )
    form.combobox(f"{_('Unknown result')} {_('convert to')}", li_options, dic.get("*", ""))
    form.line()

    form.spinbox(_("Minimum number of games"), 1, 999999, 50, dic.get("MINGAMES", 3))
    form.spinbox(f"{_('Minimum score')} (0-100)", 0, 100, 50, dic.get("MINSCORE", 0))
    form.line()

    li_options = (
        (_("Number of games"), CALCWEIGHT_NUMGAMES),
        (f"{_('Number of games')} * {_('Score')}", CALCWEIGHT_NUMGAMES_SCORE),
        (f"{_('Score')}% * 100", CALCWEIGHT_SCORE),
    )
    form.combobox(
        _("Calculation of the weight"),
        li_options,
        dic.get("CALCWEIGHT", CALCWEIGHT_NUMGAMES),
    )
    form.line()
    form.checkbox(_("Save score"), dic.get("SAVESCORE", False))
    form.line()

    collisions = dic.get("COLLISIONS", "replace")
    if with_collisions:
        li_options = (
            (_("Replace"), "replace"),
            (_("Add"), "add"),
            (_("Discard"), "discard"),
        )
        form.combobox(_("What to do in case of collisions"), li_options, collisions)

    resultado = form.run()

    if not resultado:
        return None
    accion, resp = resultado
    if with_collisions:
        (
            plies,
            in_opening,
            players,
            st_side,
            r1_0,
            r0_1,
            r1_1,
            ru,
            min_games,
            min_score,
            calc_weight,
            save_score,
            collisions,
        ) = resp
    else:
        (
            plies,
            in_opening,
            players,
            st_side,
            r1_0,
            r0_1,
            r1_1,
            ru,
            min_games,
            min_score,
            calc_weight,
            save_score,
        ) = resp
    if not (r1_0 or r0_1 or r1_1 or ru != ""):
        return None

    st_results = set()
    if r1_0:
        st_results.add(b"1-0")
    if r1_1:
        st_results.add(b"1/2-1/2")
    if r0_1:
        st_results.add(b"0-1")
    if ru != "":
        st_results.add(b"*")

    dic["PLIES"] = plies
    dic["IN_OPENING"] = in_opening
    dic["PLAYERS"] = players
    dic["SIDE"] = st_side
    dic["1-0"] = r1_0
    dic["0-1"] = r0_1
    dic["1/2-1/2"] = r1_1
    dic["*"] = ru
    dic["MINGAMES"] = min_games
    dic["MINSCORE"] = min_score
    dic["CALCWEIGHT"] = calc_weight
    dic["SAVESCORE"] = save_score
    dic["COLLISIONS"] = collisions
    configuration.write_variables(key, dic)

    if players:
        li_players = list(player.upper().strip() for player in players.split(";"))
    else:
        li_players = None

    if with_collisions:
        return (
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
            collisions,
        )
    else:
        return (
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
        )


def export_polyglot_config(owner, configuration, file_nom_def):
    dic = configuration.read_variables("POLYGLOT_EXPORT")
    form = FormLayout.FormLayout(owner, _("Export to"), Iconos.Export8(), minimum_width=440)
    form.separador()

    folder = dic.get("FOLDER", Code.configuration.paths.folder_userdata())
    file_def = os.path.realpath(Util.opj(folder, file_nom_def))
    form.file(_("Polyglot book"), "bin", True, file_def)
    form.separador()
    form.checkbox(_("Uniform distribution"), dic.get("UNIFORM", False))
    form.separador()

    resultado = form.run()

    if not resultado:
        return None
    accion, resp = resultado
    path_bin, uniform = resp
    if not path_bin:
        return None

    dic["FOLDER"] = os.path.dirname(path_bin)
    dic["UNIFORM"] = uniform
    configuration.write_variables("POLYGLOT_EXPORT", dic)

    path_bin = os.path.realpath(path_bin)
    if Util.exist_file(path_bin):
        yn = QTMessages.question_withcancel(
            owner,
            _X(
                _("The file %1 already exists, what do you want to do?"),
                os.path.basename(path_bin),
            ),
            si=_("Overwrite"),
            no=_("Choose another"),
        )
        if yn is None:
            return None
        if not yn:
            return export_polyglot_config(owner, configuration, os.path.basename(path_bin))

    return path_bin, uniform


def test_players(li_players, player) -> bool:
    if not li_players:
        return True
    if player is None:
        return False
    player = player.upper()
    ok = False
    for ref_player in li_players:
        is_end = ref_player.endswith("*")
        is_start = ref_player.startswith("*")
        ref_player = ref_player.replace("*", "").strip().upper()
        if is_start:
            if player.endswith(ref_player):
                ok = True
            elif is_end:  # form para poner si_a y si_z
                ok = ref_player in player
        elif is_end:
            if player.startswith(ref_player):
                ok = True
        elif ref_player == player:
            ok = True
        if ok:
            break
    return ok


def add_db(
        db,
        plies,
        in_opening,
        st_results,
        st_side,
        li_players,
        unknown_convert,
        dispatch,
        fadd,
):
    time_prev = time.monotonic()
    cancelled = False
    st_results = {x.decode() for x in st_results}
    # accumulator: keymove -> (count, pts_sum)
    acc = {}

    def flush_acc():
        if not acc:
            return
        for k, (ct, p) in acc.items():
            fadd(k, ct, p)
        acc.clear()

    dispatch(True, len(db), 0)
    for num_games, (xpv, result, white, black) in enumerate(db.yield_polyglot()):
        if (time.monotonic() - time_prev) >= 0.1:
            time_prev = time.monotonic()
            # flush before updating UI
            flush_acc()
            if not dispatch(False, num_games, num_games):
                cancelled = True
                break
        if result not in st_results:
            continue
        if result == "*":
            result = unknown_convert

        ok_white = test_players(li_players, white)
        ok_black = test_players(li_players, black)

        if not (ok_white or ok_black):
            continue

        if result == "1-0":
            pw = 2
            pb = 0
        elif result == "0-1":
            pw = 0
            pb = 2
        else:  # if result == b"1/2-1/2":
            pw = 1
            pb = 1

        if xpv.startswith("|"):
            nada, fen, xpv = xpv.split("|")
        else:
            fen = FEN_INITIAL
        lipv = FasterCode.xpv_lipv(xpv)[:plies]
        is_white = " w" in fen
        FasterCode.set_fen(fen)
        for mv in lipv:
            ok = (is_white in st_side) and (ok_white if is_white else ok_black)
            if ok:
                move = FasterCode.string_movepolyglot(mv)
                fen = FasterCode.get_fen()
                if in_opening and not Position.fen_in_opening(fen):
                    break
                key = FasterCode.hash_polyglot8(fen)
                keymove = FasterCode.keymove_str(key, move)
                pt = pw if is_white else pb
                c, s = acc.get(keymove, (0, 0))
                acc[keymove] = (c + 1, s + pt)
                if len(acc) > 5000:
                    flush_acc()
            FasterCode.make_move(mv)
            is_white = not is_white

    # final flush
    flush_acc()

    return not cancelled
