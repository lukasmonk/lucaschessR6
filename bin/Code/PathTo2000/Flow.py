"""Flujo de "Path to 2000": arranque de partidas y tareas, y cierre de cada una.

Este módulo no dibuja nada: recibe el `parent` de la ventana principal y decide
qué lanzar (partida contra el motor, tarea del tablero, gasolinera) y qué hacer
con el resultado. La ventana del tablero vive en WPathTo2000.
"""
from __future__ import annotations

import Code
from Code.Base import Game
from Code.Base.Constantes import (
    GT_PATHTO2000,
    RS_WIN_OPPONENT,
    RS_WIN_PLAYER,
    ST_PLAYING,
)
from Code.LearnGame import ManagerPlayGame
from Code.PathTo2000 import Data2000, Manager2000, Utils2000
from Code.PathTo2000.Campaign import (
    TASK_TYPE_COORDINATES,
    TASK_TYPE_ENDING,
    TASK_TYPE_EXIT_BLACK,
    TASK_TYPE_EXIT_WHITE,
    TASK_TYPE_MINIATURE,
    TASK_TYPE_PLAY,
    TASK_TYPE_REPLAY,
    TASK_TYPE_TAMER,
    TASK_TYPE_TURN_ON_LIGHTS,
    TASK_TYPE_UNSCRAMBLE_MOVES,
    TASK_TYPE_WRITING_DOWN,
    TURN_ON_LIGHTS_CREDITS_REWARD,
)
from Code.PathTo2000.Tasks import TaskMessage
from Code.PathTo2000.WPathTo2000 import WPathTo2000
from Code.QT import Iconos, QTMessages


def get_tasks_message():
    return {
        TASK_TYPE_PLAY: (
            _("Play the game"),
            _("Win the game to clear this cell."),
            "run.svg",
            "INFO",
            {}
        ),
        TASK_TYPE_REPLAY: (
            _("Replay the game"),
            _("Replay the saved game and earn a positive score to clear this cell."),
            "run2.svg",
            "TRAIN",
            {}
        ),
        TASK_TYPE_TAMER: (
            _("Knight tamer"),
            _("Complete the knight challenge without exceeding the move or hint limits."),
            "doma.svg",
            "TRAIN",
            {}
        ),
        TASK_TYPE_MINIATURE: (
            _("Miniature"),
            _("Watch the complete game, then repeat its moves from your side. You have %1 attempts."),
            "miniatura.svg",
            "TEST",
            {"%1": "max_attempts"}
        ),
        TASK_TYPE_COORDINATES: (
            _("Coordinates"),
            _("Identify squares as quickly as you can. Reach %1 correct answers within %2 seconds."),
            "coordenadas.svg",
            "INFO",
            {"%1": "minimum_hits", "%2": "time_limit"}
        ),
        TASK_TYPE_WRITING_DOWN: (
            _("Writing down"),
            _("Writing down moves of a game") + ". " + _("You may make up to %1 errors."),
            "escritura.svg",
            "TEST",
            {"%1": "max_errors"}
        ),
        TASK_TYPE_ENDING: (
            _("Endgame"),
            _("Win this endgame to clear the cell."),
            "finales.svg",
            "WARNING",
            {}
        ),
            TASK_TYPE_TURN_ON_LIGHTS: (
            _("Turn on the lights"),
            _("Solve all %1 tactics to complete the training and earn %2 credits."),
            "turnonlights.svg",
            "TRAIN",
            {"%1": "tactic_count", "%2": "credits_reward"}
        ),
        TASK_TYPE_UNSCRAMBLE_MOVES: (
            _("Unscramble the moves"),
            _("Put all %1 moves in the correct order."),
            "unscramblemoves.svg",
            "TEST",
            {"%1": "move_count"}
        ),
        TASK_TYPE_EXIT_WHITE: (
            _("Final challenge"),
            _("Win this game to complete the final challenge with White."),
            "run.svg",
            "WARNING",
            {}
        ),
        TASK_TYPE_EXIT_BLACK: (
            _("Final challenge"),
            _("Win this game to complete the final challenge with Black."),
            "run.svg",
            "WARNING",
            {}
        ),
    }


