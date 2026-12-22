import os
import pickle
import random
import sqlite3
import time
from collections.abc import Callable, Iterator
from typing import Any

import psutil
import sortedcontainers

import Code
from Code.Z import Util

_checked_journals: set[str] = set()


def ensure_rollback_journal(path_db: str) -> None:
    """Convierte una BD que esté en modo WAL a journal de rollback (DELETE).

    En modo WAL, SQLite crea los ficheros laterales -wal/-shm al abrir cualquier conexión, aunque sea de
    solo lectura. En los ficheros de Resources no queremos que se genere ningún fichero, así que se les
    cambia el modo (queda grabado en la cabecera de la propia BD, es un cambio una sola vez).
    """
    key = os.path.normcase(os.path.realpath(path_db))
    if key in _checked_journals:
        return
    _checked_journals.add(key)
    try:
        with open(path_db, "rb") as f:
            header = f.read(20)
        if len(header) < 20 or header[:16] != b"SQLite format 3\x00" or header[18] != 2:
            return
        conexion = sqlite3.connect(path_db)
        try:
            conexion.execute("PRAGMA journal_mode=DELETE")
        finally:
            conexion.close()
    except (OSError, sqlite3.Error):
        pass


def is_in_resources(path_db: str) -> bool:
    """True cuando el fichero está dentro de la carpeta Resources del programa."""
    resources = os.path.normcase(os.path.realpath(Code.folder_resources))
    return os.path.normcase(os.path.realpath(path_db)).startswith(resources + os.sep)


