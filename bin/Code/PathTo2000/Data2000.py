import random
from dataclasses import dataclass

import Code
from Code.QT import Iconos
from Code.SQL import UtilSQL
from Code.Z import FNSLine

PLAY_STYLES = ("balanced", "aggressive", "positional", "defensive", "tactical", "pragmatic", "random")


@dataclass(frozen=True, slots=True)
class LevelDefinition:
    number: int
    label: str
    minimum_elo: int
    maximum_elo: int
    color: str

    def label_menu(self):
        return f"Level {self.number}: {self.label} ({self.minimum_elo} - {self.maximum_elo})"

    @property
    def gate_elo(self) -> int:
        # Elo con el que hay que ganar a K30 para acceder a este nivel (base − 1).
        # El nivel 1 no tiene gate (base 0): está abierto desde el principio.
        return max(self.minimum_elo - 1, 0)

    def path_db(self):
        return Code.configuration.paths.file_pathto2000(self.number)

    def icono(self):
        return Iconos.icono(self.color)

    def tactics_path(self):
        return Code.path_resource(
            "IntFiles",
            "Routes",
            "PathTo2000",
            "puzzles",
            f"Puzzles_level_{self.number}.fns",
        )

    def _raw_tactics(self) -> list:  # record_id, linea completa (sin parsear)
        path = self.tactics_path()
        records = []
        with open(path, encoding="utf-8") as file:
            record_id = None
            line = ""
            for line_number, raw_line in enumerate(file, start=1):
                next_line = raw_line.strip()
                if not next_line:
                    continue
                if next_line.count("|") >= 2:
                    if line and record_id is not None:
                        records.append((record_id, line))
                    line = next_line
                    record_id = line_number
                elif line:
                    line += f" {next_line}"
                else:
                    raise ValueError(f"Invalid tactic at {path}:{line_number}")
            if line and record_id is not None:
                records.append((record_id, line))
        return records

    def get_tactics(self) -> list:  # record_id, fen, game_save, event
        return self._parse_selected(self._raw_tactics())

    def sample_tactics(self, num: int) -> list:
        # Muestrea sobre las lineas crudas: parsear todo el fichero para elegir unas pocas era lo lento
        records = self._raw_tactics()
        return self._parse_selected(random.sample(records, min(num, len(records))))

    def get_tactics_by_ids(self, ids) -> list:
        wanted = set(ids)
        found = {record_id: line for record_id, line in self._raw_tactics() if record_id in wanted}
        return self._parse_selected([(record_id, found[record_id]) for record_id in ids if record_id in found])

    def _parse_selected(self, picked) -> list:
        path = self.tactics_path()
        return [self._parse_tactic(path, record_id, line) for record_id, line in picked]

    @staticmethod
    def _parse_tactic(path, record_id, line):
        fields = line.split("|")
        if len(fields) < 3:
            raise ValueError(f"Invalid tactic at {path}:{record_id}")

        fns_line = FNSLine.FNSLine(line)
        # Se guarda la partida completa (game_obj.save()): conserva las variantes de la solución
        return (record_id, fields[0], fns_line.game_obj.save(), fields[1])

    def get_list_plays(self, num_plays: int) -> list:  # elo, side, play_style
        p10 = (self.maximum_elo - self.minimum_elo) * 10 // 100
        li = random.sample(range(self.minimum_elo, self.maximum_elo - p10), num_plays)
        li.sort()
        side = random.choice([True, False])
        li_plays = []
        for elo in li:
            li_plays.append((elo, side, random.choice(PLAY_STYLES)))
            side = not side
        return li_plays


def get_levels():
    return (
        LevelDefinition(1, _("Rookie"), 0, 400, "Amarillo"),
        LevelDefinition(2, _("Beginner"), 401, 800, "Naranja"),
        LevelDefinition(3, _("Amateur"), 801, 1200, "Verde"),
        LevelDefinition(4, _("Club Player"), 1201, 1500, "Azul"),
        LevelDefinition(5, _("Advanced"), 1501, 1800, "Magenta"),
        LevelDefinition(6, _("Expert"), 1801, 2000, "Rojo"),
    )


def get_level(number: int) -> LevelDefinition:
    if not isinstance(number, int) or isinstance(number, bool) or not 1 <= number <= len(get_levels()):
        raise ValueError(f"Invalid level number: {number}")
    return get_levels()[number - 1]