def _show_pending_task_message(parent, pending):
    config = get_tasks_message().get(pending.task_type)
    if config is None:
        return

    title, message, icon_name, accent_name, replaces = config
    format_values = {
        "max_attempts": max(1, (pending.max_attempts or 1) - pending.attempts_used),
        "minimum_hits": pending.minimum_hits or 0,
        "time_limit": pending.time_limit or 0,
        "max_errors": pending.max_errors or 0,
        "move_count": pending.move_count or 0,
        "max_hints": pending.max_hints or 0,
        "credits_reward": pending.credits_reward,
        "tactic_count": pending.tactic_count,
    }
    accent = getattr(TaskMessage, accent_name)
    if replaces:
        for k, v in replaces.items():
            message = message.replace(k, str(format_values[v]))
    tasks = None
    opening_moves = pending.context.get("opening_moves")
    if opening_moves:
        game = Game.Game()
        game.read_pv(" ".join(opening_moves))
        tasks = [
            _("Follow the required opening."),
            f"<b>{game.pgn_base_raw()}</b>",
        ]
    TaskMessage.task_message(
        parent,
        pending.task_type,
        title,
        message,
        Code.path_resource("IntFiles", "Routes", "PathTo2000", "svg", icon_name),
        accent=accent,
        tasks=tasks,
    )


def on_game_end(parent, context, event):
    """Punto de control del flujo: se llama desde Manager2000 al terminar cada partida.

    context = {"situation": "gate"|"mid"|"exit", "level": int, "elo": int, "cell"?: int}
    event = {"type": "finished"|"adjourn"|"closed", ...}
    """
    db = Data2000.DB2000()
    context = context or {}
    level = context.get("level") or db.get_current_level()
    kind = event.get("type")

    if kind == "closed":
        if context.get("situation") == "gate" and not db.has_access(Data2000.get_level(level)):
            return
        launch_path_to_2000(parent)
        return

    if not level:
        return

    if kind == "adjourn":
        dic = dict(event.get("dic") or {})
        dic["CONTEXT"] = context
        db.set_adjourn(level, dic)
        return

    if kind != "finished":
        return

    db.drop_adjourn(level)
    won = event.get("result") == RS_WIN_PLAYER
    situation = context.get("situation")

    if situation == "gate":
        _handle_gate_finished(parent, level, won, db)
    elif situation == "mid":
        _handle_mid_finished(parent, level, context, won, event, db)
    elif situation == "exit":
        _handle_exit_finished(parent, level, context, won, event, db)


def _handle_gate_finished(parent, level, won, db):
    level_definition = Data2000.get_level(level)
    if won:
        db.update_max_beaten_elo(level_definition.gate_elo)
        db.init_current_level(level)
        message = _("Access achieved")
    else:
        # Sin acceso se vuelve a la situación de examen pendiente
        db.clear_current_level()
        message = _("Access not achieved")
    QTMessages.message_bold(parent, message)


def _handle_exit_finished(parent, level, context, won, event, db):
    cell_id = context.get("cell")
    if cell_id is not None:
        campaign = _load_campaign_for_level(level, db)
        task = campaign.tasks.get(int(cell_id))
        if task is not None:
            if won:
                campaign.mark_solved(int(cell_id))
            else:
                _release_cell(campaign, task)
            db.set_campaign_data(campaign.to_dict())

    if won:
        white_won, black_won = db.get_exit_flags(level)
        if event.get("human_is_white"):
            white_won = True
        else:
            black_won = True
        db.set_exit_flags(level, white_won, black_won)
        if white_won and black_won:
            level_definition = Data2000.get_level(level)
            db.update_max_beaten_elo(level_definition.maximum_elo)
            db.clear_exit_flags(level)
            if level < len(Data2000.get_levels()):
                db.init_current_level(level + 1)
                message = _("Level completed")
            else:
                db.clear_campaign_data()
                # Sin campaña activa: al volver se pasa de nuevo por el examen, con todos los niveles abiertos
                db.clear_current_level()
                message = _("Campaign completed")
        else:
            message = _("Final achieved, one more to go")
    else:
        message = _("Final not achieved")
    QTMessages.message_bold(parent, message)


