from __future__ import annotations

from Code.Base import Game
from Code.Base.Constantes import TB_CANCEL, TB_CLOSE, TB_REINIT
from Code.WritingDown.ManagerWritingDown import ManagerWritingDown


def writing_down_task_result(completed: bool, errors: int, max_errors: int) -> bool | None:
    if not completed:
        return None
    return errors <= max_errors


class ManagerTaskWritingDown(ManagerWritingDown):
    def __init__(self, procesador, max_errors, on_result, on_close):
        super().__init__(procesador)
        self.max_errors = max_errors
        self.on_task_result = on_result
        self.on_task_close = on_close
        self.task_result = None
        self.task_closed = False

    def finalizar(self):
        super().finalizar()
        completed = not self.canceled and self.jugada_actual >= self.total_jugadas
        self.task_result = writing_down_task_result(completed, self.errores, self.max_errors)

    def run_action(self, key: str):
        if key == TB_REINIT:
            self.task_result = None
            self.game = Game.Game(first_position=self.game_objetivo.first_position)
            super().start(self.game_objetivo, self.si_blancas_abajo)
        elif key in (TB_CANCEL, TB_CLOSE):
            self._close_task()
        else:
            super().run_action(key)

    def final_x(self):
        self._close_task()
        return False

    def _close_task(self):
        if self.task_closed:
            return
        self.task_closed = True
        self.board.show_coordinates(True)
        self.procesador.start()

        on_result = self.on_task_result
        self.on_task_result = None
        if on_result:
            on_result(self.task_result)

        on_close = self.on_task_close
        self.on_task_close = None
        if on_close:
            on_close()
