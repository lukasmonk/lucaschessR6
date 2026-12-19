from __future__ import annotations

from Code.PathTo2000.Campaign import ACTIVITY_TYPES, PLAY_TYPES, Campaign
from Code.PathTo2000.MoveOutcome import (
    REASON_ILLEGAL_MOVE,
    REASON_INVALID_DESTINATION,
    REASON_NO_CREDITS,
    MoveOutcome,
)


class BoardState:
    ROWS = 8
    COLS = 8

    def __init__(self, campaign: Campaign):
        self.campaign = campaign
        self.current_cell = campaign.current_position
        self.white_exit = campaign.white_exit
        self.black_exit = campaign.black_exit

    @staticmethod
    def _to_row_col(cell_id: int) -> tuple[int, int]:
        return divmod(int(cell_id), 8)

    @staticmethod
    def _to_cell_id(row: int, col: int) -> int:
        return row * 8 + col

    def _can_land(self, cell_id: int) -> bool:
        campaign = self.campaign
        if cell_id in (self.white_exit, self.black_exit):
            return campaign.exit_unlocked()
        return True

    def available_moves(self, from_cell=None, transport=None) -> list[int]:
        origin = self.current_cell if from_cell is None else int(from_cell)
        if transport is None:
            transport = self.campaign.inventory.active
        if not (0 <= origin < self.ROWS * self.COLS):
            return []

        moves: list[int] = []
        row, col = self._to_row_col(origin)

        if transport == "horse":
            deltas = ((-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1))
            for dr, dc in deltas:
                rr, cc = row + dr, col + dc
                if 0 <= rr < self.ROWS and 0 <= cc < self.COLS:
                    target = self._to_cell_id(rr, cc)
                    if self._can_land(target):
                        moves.append(target)
        elif transport in ("bishop", "rook"):
            for target in range(self.ROWS * self.COLS):
                if target == origin or not self._can_land(target):
                    continue
                target_row, target_col = self._to_row_col(target)
                dr, dc = target_row - row, target_col - col
                if transport == "bishop":
                    if dr != 0 and abs(dr) == abs(dc):
                        moves.append(target)
                elif (dr == 0) != (dc == 0):
                    moves.append(target)

        return sorted(set(moves))

    def move_to(self, target_cell, transport=None) -> MoveOutcome:
        try:
            target_cell = int(target_cell)
        except (TypeError, ValueError):
            return MoveOutcome(legal=False, reason=REASON_INVALID_DESTINATION)

        if transport is None:
            transport = self.campaign.inventory.active
        transport = str(transport).lower()
        if not self.campaign.inventory.can_move(transport):
            return MoveOutcome(legal=False, reason=REASON_NO_CREDITS)
        if target_cell not in self.available_moves(self.current_cell, transport):
            return MoveOutcome(legal=False, reason=REASON_ILLEGAL_MOVE)
        # can_move garantiza fondos: consume no puede fallar
        self.campaign.inventory.consume(transport)

        previous = self.campaign.tasks.get(self.current_cell)
        if previous is not None and previous.status == "active":
            previous.status = "pending"
        self.campaign.current_task_id = None

        self.current_cell = target_cell
        self.campaign.current_position = target_cell

        task = self.campaign.tasks.get(target_cell)
        is_exit = target_cell in (self.white_exit, self.black_exit)
        starts_activity = bool(task is not None and not task.solved) and (
                task.task_type in ACTIVITY_TYPES
                or (task.task_type in PLAY_TYPES and target_cell == self.campaign.next_active_cell())
                or (is_exit and self.campaign.exit_unlocked())
        )

        if starts_activity:
            task.status = "active"
            self.campaign.current_task_id = task.task_key

        return MoveOutcome(
            legal=True,
            destination_cell=target_cell,
            starts_activity=starts_activity,
        )

    def switch_transport(self, transport) -> None:
        self.campaign.inventory.set_active(transport)