def _load_campaign_for_level(level: int, db):
    from Code.PathTo2000 import Campaign
    from Code.PathTo2000.Patches import apply_campaign_patches

    data = db.get_campaign_data()
    campaign = None
    if data is not None:
        campaign = Campaign.Campaign.from_dict(data)
        if campaign.level_index != level:
            campaign = None
    if campaign is None:
        campaign = Campaign.Campaign(level_index=level)
    saved_version = getattr(campaign, "pathto2000_version", None)
    apply_campaign_patches(campaign)
    if getattr(campaign, "pathto2000_version", None) != saved_version:
        db.set_campaign_data(campaign.to_dict())
    if campaign.ensure_tactics_selected():
        db.set_campaign_data(campaign.to_dict())
    return campaign


def _release_cell(campaign, task) -> None:
    """Deja la tarea en pending (con intento consumido si falló) y desactiva la celda."""
    task.status = "pending"
    task.attempts += 1
    if campaign.current_task_id == task.task_key:
        campaign.current_task_id = None


def _handle_mid_finished(parent, level, context, won, event, db):
    cell_id = context.get("cell")
    if cell_id is None:
        return None
    campaign = _load_campaign_for_level(level, db)
    task = campaign.tasks.get(int(cell_id))
    is_ending = task is not None and task.task_type == TASK_TYPE_ENDING

    if won:
        campaign.mark_solved(int(cell_id))
        db.set_campaign_data(campaign.to_dict())
        if not campaign.has_pending_regular_tasks():
            message = _("All games cleared, finals unlocked")
        elif is_ending:
            message = _("Endgame won")
        elif campaign.next_active_cell() is not None:
            message = _("Game won, next cell activated")
        else:
            message = _("Game won")
        QTMessages.message_bold(parent, message)
        return None

    if task is not None:
        if (
                not is_ending
                and event.get("result") == RS_WIN_OPPONENT
                and event.get("move_count", 0) > 2
                and event.get("game_save")
        ):
            # Derrota larga y grabada: la celda pasa a repetir la partida perdida
            task.task_type = TASK_TYPE_REPLAY
            task.metadata["replay_game"] = event["game_save"]
        _release_cell(campaign, task)
    db.set_campaign_data(campaign.to_dict())
    QTMessages.message_bold(parent, _("Game lost, cell remains pending"))
    return None


# Resultado de una tarea del tablero: el tipo de la celda decide la política.
def apply_task_result(task_type, level, cell_id, result, db) -> bool:
    """Aplica el resultado de una tarea del tablero y guarda la campaña.

    `result` es True (resuelta), False (fallida) o None (cancelada/sin dato).
    Devuelve True si la tarea queda resuelta.
    """
    campaign = _load_campaign_for_level(level, db)
    task = campaign.tasks.get(int(cell_id))
    if task is None or task.task_type != task_type:
        return False

    completed = _TASK_RESULTS[task_type](campaign, task, result)

    if campaign.current_task_id == task.task_key:
        campaign.current_task_id = None
    db.set_campaign_data(campaign.to_dict())
    return completed


def _result_standard(campaign, task, result) -> bool:
    """Resuelve con True; con False suma intento y deja la tarea pendiente."""
    if result is True:
        campaign.mark_solved(task.cell_id)
    else:
        task.status = "pending"
        if result is False:
            task.attempts += 1
    return result is True


