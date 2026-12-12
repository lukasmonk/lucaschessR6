"""Qt background worker and indeterminate progress dialog for serious-blunder confirmation."""
import threading
import time

from PySide6 import QtCore, QtWidgets

from Code.PlayAgainstEngine import SeriousBlunders


class SeriousBlunderWorker(QtCore.QThread):
    """Runs deep Stockfish 19 confirmation off the Qt main thread."""

    stage_changed = QtCore.Signal(str)
    validation_finished = QtCore.Signal(object)

    def __init__(self, request: SeriousBlunders.ValidationRequest, parent=None):
        super().__init__(parent)
        self.request = request
        self._cancel_event = threading.Event()
        self._lock = threading.Lock()
        self._cancel_reason: str | None = None
        self._active_engine = None

    def _register_engine(self, engine):
        with self._lock:
            self._active_engine = engine
            should_terminate = engine is not None and self._cancel_event.is_set()
        if should_terminate:
            SeriousBlunders.terminate_engine(engine)

    def _get_cancel_reason(self) -> str:
        with self._lock:
            return self._cancel_reason or "cancelled"

    def request_cancel(self, reason: str = "cancelled"):
        """Thread-safe cancellation that also terminates any running Stockfish process."""
        with self._lock:
            if self._cancel_reason is None:
                self._cancel_reason = reason
            self._cancel_event.set()
            engine = self._active_engine
        if engine is not None:
            SeriousBlunders.terminate_engine(engine)

    def run(self):
        try:
            result = SeriousBlunders.run_deep_validation(
                self.request,
                progress_callback=self.stage_changed.emit,
                cancel_event=self._cancel_event,
                cancel_reason_fn=self._get_cancel_reason,
                engine_register_cb=self._register_engine,
            )
        except Exception as exc:
            result = SeriousBlunders.ValidationResult(
                validation_id=self.request.validation_id,
                session_id=self.request.session_id,
                move_id=self.request.move_id,
                stop_message=None,
                notice="Validación inconclusa. Puedes continuar.",
                decision="warning",
                status="error",
                audit={"validation_id": self.request.validation_id, "error": str(exc)},
            )
        finally:
            with self._lock:
                engine = self._active_engine
                self._active_engine = None
            if engine is not None:
                SeriousBlunders.terminate_engine(engine)

        self.validation_finished.emit(result)


class SeriousBlunderProgressDialog(QtWidgets.QDialog):
    """Non-blocking indeterminate progress indicator shown during deep Stockfish confirmation."""

    cancel_requested = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Validating potential serious blunder...")
        self.setModal(False)
        self.setWindowFlags(
            QtCore.Qt.WindowType.Dialog
            | QtCore.Qt.WindowType.CustomizeWindowHint
            | QtCore.Qt.WindowType.WindowTitleHint
        )
        self.setMinimumWidth(420)

        self._started_mono = time.monotonic()

        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(10)

        self.lb_title = QtWidgets.QLabel("Validating potential serious blunder...", self)
        font = self.lb_title.font()
        font.setBold(True)
        self.lb_title.setFont(font)
        layout.addWidget(self.lb_title)

        self.lb_stage = QtWidgets.QLabel("Starting Stockfish 19...", self)
        self.lb_stage.setWordWrap(True)
        layout.addWidget(self.lb_stage)

        self.progress_bar = QtWidgets.QProgressBar(self)
        self.progress_bar.setRange(0, 0)  # Indeterminate progress indicator
        self.progress_bar.setTextVisible(False)
        layout.addWidget(self.progress_bar)

        footer = QtWidgets.QHBoxLayout()
        self.lb_elapsed = QtWidgets.QLabel("Elapsed: 00:00", self)
        footer.addWidget(self.lb_elapsed)
        footer.addStretch(1)

        self.bt_cancel = QtWidgets.QPushButton("Cancel", self)
        self.bt_cancel.clicked.connect(self._on_cancel_clicked)
        footer.addWidget(self.bt_cancel)
        layout.addLayout(footer)

        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._update_elapsed)
        self._timer.start()

    def _on_cancel_clicked(self):
        self.bt_cancel.setEnabled(False)
        self.lb_stage.setText("Cancelling validation...")
        self.cancel_requested.emit()

    def set_stage(self, stage_text: str):
        self.lb_stage.setText(stage_text)

    def _update_elapsed(self):
        elapsed = int(time.monotonic() - self._started_mono)
        minutes, seconds = divmod(elapsed, 60)
        self.lb_elapsed.setText(f"Elapsed: {minutes:02d}:{seconds:02d}")

    def close_and_cleanup(self):
        if self._timer.isActive():
            self._timer.stop()
        self.hide()
        self.deleteLater()

    def reject(self):
        # Prevent Escape key from dismissing silently without triggering cancellation
        if self.bt_cancel.isEnabled():
            self._on_cancel_clicked()