class DictSQL:
    def __init__(self, path_db: str, tabla: str = "Data", max_cache: int = 2048):
        self.path_db = path_db
        self.tabla = tabla
        self.max_cache = max_cache
        self.cache: dict[str, Any] = {}

        self.conexion = sqlite3.connect(path_db)
        self.conexion.execute("PRAGMA page_size = 4096")
        self.conexion.execute("PRAGMA synchronous = NORMAL")

        self.conexion.execute(f"CREATE TABLE IF NOT EXISTS {tabla}( KEY TEXT PRIMARY KEY, VALUE BLOB );")

        cursor = self.conexion.execute(f"SELECT KEY FROM {self.tabla}")
        self.li_keys: list[str] = [reg[0] for reg in cursor.fetchall()]
        cursor.close()

        self.normal_save_mode = True
        self.pending_commit = False

        self.li_breplaces_pickle: list[tuple[bytes, bytes]] = []

    def reset(self) -> None:
        cursor = self.conexion.execute(f"SELECT KEY FROM {self.tabla}")
        self.li_keys = [reg[0] for reg in cursor.fetchall()]
        cursor.close()

    def set_faster_mode(self) -> None:
        self.normal_save_mode = False

    def set_normal_mode(self) -> None:
        if self.pending_commit:
            self.conexion.commit()
        self.normal_save_mode = True

    def add_cache(self, key: str, obj: Any) -> None:
        if self.max_cache:
            if len(self.cache) > self.max_cache:
                lik = list(self.cache.keys())
                for x in lik[: self.max_cache // 2]:
                    del self.cache[x]
            self.cache[key] = obj

    def __contains__(self, key: str) -> bool:
        return key in self.li_keys

    def __setitem__(self, key: str, obj: Any) -> None:
        if not self.conexion:
            return
        dato = pickle.dumps(obj, protocol=4)
        si_ya_esta = key in self.li_keys
        if si_ya_esta:
            sql = f"UPDATE {self.tabla} SET VALUE=? WHERE KEY = ?"
        else:
            sql = f"INSERT INTO {self.tabla} (VALUE,KEY) values(?,?)"
            self.li_keys.append(key)
        self.conexion.execute(sql, (memoryview(dato), key))

        self.add_cache(key, obj)
        if self.normal_save_mode:
            self.conexion.commit()
        elif not self.pending_commit:
            self.pending_commit = True

    def wrong_pickle(self, bwrong: bytes, bcorrect: bytes) -> None:
        self.li_breplaces_pickle.append((bwrong, bcorrect))

    def __getitem__(self, key: str) -> Any:
        if key in self.li_keys:
            if key in self.cache:
                return self.cache[key]

            sql = f"SELECT VALUE FROM {self.tabla} WHERE KEY= ?"
            row = self.conexion.execute(sql, (key,)).fetchone()
            try:
                obj = pickle.loads(row[0])
            except (pickle.UnpicklingError, TypeError, AttributeError, EOFError, IndexError, ImportError):
                if self.li_breplaces_pickle:
                    btxt = row[0]
                    for btxt_wrong, btxt_correct in self.li_breplaces_pickle:
                        btxt = btxt.replace(btxt_wrong, btxt_correct)
                    try:
                        obj = pickle.loads(btxt)
                        self.__setitem__(key, obj)
                    except (pickle.UnpicklingError, TypeError, AttributeError, EOFError, IndexError, ImportError):
                        obj = None
                else:
                    obj = None

            self.add_cache(key, obj)
            return obj
        return None

    def __delitem__(self, key: str) -> None:
        if key in self.li_keys:
            self.li_keys.remove(key)
            if key in self.cache:
                del self.cache[key]
            sql = f"DELETE FROM {self.tabla} WHERE KEY= ?"
            self.conexion.execute(sql, (key,))
            if self.normal_save_mode:
                self.conexion.commit()
            else:
                self.pending_commit = True

    def __len__(self) -> int:
        return len(self.li_keys)

    def is_closed(self) -> bool:
        return self.conexion is None

    def close(self) -> None:
        if self.conexion:
            if self.pending_commit:
                self.conexion.commit()
            self.conexion.close()
            self.conexion = None

    def keys(self, si_ordenados: bool = False, si_reverse: bool = False) -> list[str]:
        return sorted(self.li_keys, reverse=si_reverse) if si_ordenados else self.li_keys

    def get(self, key: Any, default: Any = None) -> Any:
        key = str(key)
        if key in self.li_keys:
            return self.__getitem__(key)
        else:
            return default

    def as_dictionary(self) -> dict[str, Any]:
        sql = f"SELECT KEY,VALUE FROM {self.tabla}"
        cursor = self.conexion.execute(sql)
        dic = {}
        for key, dato in cursor.fetchall():
            try:
                dic[key] = pickle.loads(dato)
            except AttributeError:
                if self.li_breplaces_pickle:
                    for btxt_wrong, btxt_correct in self.li_breplaces_pickle:
                        dato = dato.replace(btxt_wrong, btxt_correct)
                    try:
                        dic[key] = pickle.loads(dato)
                    except AttributeError:
                        pass
        cursor.close()
        return dic

    def pack(self) -> None:
        self.conexion.execute("VACUUM")
        self.conexion.commit()

    def zap(self) -> None:
        self.conexion.execute(f"DELETE FROM {self.tabla}")
        self.conexion.commit()
        self.conexion.execute("VACUUM")
        self.conexion.commit()
        self.cache = {}
        self.li_keys = []

    def __enter__(self) -> "DictSQL":
        return self

    def __exit__(self, xtype, value, traceback) -> None:
        self.close()

    def copy_from(self, dbdict: "DictSQL") -> None:
        mode = self.normal_save_mode
        self.set_faster_mode()
        for key in dbdict.keys():
            self[key] = dbdict[key]
        self.conexion.commit()
        self.pending_commit = False
        self.normal_save_mode = mode


class DictObjSQL(DictSQL):
    def __init__(self, path_db: str, class_storage: type, tabla: str = "Data", max_cache: int = 2048):
        self.class_storage = class_storage
        DictSQL.__init__(self, path_db, tabla, max_cache)

    def __setitem__(self, key: str, obj: Any) -> None:
        dato = Util.save_obj_pickle(obj)
        si_ya_esta = key in self.li_keys
        if si_ya_esta:
            sql = f"UPDATE {self.tabla} SET VALUE=? WHERE KEY = ?"
        else:
            sql = f"INSERT INTO {self.tabla} (VALUE,KEY) values(?,?)"
            self.li_keys.append(key)
        self.conexion.execute(sql, (memoryview(dato), key))
        self.conexion.commit()

        if key in self.cache:
            self.add_cache(key, obj)

    def __getitem__(self, key: str) -> Any:
        if key in self.li_keys:
            if key in self.cache:
                return self.cache[key]

            sql = f"SELECT VALUE FROM {self.tabla} WHERE KEY= ?"
            row = self.conexion.execute(sql, (key,)).fetchone()
            obj = self.class_storage()
            Util.restore_obj_pickle(obj, row[0])
            self.add_cache(key, obj)
            return obj
        else:
            return None

    def __iter__(self) -> Iterator[Any]:
        for key in self.li_keys:
            yield self.__getitem__(key)

    def as_dictionary(self):
        sql = f"SELECT KEY,VALUE FROM {self.tabla}"
        cursor = self.conexion.execute(sql)
        dic = {}
        for key, dato in cursor.fetchall():
            obj = self.class_storage()
            Util.restore_obj_pickle(obj, dato)
            dic[key] = obj
        cursor.close()
        return dic


class DictRawSQL(DictSQL):
    def __init__(self, path_db: str, tabla: str = "Data"):
        DictSQL.__init__(self, path_db, tabla, max_cache=0)


class ListSQL:
    def __init__(self, path_file: str, tabla: str = "LISTA", max_cache: int = 2048, is_reversed: bool = False):
        self.path_file = path_file
        self._conexion = sqlite3.connect(path_file)
        self._conexion.execute("PRAGMA page_size = 4096")
        self._conexion.execute("PRAGMA synchronous = NORMAL")
        self.tabla = tabla
        self.max_cache = max_cache
        self.cache: dict[int, Any] = {}
        self.is_reversed = is_reversed

        self._conexion.execute(f"CREATE TABLE IF NOT EXISTS {tabla}( DATO BLOB );")

        self.li_row_ids: list[int] = self.read_rowids()

    def __enter__(self) -> "ListSQL":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def read_rowids(self) -> list[int]:
        sql = f"SELECT ROWID FROM {self.tabla}"
        if self.is_reversed:
            sql += " ORDER BY ROWID DESC"
        cursor = self._conexion.execute(sql)
        resp = [rowid for (rowid,) in cursor.fetchall()]
        cursor.close()
        return resp

    def refresh(self) -> None:
        self.li_row_ids = self.read_rowids()
        self.cache = {}

    def add_cache(self, key: int, obj: Any) -> None:
        if self.max_cache:
            if len(self.cache) > self.max_cache:
                lik = list(self.cache.keys())
                for x in lik[: self.max_cache // 2]:
                    del self.cache[x]
            self.cache[key] = obj

    def append(self, valor: Any, with_cache: bool = False) -> int:
        sql = f"INSERT INTO {self.tabla}( DATO ) VALUES( ? )"
        obj = pickle.dumps(valor, protocol=4)
        cursor = self._conexion.execute(sql, (memoryview(obj),))
        self._conexion.commit()
        lastrowid = cursor.lastrowid
        if self.is_reversed:
            self.li_row_ids.insert(0, lastrowid)
            resp = 0
        else:
            self.li_row_ids.append(lastrowid)
            resp = len(self.li_row_ids) - 1
        if with_cache:
            self.add_cache(lastrowid, valor)
        return resp

    def __getitem__(self, pos: int) -> Any:
        if pos < len(self.li_row_ids):
            rowid = self.li_row_ids[pos]
            if rowid in self.cache:
                return self.cache[rowid]

            sql = f"select DATO from {self.tabla} where ROWID=?"
            cursor = self._conexion.execute(sql, (rowid,))
            row = cursor.fetchone()
            cursor.close()
            if row is None:
                self.li_row_ids = self.read_rowids()
                return None
            try:
                obj = pickle.loads(row[0])
            except (pickle.UnpicklingError, TypeError, AttributeError, EOFError, IndexError, ImportError):
                obj = None
            self.add_cache(rowid, obj)
            return obj
        else:
            return None

    def __setitem__(self, pos: int, obj: Any) -> None:
        if pos < len(self.li_row_ids):
            dato = pickle.dumps(obj, protocol=4)
            rowid = self.li_row_ids[pos]
            sql = f"UPDATE {self.tabla} SET dato=? WHERE ROWID = ?"
            self._conexion.execute(sql, (memoryview(dato), rowid))
            self._conexion.commit()
            if rowid in self.cache:
                self.add_cache(rowid, obj)

    def __delitem__(self, pos: int) -> None:
        if pos < len(self.li_row_ids):
            rowid = self.li_row_ids[pos]
            sql = f"DELETE FROM {self.tabla} WHERE ROWID= ?"
            self._conexion.execute(sql, (rowid,))
            self._conexion.commit()
            del self.li_row_ids[pos]

            if rowid in self.cache:
                del self.cache[rowid]

    def __len__(self) -> int:
        return len(self.li_row_ids)

    def close(self) -> None:
        if self._conexion:
            self._conexion.close()
            self._conexion = None

    def __iter__(self) -> Iterator[Any]:
        for pos in range(len(self.li_row_ids)):
            yield self.__getitem__(pos)

    def pack(self) -> None:
        self._conexion.execute("VACUUM")
        self._conexion.commit()

    def zap(self) -> None:
        self._conexion.execute(f"DELETE FROM {self.tabla}")
        self._conexion.commit()
        self.pack()
        self.li_row_ids = []
        self.cache = {}

    def rowid(self, pos: int) -> int:
        return self.li_row_ids[pos]

    def pos_rowid(self, rowid: int) -> int:
        try:
            return self.li_row_ids.index(rowid)
        except:
            return -1

    def move_up(self, pos: int):
        if pos == 0:
            return
        data_pos = self.__getitem__(pos)
        data_pos_other = self.__getitem__(pos - 1)
        self.__setitem__(pos, data_pos_other)
        self.__setitem__(pos - 1, data_pos)

    def move_down(self, pos: int):
        if pos >= self.__len__() - 1:
            return
        data_pos = self.__getitem__(pos)
        data_pos_other = self.__getitem__(pos + 1)
        self.__setitem__(pos, data_pos_other)
        self.__setitem__(pos + 1, data_pos)


class ListSQLBig:
    def __init__(self, path_file: str, tabla: str = "LIST"):
        self.path_file = path_file
        self._conexion = sqlite3.connect(path_file)
        self.tabla = tabla
        self.insert = f"INSERT INTO {self.tabla}( DATA ) VALUES( ? )"

        self._conexion.execute(f"CREATE TABLE IF NOT EXISTS {tabla}( DATA TEXT );")

    def __enter__(self) -> "ListSQLBig":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def append(self, valor: str) -> None:
        self._conexion.execute(self.insert, (valor,))

    def close(self) -> None:
        if self._conexion:
            self._conexion.commit()
            self._conexion.close()
            self._conexion = None

    def lista(self, rev: bool) -> Iterator[str]:
        self._conexion.commit()
        cursor = self._conexion.execute(f"SELECT DATA FROM {self.tabla} ORDER BY DATA DESC;" if rev else ";")
        while True:
            row = cursor.fetchone()
            if row:
                yield row[0]
            else:
                break


class ListObjSQL(ListSQL):
    def __init__(
        self,
        path_file: str,
        class_storage: type,
        tabla: str = "datos",
        max_cache: int = 2048,
        is_reversed: bool = False,
    ):
        self.class_storage = class_storage
        ListSQL.__init__(self, path_file, tabla, max_cache, is_reversed)

    def append(self, obj: Any, with_cache: bool = False, with_commit: bool = True) -> None:
        sql = f"INSERT INTO {self.tabla}( DATO ) VALUES( ? )"
        dato = Util.save_obj_pickle(obj)
        cursor = self._conexion.execute(sql, (memoryview(dato),))
        if with_commit:
            self._conexion.commit()
        lastrowid = cursor.lastrowid
        if self.is_reversed:
            self.li_row_ids.insert(0, lastrowid)
        else:
            self.li_row_ids.append(lastrowid)
        if with_cache:
            self.add_cache(lastrowid, obj)

    def commit(self) -> None:
        self._conexion.commit()

    def __getitem__(self, pos: int) -> Any:
        if pos < len(self.li_row_ids):
            rowid = self.li_row_ids[pos]
            if rowid in self.cache:
                return self.cache[rowid]

            sql = f"select DATO from {self.tabla} where ROWID=?"
            cursor = self._conexion.execute(sql, (rowid,))
            x = cursor.fetchone()
            cursor.close()
            obj = self.class_storage()
            try:
                if x:
                    Util.restore_obj_pickle(obj, x[0])
            except (pickle.UnpicklingError, TypeError, AttributeError, EOFError, IndexError, ImportError):
                pass
            self.add_cache(rowid, obj)
            return obj
        return None

    def __setitem__(self, pos: int, obj: Any) -> None:
        if pos < len(self.li_row_ids):
            rowid = self.li_row_ids[pos]
            sql = f"UPDATE {self.tabla} SET dato=? WHERE ROWID = ?"
            dato = Util.save_obj_pickle(obj)
            self._conexion.execute(sql, (memoryview(dato), rowid))
            self._conexion.commit()

            if rowid in self.cache:
                self.add_cache(rowid, obj)


class IPC:
    def __init__(self, path_file: str, si_crear: bool):
        if si_crear:
            Util.remove_file(path_file)

        self._conexion = sqlite3.connect(path_file, check_same_thread=False)
        self.path_file = path_file

        if si_crear:
            sql = "CREATE TABLE DATOS( DATO BLOB );"
            self._conexion.execute(sql)
            self._conexion.commit()

        self.key = 0

    def pop(self) -> Any:
        if self._conexion is None:
            return None
        nk = self.key + 1
        sql = "SELECT dato FROM DATOS WHERE ROWID = ?"
        cursor = self._conexion.execute(sql, (nk,))
        reg = cursor.fetchone()
        cursor.close()
        if reg:
            valor = pickle.loads(reg[0])
            self.key = nk
        else:
            valor = None
        return valor

    def read_again(self) -> None:
        self.key -= 1

    def has_more_data(self) -> bool:
        nk = self.key + 1
        sql = "SELECT dato FROM DATOS WHERE ROWID = ?"
        cursor = self._conexion.execute(sql, (nk,))
        reg = cursor.fetchone()
        cursor.close()
        return reg is not None

    def push(self, valor: Any) -> None:
        if self._conexion:
            dato = sqlite3.Binary(pickle.dumps(valor, protocol=4))
            sql = "INSERT INTO DATOS (dato) values(?)"
            self._conexion.execute(sql, [dato])
            self._conexion.commit()

    def close(self) -> None:
        if self._conexion:
            self._conexion.close()
            self._conexion = None


class DictBig:
    def __init__(self) -> None:
        self.dic: dict[Any, Any] | None = sortedcontainers.SortedDict()
        self.db: DictBigDB | None = None
        self.test_mem = 100_000

    def __contains__(self, key: Any) -> bool:
        if key in self.dic:
            return True
        elif self.db is not None:
            return key in self.db
        return False

    def __getitem__(self, key: Any) -> Any:
        if key in self.dic:
            return self.dic[key]
        elif self.db is not None:
            return self.db[key]
        return None

    def test_memory(self) -> None:
        ps = psutil.virtual_memory()
        if ps.available < (512 * 1024 * 1024) or Util.memory_python() > (512 * 1024 * 1024):
            self.db = DictBigDB()
        else:
            self.test_mem = 50_000

    def __setitem__(self, key: Any, value: Any) -> None:
        if key in self.dic:
            self.dic[key] = value
        elif self.db is not None:
            self.db[key] = value
        else:
            self.dic[key] = value
            self.test_mem -= 1
            if self.test_mem == 0:
                self.test_memory()

    def __delitem__(self, key: Any) -> None:
        if key in self.dic:
            del self.dic[key]
        elif self.db is not None:
            del self.db[key]

    def __len__(self) -> int:
        tam = len(self.dic)
        if self.db is not None:
            tam += len(self.db)
        return tam

    def close(self) -> None:
        if self.dic:
            del self.dic
            if self.db is not None:
                self.db.close()
                self.db = None
            self.dic = None

    def get(self, key: Any, default: Any) -> Any:
        valor = self.__getitem__(key)
        if valor is None:
            return default
        return valor

    def __enter__(self) -> "DictBig":
        return self

    def __exit__(self, xtype: Any, value: Any, traceback: Any) -> None:
        self.close()

    def items(self) -> Iterator[tuple[Any, Any]]:
        if self.db is None:
            for k, v in self.dic.items():
                yield k, v
            return

        g_db = iter(self.db)

        kg = vg = None

        for k, v in self.dic.items():
            while g_db is not None:
                if kg is None:
                    try:
                        kg, vg = next(g_db)
                        if kg < k:
                            yield kg, vg
                            kg = None
                        else:
                            break
                    except StopIteration:
                        g_db = None
                        break
                else:
                    if kg < k:
                        yield kg, vg
                        kg = None
                    else:
                        break
            yield k, v

        while g_db is not None:
            try:
                kg, vg = next(g_db)
                yield kg, vg
            except StopIteration:
                g_db = None


class DictBigDB:
    def __init__(self) -> None:
        self.conexion = sqlite3.connect(Code.configuration.temporary_file("dbdb"))
        self.conexion.execute("CREATE TABLE IF NOT EXISTS DATA( KEY TEXT PRIMARY KEY, VALUE BLOB );")
        self.conexion.execute("PRAGMA journal_mode=DELETE")
        self.conexion.execute("PRAGMA page_size = 4096")
        self.conexion.execute("PRAGMA synchronous=NORMAL")
        self.conexion.execute("PRAGMA locking_mode=EXCLUSIVE")
        self.conexion.commit()

    def __contains__(self, key: str) -> bool:
        cursor = self.conexion.execute("SELECT KEY FROM DATA WHERE key=?;", (key,))
        resp = cursor.fetchone() is not None
        cursor.close()
        return resp

    def __getitem__(self, key: str) -> Any:
        cursor = self.conexion.execute("SELECT VALUE FROM DATA WHERE key=?;", (key,))
        row = cursor.fetchone()
        cursor.close()
        if row is not None:
            return pickle.loads(row[0])
        else:
            return None

    def __setitem__(self, key: str, value: Any) -> None:
        xvalue = pickle.dumps(value, protocol=4)
        self.conexion.execute("REPLACE INTO DATA (KEY, VALUE) VALUES (?,?)", (key, xvalue))

    def __delitem__(self, key: str) -> None:
        sql = "DELETE FROM DATA WHERE KEY= ?"
        self.conexion.execute(sql, (key,))

    def __len__(self) -> int:
        cursor = self.conexion.execute("SELECT COUNT(*) FROM DATA")
        row = cursor.fetchone()
        cursor.close()
        return row[0] if row else 0

    def close(self) -> None:
        if self.conexion:
            self.conexion.close()
            self.conexion = None

    def get(self, key: str, default: Any) -> Any:
        valor = self.__getitem__(key)
        if valor is None:
            return default
        return valor

    def __enter__(self) -> "DictBigDB":
        return self

    def __exit__(self, xtype: Any, value: Any, traceback: Any) -> None:
        self.close()

    def __iter__(self) -> Iterator[tuple[str, Any]]:
        cursor = self.conexion.execute("SELECT KEY,VALUE FROM DATA ORDER BY KEY")
        while True:
            rows = cursor.fetchmany(10000)
            if not rows:
                break
            for k, v in rows:
                yield k, pickle.loads(v)
        cursor.close()


class DictTextSQL:
    def __init__(self, path_db: str, tabla: str = "DataText", max_cache: int = 2048):
        self.tabla = tabla
        self.max_cache = max_cache
        self.cache: dict[str, str] = {}

        self.conexion = sqlite3.connect(path_db)
        self.conexion.execute("PRAGMA page_size = 4096")
        self.conexion.execute("PRAGMA synchronous = NORMAL")

        self.conexion.execute(f"CREATE TABLE IF NOT EXISTS {tabla}( KEY TEXT PRIMARY KEY, VALUE TEXT );")

        cursor = self.conexion.execute(f"SELECT KEY FROM {self.tabla}")
        self.li_keys: list[str] = [reg[0] for reg in cursor.fetchall()]
        cursor.close()

        self.normal_save_mode = True
        self.pending_commit = False

    def set_faster_mode(self) -> None:
        self.normal_save_mode = False

    def set_normal_mode(self) -> None:
        if self.pending_commit:
            self.conexion.commit()
        self.normal_save_mode = True

    def add_cache(self, key: str, txt: str) -> None:
        if self.max_cache:
            if len(self.cache) > self.max_cache:
                lik = list(self.cache.keys())
                for x in lik[: self.max_cache // 2]:
                    del self.cache[x]
            self.cache[key] = txt

    def __contains__(self, key: str) -> bool:
        return key in self.li_keys

    def __setitem__(self, key: str, txt: str) -> None:
        if not self.conexion:
            return
        si_ya_esta = key in self.li_keys
        if si_ya_esta:
            sql = f"UPDATE {self.tabla} SET VALUE=? WHERE KEY = ?"
        else:
            sql = f"INSERT INTO {self.tabla} (VALUE,KEY) values(?,?)"
            self.li_keys.append(key)
        self.conexion.execute(sql, (txt, key))

        self.add_cache(key, txt)
        if self.normal_save_mode:
            self.conexion.commit()
        elif not self.pending_commit:
            self.pending_commit = True

    def __getitem__(self, key: str) -> str | None:
        if key in self.li_keys:
            if key in self.cache:
                return self.cache[key]

            sql = f"SELECT VALUE FROM {self.tabla} WHERE KEY= ?"
            row = self.conexion.execute(sql, (key,)).fetchone()
            txt = row[0]

            self.add_cache(key, txt)
            return txt
        return None

    def __delitem__(self, key: str) -> None:
        if key in self.li_keys:
            self.li_keys.remove(key)
            if key in self.cache:
                del self.cache[key]
            sql = f"DELETE FROM {self.tabla} WHERE KEY= ?"
            self.conexion.execute(sql, (key,))
            if self.normal_save_mode:
                self.conexion.commit()
            else:
                self.pending_commit = True

    def __len__(self) -> int:
        return len(self.li_keys)

    def is_closed(self) -> bool:
        return self.conexion is None

    def close(self) -> None:
        if self.conexion:
            if self.pending_commit:
                self.conexion.commit()
            self.conexion.close()
            self.conexion = None

    def keys(self, si_ordenados: bool = False, si_reverse: bool = False) -> list[str]:
        return sorted(self.li_keys, reverse=si_reverse) if si_ordenados else self.li_keys

    def get(self, key: Any, default: Any = None) -> Any:
        key = str(key)
        if key in self.li_keys:
            return self.__getitem__(key)
        else:
            return default

    def as_dictionary(self) -> dict[str, str]:
        sql = f"SELECT KEY,VALUE FROM {self.tabla}"
        cursor = self.conexion.execute(sql)
        dic = {}
        for key, dato in cursor.fetchall():
            dic[key] = dato
        cursor.close()
        return dic

    def pack(self) -> None:
        self.conexion.execute("VACUUM")
        self.conexion.commit()

    def zap(self) -> None:
        self.conexion.execute(f"DELETE FROM {self.tabla}")
        self.conexion.commit()
        self.conexion.execute("VACUUM")
        self.conexion.commit()
        self.cache = {}
        self.li_keys = []

    def __enter__(self) -> "DictTextSQL":
        return self

    def __exit__(self, xtype: Any, value: Any, traceback: Any) -> None:
        self.close()

    def copy_from(self, dbdict: dict[str, str]) -> None:
        mode = self.normal_save_mode
        self.set_faster_mode()
        for key in dbdict:
            self[key] = dbdict[key]
        self.conexion.commit()
        self.pending_commit = False
        self.normal_save_mode = mode


class DictSQLMultiProcess:
    def __init__(self, path_db: str, tabla: str = "Data"):
        self.path_db = path_db
        self.tabla = tabla
        self._local_conn = None  # Conexión persistente durante el bloque 'with'

        # Inicialización base
        with self._get_connection() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA auto_vacuum = INCREMENTAL")
            conn.execute("PRAGMA cache_size = -2000")  # 2MB cache negative = KB
            conn.execute("PRAGMA temp_store = MEMORY")
            conn.execute("PRAGMA mmap_size = 268435456")  # 256MB mmap
            conn.execute(f"CREATE TABLE IF NOT EXISTS {self.tabla} (KEY TEXT PRIMARY KEY, VALUE BLOB);")

    def _get_connection(self):
        """Crea una conexión con timeout para esperar a otros procesos."""
        conn = sqlite3.connect(self.path_db, timeout=3.0)
        conn.isolation_level = None
        return conn

    def __enter__(self) -> "DictSQLMultiProcess":
        """Inicia una transacción exclusiva para el proceso actual."""
        self._local_conn = self._get_connection()
        try:
            # Bloqueamos la escritura para otros procesos desde el inicio
            self._begin_immediate(self._local_conn)
        except sqlite3.OperationalError:
            if self._local_conn:
                self._local_conn.close()
            self._local_conn = None
            raise
        return self

    @staticmethod
    def _begin_immediate(conn: sqlite3.Connection):
        """Intenta iniciar una transacción inmediata con reintentos."""
        import random
        import time

        retries = 5
        for i in range(retries):
            try:
                conn.execute("BEGIN IMMEDIATE")
                return
            except sqlite3.OperationalError as e:
                if "locked" in str(e).lower() and i < retries - 1:
                    time.sleep(0.05 + random.random() * 0.1)  # 50-150ms delay
                    continue
                raise

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Finaliza la transacción: COMMIT si todo fue bien, ROLLBACK si hubo error."""
        if self._local_conn:
            try:
                if exc_type is None:
                    self._local_conn.execute("COMMIT")
                else:
                    self._local_conn.execute("ROLLBACK")
            finally:
                self._local_conn.close()
                self._local_conn = None

    def _execute(self, sql: str, args: tuple = (), fetch: str = None, is_write: bool = False):
        """Maneja la ejecución detectando si estamos dentro de un 'with' o no."""
        # Si estamos dentro de un bloque 'with', usamos la conexión activa
        if self._local_conn:
            cursor = self._local_conn.execute(sql, args)
            if fetch == "all":
                return cursor.fetchall()
            if fetch == "one":
                return cursor.fetchone()
            return None

        # Si NO estamos en un 'with', abrimos/cerramos una conexión rápida (One-shot)
        conn = self._get_connection()
        try:
            if is_write:
                self._begin_immediate(conn)
            cursor = conn.execute(sql, args)
            res = None
            if fetch == "all":
                res = cursor.fetchall()
            elif fetch == "one":
                res = cursor.fetchone()
            if is_write:
                conn.execute("COMMIT")
            return res
        except Exception as e:
            if is_write:
                conn.execute("ROLLBACK")
            raise e
        finally:
            conn.close()

    # --- Métodos de Diccionario ---

    def __setitem__(self, key: str, obj: Any) -> None:
        dato = pickle.dumps(obj, protocol=pickle.HIGHEST_PROTOCOL)
        sql = f"INSERT OR REPLACE INTO {self.tabla} (KEY, VALUE) VALUES (?, ?)"
        self._execute(sql, (str(key), memoryview(dato)), is_write=True)

    def __getitem__(self, key: str) -> Any:
        sql = f"SELECT VALUE FROM {self.tabla} WHERE KEY = ?"
        row = self._execute(sql, (str(key),), fetch="one")
        if row:
            return pickle.loads(row[0])
        return None

    def __delitem__(self, key: str) -> None:
        sql = f"DELETE FROM {self.tabla} WHERE KEY = ?"
        self._execute(sql, (str(key),), is_write=True)

    def __contains__(self, key: str) -> bool:
        sql = f"SELECT 1 FROM {self.tabla} WHERE KEY = ? LIMIT 1"
        return self._execute(sql, (str(key),), fetch="one") is not None

    def __len__(self) -> int:
        sql = f"SELECT COUNT(*) FROM {self.tabla}"
        row = self._execute(sql, fetch="one")
        return row[0] if row else 0

    def keys(self) -> list[str]:
        sql = f"SELECT KEY FROM {self.tabla}"
        rows = self._execute(sql, fetch="all")
        return [row[0] for row in rows] if rows else []

    def as_dictionary(self) -> dict[str, Any]:
        sql = f"SELECT KEY,VALUE FROM {self.tabla}"
        rows = self._execute(sql, fetch="all")
        dic = {}
        if rows:
            for key, dato in rows:
                dic[key] = pickle.loads(dato)
        return dic

    def pack(self) -> None:
        """Compacta la base de datos."""
        # Note: VACUUM cannot be run inside a transaction
        if self._local_conn:
            # If we are in a transaction we can't vacuum.
            # We skip it or we could close/reopen, but that's complex for this context.
            return
        conn = self._get_connection()
        try:
            conn.execute("VACUUM")
        finally:
            conn.close()

    def zap(self) -> None:
        self._execute(f"DELETE FROM {self.tabla}", is_write=True)


class Tickets:
    """
    Tickets para trabajar con varios procesos a la vez. Usado en los torneos
    """

    def __init__(self, path: str, get_dic_data: Callable):
        self.path = path
        self.get_dic_data = get_dic_data
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.path, timeout=10.0) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS TICKETS (REF TEXT PRIMARY KEY, PID INTEGER, START_TIME REAL)
                """
            )

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10.0)
        conn.isolation_level = None
        return conn

    def get_ticket(self) -> str | None:
        retries = 10
        base_delay = 0.05

        for attempt in range(retries):
            conn = self._get_connection()  # Obtenemos conexión manual
            try:
                conn.execute("BEGIN IMMEDIATE")
                ticket = self._assign_ticket(conn)

                if ticket:
                    conn.commit()
                else:
                    conn.rollback()

                return ticket

            except sqlite3.OperationalError as exc:
                if "locked" in str(exc).lower() and attempt < retries - 1:
                    delay = base_delay * (2**attempt) + random.random() * 0.1
                    time.sleep(delay)
                    continue
                raise
            finally:
                conn.close()
        return None

    def _assign_ticket(self, conn: sqlite3.Connection) -> str | None:
        dic_data = self.get_dic_data()
        if not dic_data:
            return None

        current_pid = os.getpid()
        current_start_time = psutil.Process(current_pid).create_time()

        # 1. Crear una tabla temporal para nuestras referencias actuales
        conn.execute("CREATE TEMPORARY TABLE IF NOT EXISTS current_refs (ref TEXT)")
        conn.execute("DELETE FROM current_refs")  # Limpiar por si acaso
        conn.executemany("INSERT INTO current_refs (ref) VALUES (?)", [(r,) for r in dic_data])

        # 2. Buscar referencias que NO están en la tabla TICKETS (usando un EXCEPT o LEFT JOIN)
        # Esta query devuelve las refs que están en nuestra lista pero no en la DB
        row = conn.execute("""
            SELECT ref FROM current_refs 
            WHERE ref NOT IN (SELECT REF FROM TICKETS) 
            LIMIT 1
        """).fetchone()

        if row:
            ref = row[0]
            conn.execute(
                "INSERT INTO TICKETS (REF, PID, START_TIME) VALUES (?, ?, ?)", (ref, current_pid, current_start_time)
            )
            return dic_data[ref]

        # 3. Si no hay nuevas, intentar reclamar una de un PID dead
        cursor = conn.execute("""
            SELECT t.REF, t.PID, t.START_TIME 
            FROM TICKETS t
            JOIN current_refs c ON t.REF = c.ref
        """)
        for ref, pid, p_start_time in cursor:
            if not self._is_alive(pid, p_start_time):
                conn.execute(
                    "UPDATE TICKETS SET PID = ?, START_TIME = ? WHERE REF = ?", (current_pid, current_start_time, ref)
                )
                return dic_data[ref]

        return None

    @staticmethod
    def _is_alive(pid: int, start_time: float) -> bool:
        try:
            p = psutil.Process(pid)
            # Verificamos existencia y que no sea un PID reciclado
            return p.is_running() and abs(p.create_time() - start_time) < 1.0
        except (psutil.NoSuchProcess, psutil.AccessDenied, ProcessLookupError):
            return False


def check_table_in_db(path_db: str, table: str) -> bool:
    with sqlite3.connect(path_db) as connection:
        cursor = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1;",
            (table,),
        )
        return cursor.fetchone() is not None


def list_tables(path_db: str) -> list[str]:
    query = """
        SELECT name
        FROM sqlite_master
        WHERE type='table'
        AND name NOT LIKE 'sqlite_%'
        ORDER BY name;
    """
    with sqlite3.connect(path_db) as connection:
        cursor = connection.execute(query)
        return [row[0] for row in cursor.fetchall()]


def remove_table(path_db: str, table: str) -> None:
    query = f'DROP TABLE IF EXISTS "{table}";'

    with sqlite3.connect(path_db) as connection:
        connection.execute(query)
        connection.execute("VACUUM;")