def _result_attempts(campaign, task, result) -> bool:
    """Como _result_standard pero el estado se deriva siempre de task.solved."""
    if result is True:
        campaign.mark_solved(task.cell_id)
    elif result is False:
        task.attempts += 1
    task.status = "solved" if task.solved else "pending"
    return task.solved


def _result_replay(campaign, task, score) -> bool:
    """Una repetición con puntuación positiva devuelve la celda a partida normal."""
    completed = score is not None and score > 0
    if completed:
        task.task_type = TASK_TYPE_PLAY
        task.metadata.pop("replay_game", None)
    elif score is not None:
        task.attempts += 1
    task.status = "pending"
    return completed


def _result_turn_on_lights(campaign, task, result) -> bool:
    if result is True:
        if not task.solved:
            campaign.mark_solved(task.cell_id)
        if not task.metadata.get("credits_reward_paid", False):
            campaign.inventory.add_credits(TURN_ON_LIGHTS_CREDITS_REWARD[campaign.level_index])
            task.metadata["credits_reward_paid"] = True
    elif result is False:
        task.attempts += 1
        task.status = "pending"
    return result is True


_TASK_RESULTS = {
    TASK_TYPE_TAMER: _result_standard,
    TASK_TYPE_COORDINATES: _result_standard,
    TASK_TYPE_WRITING_DOWN: _result_standard,
    TASK_TYPE_MINIATURE: _result_attempts,
    TASK_TYPE_UNSCRAMBLE_MOVES: _result_attempts,
    TASK_TYPE_TURN_ON_LIGHTS: _result_turn_on_lights,
    TASK_TYPE_REPLAY: _result_replay,
}


def _handle_replay_result(level, cell_id, score, db):
    return apply_task_result(TASK_TYPE_REPLAY, level, cell_id, score, db)


def _handle_tamer_result(level, cell_id, result, db):
    return apply_task_result(TASK_TYPE_TAMER, level, cell_id, result, db)


def _handle_miniature_result(level, cell_id, result, db):
    return apply_task_result(TASK_TYPE_MINIATURE, level, cell_id, result, db)


def _handle_coordinates_result(level, cell_id, result, db):
    return apply_task_result(TASK_TYPE_COORDINATES, level, cell_id, result, db)


def _handle_writing_down_result(level, cell_id, result, db):
    return apply_task_result(TASK_TYPE_WRITING_DOWN, level, cell_id, result, db)


def _handle_unscramble_moves_result(level, cell_id, result, db):
    return apply_task_result(TASK_TYPE_UNSCRAMBLE_MOVES, level, cell_id, result, db)


def _handle_turn_on_lights_result(level, cell_id, result, db):
    return apply_task_result(TASK_TYPE_TURN_ON_LIGHTS, level, cell_id, result, db)


def _start_replay(parent, context, game_save):
    procesador = Code.procesador
    procesador.start()

    game = Game.Game()
    game.restore(game_save)
    score = None

    def on_result(points):
        nonlocal score
        score = points
        _handle_replay_result(context["level"], context["cell"], points, Data2000.DB2000())

    def on_close():
        if score is None:
            _handle_replay_result(context["level"], context["cell"], None, Data2000.DB2000())
        procesador.start()
        launch_path_to_2000(parent)

    manager = ManagerPlayGame.ManagerPlayGame(procesador)
    manager.start_replay(game, context["human_is_white"], on_result, on_close)


def _start_tamer_task(parent, pending):
    from Code.ZQT import WindowHorses

    dialog = WindowHorses.WHorses(
        Code.procesador.main_window,
        pending.test,
        _("Becoming a knight tamer"),
        Iconos.Knight(),
        max_hints=pending.max_hints,
        extra_moves=pending.extra_moves,
    )
    dialog.exec()
    _handle_tamer_result(
        pending.context["level"],
        pending.context["cell"],
        dialog.task_result,
        Data2000.DB2000(),
    )
    launch_path_to_2000(parent)


