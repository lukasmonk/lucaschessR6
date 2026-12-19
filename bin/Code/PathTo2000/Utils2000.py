from Code.Base import Move
from Code.PathTo2000 import Data2000
from Code.QT import Controles, Iconos, QTDialogs


def solution_move(game, uci: str):
    """Movimiento UCI de la solución en la posición actual, o None si ahí no se puede jugar."""
    if len(uci) not in (4, 5):
        return None
    ok, _, move = Move.get_game_move(game, game.last_position, uci[:2], uci[2:4], uci[4:5])
    return move if ok else None


def _level_menu(parent, levels):
    db = Data2000.DB2000()
    menu = QTDialogs.LCMenu(parent)
    font = Controles.FontTypeNew(bold=True, point_size_delta=+4)
    menu.opcion(None, _("Choose your level"), is_disabled=True, font_type=font)
    menu.separador()

    level_definition: Data2000.LevelDefinition
    for level_definition in levels:
        if db.has_access(level_definition):
            icono = Iconos.Aceptar()
        else:
            icono = level_definition.icono()
        menu.opcion(level_definition.number, level_definition.label_menu(), icono)

    menu.separador()
    menu.opcion("cancel", _("Cancel"), Iconos.CancelarPeque())
    resp = menu.lanza()
    if resp is None:
        return _level_menu(parent, levels)
    if resp == "cancel":
        return None
    return resp


def select_level(parent, current_level):
    """Niveles ya abiertos; salvo que se esté en el nivel 1, con el examen repetible."""
    db = Data2000.DB2000()
    open_levels = [level for level in Data2000.get_levels() if db.has_access(level)]
    return _level_menu(parent, open_levels)


def select_exam_level(parent, approved):
    """Niveles iguales o inferiores al que aprobó el examen."""
    levels = [level for level in Data2000.get_levels() if level.number <= approved]
    if len(levels) == 1:
        return levels[0].number
    return _level_menu(parent, levels)
