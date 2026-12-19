from __future__ import annotations

from PySide6 import QtWidgets

import Code
from Code.Base import Game
from Code.Base.Constantes import (
    GT_PATHTO2000,
    ON_TOOLBAR,
    ST_ENDGAME,
    ST_PLAYING,
    TB_ADVICE,
    TB_CLOSE,
    TB_CONFIG,
    TB_NEXT,
    TB_UTILITIES,
)
from Code.ManagerBase import Manager
from Code.PathTo2000 import TacticsCarousel, Utils2000
from Code.QT import QTMessages, QTUtils

TACTICS_PER_VISIT = 5


class ManagerGasStation(Manager.Manager):
    """Gasolinera: carrusel de tácticas del nivel; al terminar se suman créditos."""

    activity_title = "Energy station"
    tactics_per_visit = TACTICS_PER_VISIT
    campaign = None
    save_callback = None
    carousel: TacticsCarousel.TacticsCarousel | None = None
    game_obj: Game.Game | None = None
    pos_obj: int = 0
    on_exit = None
    reiniciando: bool = False

    def start(self, campaign, save_callback=None, on_exit=None) -> None:
        self.campaign = campaign
        self.save_callback = save_callback
        self.on_exit = on_exit
        self.visit_finished = False
        self.game_type = GT_PATHTO2000
        self.is_competitive = False
        self.is_tutor_enabled = False
        self.main_window.set_activate_tutor(False)

        tactics = campaign.tactic_records

        available_ids = {record_id for record_id, *_ in tactics}
        order_ids = [record_id for record_id in campaign.tactic_order if record_id in available_ids]
        ordered_ids = set(order_ids)
        order_ids.extend(record_id for record_id, *_ in tactics if record_id not in ordered_ids)
        self.carousel = TacticsCarousel.TacticsCarousel.from_tactics(
            tactics,
            campaign.tactic_repetitions,
            order_ids=order_ids,
            visit_limit=self.tactics_per_visit,
        )
        self._show_current()

    def _show_current(self) -> None:
        if self.carousel is None or self.carousel.is_finished():
            self._visit_finished()
            return

        item = self.carousel.current()
        if item is None:
            self._visit_finished()
            return

        self.active_tactic = item
        self.current_tactic_failed = False
        self.current_helps = 0
        # game_obj.save() de la táctica: solución completa con variantes
        self.game_obj = Game.Game()
        self.game_obj.restore(item.game_data)
        self.pos_obj = 0
        self.reiniciando = True
        position = self.game_obj.first_position.copia()
        self.game = Game.Game()
        self.game.set_position(position)

        self.state = ST_PLAYING
        self.human_is_playing = False
        self.is_human_side_white = position.is_white
        self.is_engine_side_white = not self.is_human_side_white

        self.main_window.active_game(True, False)
        self.main_window.remove_hints(True, False)
        self.set_dispatcher(self.player_has_moved_dispatcher)
        self.show_side_indicator(True)
        self.set_position(self.game.last_position)
        self.put_pieces_bottom(self.is_human_side_white)
        self.set_side_indicator(self.is_human_side_white)
        self.pgn_refresh(True)

        self.set_toolbar([TB_CLOSE, TB_ADVICE, TB_CONFIG, TB_UTILITIES])

        label = _SP(self.activity_title) + " — " + self._progress_label()
        if item.repetitions:
            label += f" · {_('Tries')}: {item.repetitions + 1}"
        if item.event:
            if "#" in item.event:
                item.event = f"https://lichess.org/{item.event}"
            label += f"<br>{item.event}"
        self.set_label1(label)
        self.set_label2("")

        QTUtils.refresh_gui()
        self.check_boards_setposition()
        self.state = ST_PLAYING
        self.human_is_playing = True
        self.activate_side(self.is_human_side_white)
        self.reiniciando = False

    def _progress_count(self) -> int:
        return self.carousel.solved_count if self.carousel is not None else 0

    def _progress_label(self) -> str:
        return f"{self._progress_count()}/{self.carousel.visit_limit}"

    def run_action(self, key) -> None:
        if key == TB_CLOSE:
            self.finish_visit(points=self.carousel.total_points_exact() if self.carousel else 0)

        elif key == TB_CONFIG:
            self.configurar(with_sounds=True)

        elif key == TB_UTILITIES:
            self.utilities()

        elif key == TB_ADVICE:
            self.get_help()

        elif key == TB_NEXT:
            self._show_current()

        elif key in self.procesador.li_opciones_inicio:
            self.procesador.run_action(key)

        else:
            self.routine_default(key)

    def _show_tactic_completed(self) -> None:
        toolbar = self.main_window.base.tb
        label = QtWidgets.QLabel(_("Tactic completed"), toolbar)
        label.setStyleSheet("font-size: 20pt; font-weight: bold; padding: 0 12px;")
        toolbar.addWidget(label)

    def get_help(self) -> None:
        if self.carousel is None or self.game_obj is None or self.pos_obj >= len(self.game_obj):
            return
        move_obj = self.game_obj.move(self.pos_obj)
        self._mark_current_tactic_failed()
        if self.state == ST_ENDGAME:
            return
        self.current_helps += 1
        if self.current_helps == 1:
            self.board.mark_position(move_obj.from_sq)
        else:
            self.board.show_arrows_temp([(move_obj.from_sq, move_obj.to_sq, True)])

    def _mark_current_tactic_failed(self) -> None:
        if not self.current_tactic_failed and self.carousel is not None:
            self.carousel.fail_current()
            self._save_tactic_order()
            self.current_tactic_failed = True

    def _handle_invalid_move(self) -> None:
        self._mark_current_tactic_failed()
        if self.state == ST_ENDGAME:
            return
        self.beep_error()
        QTMessages.temporary_message(self.main_window, _("That's not the right move"), 2)
        self.state = ST_PLAYING
        self.human_is_playing = True
        self.activate_side(self.game.last_position.is_white)
        self._advance_after_invalid_move()

    def _advance_after_invalid_move(self) -> None:
        pass

    def player_has_moved_dispatcher(self, from_sq, to_sq, promotion=""):
        move_sel = self.check_human_move(from_sq, to_sq, promotion)
        if not move_sel:
            self._handle_invalid_move()
            return False

        item = getattr(self, "active_tactic", None)
        if item is None or self.carousel is None or self.game_obj is None:
            return False
        if self.pos_obj >= len(self.game_obj):
            return False

        move_obj = self.game_obj.move(self.pos_obj)
        a1h8 = move_sel.movimiento()
        is_main, is_var = move_obj.check_a1h8(a1h8)
        if not is_main and move_sel.is_mate:
            # Mate en 1: se admite sin más
            is_main, is_var = True, False

        if is_var:
            # Movimiento válido (variante), pero el programa sigue su propia línea
            QTMessages.temporary_message(
                self.main_window,
                _("You have selected a correct move, but this line uses another one."),
                2,
                physical_pos=ON_TOOLBAR,
                background="#C3D6E8",
            )
            self.board.show_arrows_temp(
                [
                    (move_sel.from_sq, move_sel.to_sq, False),
                    (move_obj.from_sq, move_obj.to_sq, True),
                ]
            )
            self.state = ST_PLAYING
            self.human_is_playing = True
            self.activate_side(self.game.last_position.is_white)
            return False

        if not is_main:
            self._handle_invalid_move()
            return False

        self.add_move_base(move_sel, True, True)
        self.pos_obj += 1

        while (
            self.pos_obj < len(self.game_obj)
            and not self.game.is_mate()
            and self.game.last_position.is_white != self.is_human_side_white
        ):
            uci = self.game_obj.move(self.pos_obj).movimiento()
            response = Utils2000.solution_move(self.game, uci)
            if response is None:
                QTMessages.message_bold(self.main_window, _("That's not the right move"))
                self.finish_visit(points=self.carousel.total_points_exact())
                return False

            # self.add_move_base(response, False, True, rapidez=3.0)
            self.add_move_base(response, False, True)
            self.pos_obj += 1

        if self.pos_obj >= len(self.game_obj) or self.game.is_mate():
            if not self.current_tactic_failed:
                self.carousel.solve_current()
                self._save_tactic_order()
            self.state = ST_ENDGAME
            self.disable_all()
            self.set_toolbar([TB_CLOSE, TB_CONFIG, TB_UTILITIES, TB_NEXT])
            self._show_tactic_completed()
        else:
            self.state = ST_PLAYING
            self.human_is_playing = True
            self.activate_side(self.game.last_position.is_white)
        return True

    def _save_tactic_order(self) -> None:
        if self.campaign is not None and self.carousel is not None:
            self.campaign.tactic_order = self.carousel.ordered_record_ids()
            if self.save_callback:
                self.save_callback()

    def _visit_finished(self) -> None:
        if self.carousel is None:
            self.finish_visit(points=0)
            return
        exact = self.carousel.total_points_exact()
        points = self.carousel.total_points()
        self.set_label1("")
        self.set_label2("")
        QTMessages.message_bold(
            self.main_window,
            _("Visit finished") + f": {exact:.2f} → {points} {_('points')}",
        )
        self.finish_visit(points=exact)

    def finish_visit(self, points: float) -> None:
        if getattr(self, "visit_finished", False):
            return
        self.visit_finished = True
        points = max(0.0, float(points or 0))
        if self.campaign is not None:
            if points:
                self.campaign.inventory.add_credits(points)
            has_attempts = self.carousel is not None and self.carousel.attempt_count > 0
            if (points or has_attempts) and self.save_callback:
                self.save_callback()
            if points:
                QTMessages.message_bold(
                    self.main_window,
                    _("Energy station") + f": {self.campaign.inventory.credits} {_('credits')}",
                )

        self.state = ST_ENDGAME
        self.disable_all()
        callback = self.on_exit
        self.procesador.start()
        if callback:
            callback()

    def final_x(self) -> bool:
        self.finish_visit(points=self.carousel.total_points_exact() if self.carousel else 0)
        return False

    def end_game(self) -> None:
        self.finish_visit(points=self.carousel.total_points_exact() if self.carousel else 0)


def launch_gas_station(campaign, save_callback=None, on_exit=None) -> None:
    """Arranca la gasolinera en la ventana principal (patrón ManagerTrainPositions)."""
    Code.procesador.manager = ManagerGasStation(Code.procesador)
    Code.procesador.manager.start(campaign, save_callback=save_callback, on_exit=on_exit)