class DB2000:
    VAR_MAX_BEATEN_ELO = "MAX_BEATEN_ELO"
    VAR_CURRENT_LEVEL = "CURRENT_LEVEL"
    VAR_ADJOURN = "ADJOURN"
    VAR_EXIT_WHITE = "EXIT_WHITE"
    VAR_EXIT_BLACK = "EXIT_BLACK"
    VAR_CAMPAIGN = "CAMPAIGN"
    VAR_TASK_MESSAGE = "TASK_MESSAGE"

    def __init__(self):
        self.path = Code.configuration.paths.file_pathto2000()

    # ---------------------------------------------------------------------------------- almacenamiento

    def _get_gen(self, key, default=None):
        with UtilSQL.DictSQL(self.path, tabla="CONFIG") as dbconfig:
            return dbconfig.get(key, default)

    def _set_gen(self, key, value):
        with UtilSQL.DictSQL(self.path, tabla="CONFIG") as dbconfig:
            dbconfig[key] = value

    def _get_level_config(self, level: int, key, default=None):
        tabla = f"CONFIG{level}"
        if not UtilSQL.check_table_in_db(self.path, tabla):  # leer no debe crear la tabla del nivel
            return default
        with UtilSQL.DictSQL(self.path, tabla=tabla) as dbconfig:
            return dbconfig.get(key, default)

    def _set_level_config(self, level: int, key, value):
        with UtilSQL.DictSQL(self.path, tabla=f"CONFIG{level}") as dbconfig:
            dbconfig[key] = value

    def _del_level_config(self, level: int, key):
        tabla = f"CONFIG{level}"
        if not UtilSQL.check_table_in_db(self.path, tabla):
            return
        with UtilSQL.DictTextSQL(self.path, tabla=tabla) as dbconfig:
            if key in dbconfig:
                del dbconfig[key]

    # ------------------------------------------------------------------------------------ campaign

    def get_campaign_data(self) -> dict | None:
        return self._get_gen(self.VAR_CAMPAIGN)

    def set_campaign_data(self, data: dict) -> None:
        self._set_gen(self.VAR_CAMPAIGN, data)

    def clear_campaign_data(self) -> None:
        with UtilSQL.DictSQL(self.path, tabla="CONFIG") as dbconfig:
            if self.VAR_CAMPAIGN in dbconfig:
                del dbconfig[self.VAR_CAMPAIGN]

    # ------------------------------------------------------------------------------------ niveles

    def get_max_beaten_elo(self) -> int:
        """Mayor UCI_Elo de K30 al que se ha ganado (0 si todavía no se ha ganado nada)."""
        return int(self._get_gen(self.VAR_MAX_BEATEN_ELO, 0))

    def update_max_beaten_elo(self, elo: int) -> int:
        """Guarda el UCI_Elo ganado mayor; el récord nunca baja. Devuelve el récord."""
        actual = self.get_max_beaten_elo()
        elo = int(elo)
        if elo > actual:
            self._set_gen(self.VAR_MAX_BEATEN_ELO, elo)
            actual = elo
        return actual

    def get_current_level(self) -> int:
        return self._get_gen(self.VAR_CURRENT_LEVEL, 0)

    def init_current_level(self, level_number: int) -> None:
        """Fija el nivel activo y lo deja limpio para empezar la expedición."""
        get_level(level_number)  # valida el número de nivel
        self._set_gen(self.VAR_CURRENT_LEVEL, level_number)
        self.clear_campaign_data()
        with UtilSQL.DictSQL(self.path, tabla=f"LEVEL{level_number}") as dblevel:
            dblevel.zap()

    def clear_current_level(self) -> None:
        """Deja el juego a la espera del examen de colocación (nivel 0)."""
        self._set_gen(self.VAR_CURRENT_LEVEL, 0)

    def has_access(self, level_definition: LevelDefinition) -> bool:
        """True si el nivel ya está desbloqueado por el récord de victorias contra K30."""
        return self.get_max_beaten_elo() >= level_definition.gate_elo

    # --------------------------------------------------------------------------------- aplazada
    # Slot único: solo puede haber una partida aplazada en toda la BD (se limpia al guardar otra).

    def set_adjourn(self, level: int, dic: dict) -> None:
        for number in range(1, len(get_levels()) + 1):
            if number != level and self._get_level_config(number, self.VAR_ADJOURN) is not None:
                self._del_level_config(number, self.VAR_ADJOURN)
        self._set_level_config(level, self.VAR_ADJOURN, dic)

    def find_adjourn(self) -> tuple[int, dict] | None:
        for number in range(1, len(get_levels()) + 1):
            dic = self._get_level_config(number, self.VAR_ADJOURN)
            if isinstance(dic, dict) and dic:
                return number, dic
        return None

    def drop_adjourn(self, level: int) -> None:
        self._del_level_config(level, self.VAR_ADJOURN)

    # ------------------------------------------------------------------------ task messages

    def _task_message_table(self, level):
        # Con nivel 0 (examen pendiente) aún no existe tabla por nivel: se usa la general
        return f"CONFIG{level}" if level else "CONFIG"

    def is_enabled_task_message(self, key) -> bool:
        table = self._task_message_table(self.get_current_level())
        with UtilSQL.DictSQL(self.path, tabla=table) as dbconfig:
            return dbconfig.get(f"{self.VAR_TASK_MESSAGE}-{key}", True) is not False

    def disable_task_message(self, key):
        table = self._task_message_table(self.get_current_level())
        with UtilSQL.DictSQL(self.path, tabla=table) as dbconfig:
            dbconfig[f"{self.VAR_TASK_MESSAGE}-{key}"] = False

    # ------------------------------------------------------------------------ finales de salida

    def get_exit_flags(self, level: int) -> tuple[bool, bool]:
        """(ganadas con blancas, ganadas con negras) en las dos partidas de salida del nivel."""
        white = bool(self._get_level_config(level, self.VAR_EXIT_WHITE, False))
        black = bool(self._get_level_config(level, self.VAR_EXIT_BLACK, False))
        return white, black

    def set_exit_flags(self, level: int, white_won: bool, black_won: bool) -> None:
        self._set_level_config(level, self.VAR_EXIT_WHITE, bool(white_won))
        self._set_level_config(level, self.VAR_EXIT_BLACK, bool(black_won))

    def clear_exit_flags(self, level: int) -> None:
        self._del_level_config(level, self.VAR_EXIT_WHITE)
        self._del_level_config(level, self.VAR_EXIT_BLACK)
