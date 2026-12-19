import gc

from PySide6 import QtCore


class GarbageCollector(QtCore.QObject):
    """
    A class that runs garbage collection periodically on the GUI thread.
    """

    def __init__(self, parent: QtCore.QObject | None = None, interval_seconds: int = 30):
        """
        Initialize the GarbageCollector.

        Args:
            parent: The parent QObject.
            interval_seconds: The interval in seconds between garbage collections.
        """
        super().__init__(parent)
        self.interval_seconds: int = int(interval_seconds)
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(self.interval_seconds * 1000)
        self._timer.setSingleShot(False)
        self._timer.timeout.connect(self._on_timeout)
        self._running: bool = False

    @QtCore.Slot()
    def _on_timeout(self) -> None:
        """
        Called when the timer times out.

        La recolección debe hacerse siempre en el hilo de la interfaz: si se ejecuta en
        otro hilo, PySide destruiría objetos de Qt (widgets, diálogos) fuera del hilo de
        la GUI y la aplicación moriría con un segfault.
        """
        try:
            gc.collect()
        except Exception:
            pass

    def start(self) -> None:
        """
        Starts the garbage collector timer.
        """
        if self._running:
            return
        self._running = True
        self._timer.start()

    def stop(self) -> None:
        """
        Stops the garbage collector timer.
        """
        self._timer.stop()
        self._running = False