def _start_miniature_task(parent, pending):
    from Code.PathTo2000 import Miniatures
    from Code.PathTo2000.Tasks.TaskMiniature import ManagerMiniature

    game = Miniatures.load_game(pending.record_id)
    result_recorded = False
    db = Data2000.DB2000()

    def on_result(successful):
        nonlocal result_recorded
        result_recorded = True
        _handle_miniature_result(
            pending.context["level"],
            pending.context["cell"],
            successful,
            db,
        )

    def on_close():
        if not result_recorded:
            _handle_miniature_result(
                pending.context["level"],
                pending.context["cell"],
                None,
                db,
            )
        launch_path_to_2000(parent)

    manager = ManagerMiniature(Code.procesador)
    manager.start(
        game,
        pending.context["human_is_white"],
        pending.attempts_used,
        pending.max_attempts,
        on_result,
        on_close,
        level=pending.context["level"],
    )


def _start_coordinates_task(parent, pending):
    from Code.Coordinates import CoordinatesBasic, CoordinatesConfig, WRunCoordinatesBasic

    path = Code.configuration.paths.file_coordinates()
    db_coordinates = CoordinatesBasic.DBCoordinatesBasic(path)
    config = CoordinatesConfig.CoordinatesConfig()
    dialog = WRunCoordinatesBasic.WRunCoordinatesBasic(
        Code.procesador.main_window,
        db_coordinates,
        True,
        config,
        minimum_score=pending.minimum_hits,
        time_limit=pending.time_limit,
        with_continue=False
    )
    dialog.exec()
    _handle_coordinates_result(
        pending.context["level"],
        pending.context["cell"],
        dialog.task_result,
        Data2000.DB2000(),
    )
    launch_path_to_2000(parent)


def _start_writing_down_task(parent, pending):
    from Code.PathTo2000 import Miniatures
    from Code.PathTo2000.Tasks.TaskWritingDown import ManagerTaskWritingDown

    game = Miniatures.load_game(pending.record_id)
    db = Data2000.DB2000()

    def on_result(result):
        _handle_writing_down_result(
            pending.context["level"],
            pending.context["cell"],
            result,
            db,
        )

    def on_close():
        launch_path_to_2000(parent)

    manager = ManagerTaskWritingDown(
        Code.procesador,
        pending.max_errors,
        on_result,
        on_close,
    )
    manager.start(game, pending.side)


def _start_turn_on_lights_task(parent, pending):
    from Code.TurnOnLights import ManagerTurnOnLights, TurnOnLights, WindowTurnOnLights

    level = Data2000.get_level(pending.context["level"])
    tactics = level.get_tactics_by_ids(pending.tactic_ids)
    if len(tactics) != len(pending.tactic_ids):
        return

    name = f"pathto2000_level_{pending.context['level']}_cell_{pending.context['cell']}"
    tol = TurnOnLights.create_task_turn_on_lights(
        name,
        _("Turn on the lights"),
        tactics,
    )
    db = Data2000.DB2000()
    result_recorded = False
    completed_blocks = set()
    tol.work_level = 0

    def open_block_selection():
        resp = WindowTurnOnLights.window_turn_on_lights(
            procesador,
            tol.name,
            _("In one line"),
            Iconos.TOL(),
            None,
            [2, 2, 3, 3, 4, 4],
            one_line=True,
            tol=tol,
        )
        if resp is None:
            if not result_recorded:
                _handle_turn_on_lights_result(
                    pending.context["level"],
                    pending.context["cell"],
                    None,
                    db,
                )
            launch_path_to_2000(parent)
            return

        num_theme, num_block, selected_tol = resp
        procesador.game_type = GT_PATHTO2000
        procesador.state = ST_PLAYING

        def on_result(successful):
            nonlocal result_recorded
            if successful:
                work_level = tol.work_level
                completed_blocks.add((work_level, num_block))
                current_completed = {
                    block for level_index, block in completed_blocks
                    if level_index == work_level
                }
                if len(current_completed) == selected_tol.num_blocks:
                    if work_level + 1 < len(tol.levels):
                        tol.work_level = work_level + 1
                    else:
                        result_recorded = True
                        _handle_turn_on_lights_result(
                            pending.context["level"],
                            pending.context["cell"],
                            True,
                            db,
                        )

        def on_close():
            if result_recorded:
                launch_path_to_2000(parent)
            else:
                open_block_selection()

        procesador.manager = ManagerTurnOnLights.ManagerTurnOnLights(procesador)
        procesador.manager.start(
            num_theme,
            num_block,
            selected_tol,
            on_result=on_result,
            on_close=on_close,
            maximum_errors=None,
            maximum_hints=None,
        )

    procesador = Code.procesador
    open_block_selection()


def _start_unscramble_moves_task(parent, pending):
    from Code.UnscrambleMoves.WindowUnscrambleMoves import WUnscrambleMoves

    db = Data2000.DB2000()

    def on_result(result):
        _handle_unscramble_moves_result(
            pending.context["level"],
            pending.context["cell"],
            result,
            db,
        )

    def on_close():
        launch_path_to_2000(parent)

    WUnscrambleMoves.start_task(
        Code.procesador.main_window,
        pending.context["level"],
        pending.move_count,
        on_result,
        on_close,
    )


def _start_game(
        parent,
        context,
        elo=None,
        human_side=None,
        adjourn=None,
        engine_key="k30",
        starting_fen=None,
        opening_moves: list[str] | tuple[str, ...] | None = None,
        play_style: str | None = None,
):
    if adjourn is not None:
        engine_key = adjourn.get("ENGINE_KEY", (context or {}).get("engine_key", engine_key))
    procesador = Code.procesador
    manager = Manager2000.Manager2000(procesador)
    manager.start(
        elo=elo,
        human_side=human_side,
        adjourn=adjourn,
        context=context,
        on_end=lambda ctx, event: on_game_end(parent, ctx, event),
        engine_key=engine_key,
        starting_fen=starting_fen,
        opening_moves=opening_moves,
        play_style=play_style,
    )


def _play_gate(parent, level_definition):
    gate_elo = level_definition.gate_elo
    context = {"situation": "gate", "level": level_definition.number, "elo": gate_elo}
    # La partida de gate se juega siempre con blancas para que sea repetible
    _start_game(parent, context, elo=gate_elo, human_side=True)


def _play_mid(parent, level_definition):
    campaign, board_state, save_callback = _prepare_expedition(level_definition.number)
    _open_board_window(parent, campaign, board_state, save_callback)


def _prepare_expedition(level_number):
    from Code.PathTo2000 import BoardState

    db = Data2000.DB2000()
    campaign = _load_campaign_for_level(level_number, db)

    board_state = BoardState.BoardState(campaign)

    def save_callback():
        db.set_campaign_data(campaign.to_dict())

    return campaign, board_state, save_callback


def _open_board_window(parent, campaign, board_state, save_callback):
    dialog = WPathTo2000(parent, campaign, board_state, save_callback)
    dialog.exec()
    if getattr(dialog, "pending_exam", False):
        _start_exam(parent)
        return
    if getattr(dialog, "pending_level", None) is not None:
        launch_path_to_2000(parent)
        return
    if getattr(dialog, "pending_gas_station", False):
        _start_gas_station(parent, campaign, save_callback)
        return
    pending = getattr(dialog, "pending_game", None)
    if pending:
        _start_pending(parent, pending)


def _start_normal_game(parent, pending):
    """Partida contra el motor con el motor, la posición y la apertura que pide el tablero."""
    context = pending.context
    _start_game(
        parent,
        context,
        elo=context.get("elo"),
        human_side=context.get("human_is_white"),
        engine_key=pending.engine_key,
        starting_fen=pending.fen,
        opening_moves=context.get("opening_moves"),
        play_style=context.get("play_style"),
    )


def _start_replay_task(parent, pending):
    if pending.replay_game is None:
        # Sin la partida guardada no hay nada que repetir: vuelve a partida normal
        _start_normal_game(parent, pending)
    else:
        _start_replay(parent, pending.context, pending.replay_game)


# Arranque de cada tipo de tarea del tablero; los juegos normales no usan tabla.
TASK_STARTERS = {
    TASK_TYPE_TAMER: _start_tamer_task,
    TASK_TYPE_MINIATURE: _start_miniature_task,
    TASK_TYPE_COORDINATES: _start_coordinates_task,
    TASK_TYPE_WRITING_DOWN: _start_writing_down_task,
    TASK_TYPE_UNSCRAMBLE_MOVES: _start_unscramble_moves_task,
    TASK_TYPE_TURN_ON_LIGHTS: _start_turn_on_lights_task,
    TASK_TYPE_REPLAY: _start_replay_task,
}


def _start_pending(parent, pending):
    _show_pending_task_message(parent, pending)
    starter = TASK_STARTERS.get(pending.task_type)
    if starter is not None:
        starter(parent, pending)
    else:
        _start_normal_game(parent, pending)


def _start_gas_station(parent, campaign, save_callback):
    from Code.PathTo2000 import ManagerGasStation

    def on_exit():
        launch_path_to_2000(parent)

    ManagerGasStation.launch_gas_station(campaign, save_callback=save_callback, on_exit=on_exit)


def _start_exam(parent):
    """Examen de colocación: al terminar se elige el nivel y se reta a su motor suelo."""
    from Code.PathTo2000.Tasks import TaskExam, TaskMessage


    TaskMessage.task_message(
        parent,
        None,
        _("Placement exam"),
        message="",
        svg_path=Code.path_resource("IntFiles", "Routes", "PathTo2000", "svg", "certificado.svg"),
        accent=TaskMessage.TEST,
        tasks=[
            _("Solve tactical problems from easiest to hardest"),
            _("Choose your level"),
            _("Play against the engine with the level's starting Elo")
        ]
    )

    db = Data2000.DB2000()

    def on_complete(approved: int | None) -> None:
        if approved is not None:
            level = Utils2000.select_exam_level(parent, approved)
            if level is not None:
                _enter_examined_level(parent, level, db)
                return
        # Examen o elección cancelada: se vuelve al punto de partida
        if db.get_current_level():
            launch_path_to_2000(parent)

    TaskExam.launch_exam(on_complete)


def _enter_examined_level(parent, level, db):
    """Entra en el nivel elegido: si sigue cerrado se reta a su motor suelo (el 1 ya está abierto)."""
    level_definition = Data2000.get_level(level)
    if not db.has_access(level_definition):
        # Sin comprometer el nivel: si se pierde la compuerta se vuelve al examen pendiente
        _play_gate(parent, level_definition)
        return
    # El examen vuelve a crear una expedición nueva aunque el nivel elegido sea el activo.
    db.init_current_level(level)
    _play_mid(parent, level_definition)


def run_current(parent):
    db = Data2000.DB2000()
    level = db.get_current_level()

    if level == 0:
        # La entrada inicial es siempre a través del examen de colocación
        _start_exam(parent)
        return

    level_definition = Data2000.get_level(level)
    if not db.has_access(level_definition):
        _play_gate(parent, level_definition)
        return

    _play_mid(parent, level_definition)


def launch_path_to_2000(parent):
    db = Data2000.DB2000()
    found = db.find_adjourn()
    if found is not None:
        level, dic = found
        _load_campaign_for_level(level, db)
        context = dic.get("CONTEXT") or {"situation": "mid", "level": level}
        _start_game(parent, context, adjourn=dic)
        return
    run_current(parent)
