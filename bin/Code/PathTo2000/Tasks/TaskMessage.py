from PySide6 import QtCore, QtGui, QtWidgets

from Code.PathTo2000 import Data2000
from Code.QT import Colocacion, Controles, QTDialogs

# Colores de acento sugeridos según el tipo de tarea
INFO, TRAIN, TEST, WARNING = "#2F80ED", "#2E7D32", "#8E44AD", "#E67E22"


class TaskDialog(QtWidgets.QDialog):
    """Diálogo de presentación de tarea.

    title      : título grande (cabecera)
    objective  : texto del objetivo, multilínea, admite <b>, <br>, <ul>...
    tasks      : lista opcional de str -> se muestran numeradas
    key        : clave para recordar "no volver a mostrar" (None = sin checkbox)
    icon       : ruta de imagen
    accent     : color base (de la cabecera se deriva el degradado)
    """

    # ------------------------------------------------------------- construcción
    def __init__(self, parent, title, objective="", tasks=None, key=None,
                 svg_path=None, accent=INFO, width=620):
        super().__init__(parent)
        self._key = key
        self._drag_pos: QtCore.QPoint | None = None
        self._anim = None
        self.dont_show_again = False
        self.chk = None

        self.setModal(True)
        self.setWindowFlags(QtCore.Qt.WindowType.Dialog | QtCore.Qt.WindowType.FramelessWindowHint)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowOpacity(0.0)

        ly_outer = Colocacion.V()
        m = 18
        ly_outer.setContentsMargins(m, m, m, m)

        self.card = QtWidgets.QFrame(self)
        self.card.setObjectName("card")
        self.card.setStyleSheet("QFrame#card {background:#FFFFFF; border-radius:14px;}")
        ly_outer.addWidget(self.card)
        sh = QtWidgets.QGraphicsDropShadowEffect(self)
        sh.setBlurRadius(38)
        sh.setOffset(0, 6)
        sh.setColor(QtGui.QColor(0, 0, 0, 110))
        self.card.setGraphicsEffect(sh)

        ly_card = Colocacion.V(self.card)
        ly_card.margen(0)
        ly_card.setSpacing(0)
        ly_card.control(self._build_header(title, svg_path, accent))
        ly_card.control(self._build_body(objective, tasks, accent))
        ly_card.relleno(1)
        ly_card.control(self._build_footer(accent))

        self.setLayout(ly_outer)
        self._fit(width, m)

    def _build_header(self, title, svg_path, accent) -> QtWidgets.QWidget:
        head = QtWidgets.QFrame(self)
        head.setObjectName("header")
        c1 = QtGui.QColor(accent).lighter(108).name()
        c2 = QtGui.QColor(accent).darker(140).name()
        head.setStyleSheet(f"""
            QFrame#header {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c1}, stop:1 {c2});
                border-top-left-radius:14px; border-top-right-radius:14px;
            }}""")

        lay = Colocacion.H(head)
        lay.setContentsMargins(22, 18, 12, 18)
        lay.setSpacing(16)

        if svg_path is not None:
            lay.addWidget(self._icon_widget(svg_path), 0, QtCore.Qt.AlignmentFlag.AlignTop)

        col = Colocacion.V()
        col.setSpacing(7)

        lbl = Controles.LB(self, title)
        lbl.setWordWrap(True)
        f = QtGui.QFont(self.font())
        f.setPointSize(21)
        f.setBold(True)
        lbl.setFont(f)
        lbl.setStyleSheet("color:white; background:transparent;")
        col.control(lbl)
        lay.addLayout(col, 1)

        btn = Controles.PB(self, "✕", self.reject)
        btn.setFixedSize(28, 28)
        btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet("""
            QPushButton {color:rgba(255,255,255,200); background:transparent;
                         border:none; font-size:15px;}
            QPushButton:hover {background:rgba(255,255,255,50); border-radius:14px; color:white;}
        """)
        lay.addWidget(btn, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        return head

    def _icon_widget(self, icon_path) -> Controles.LB:
        lbl = Controles.LB(self)
        sz = 64
        ico = QTDialogs.fsvg2ico(icon_path, sz)
        pm = ico.pixmap(QtCore.QSize(sz, sz))
        lbl.setPixmap(pm)
        lbl.setFixedSize(sz, sz)
        lbl.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        return lbl

    def _build_body(self, objective, tasks, accent) -> QtWidgets.QWidget:
        body = QtWidgets.QWidget(self)
        body.setStyleSheet("background:#FFFFFF;")
        lay = Colocacion.V(body)
        lay.setContentsMargins(24, 20, 24, 14)
        lay.setSpacing(14)

        if objective:
            lbl = Controles.LB(self, objective)
            lbl.setWordWrap(True)
            lbl.setTextFormat(QtCore.Qt.TextFormat.RichText)
            lbl.setOpenExternalLinks(True)
            lbl.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse
                                        | QtCore.Qt.TextInteractionFlag.LinksAccessibleByMouse)
            f = QtGui.QFont(self.font())
            f.setPointSize(12)
            lbl.setFont(f)
            lbl.setStyleSheet("color:#333333;")
            lay.addWidget(lbl)

        for i, txt in enumerate(tasks or [], 1):
            row = Colocacion.H()
            row.setSpacing(12)
            num = Controles.LB(self, str(i))
            num.setFixedSize(26, 26)
            num.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            num.setStyleSheet(f"background:{accent}; color:white; border-radius:13px;"
                              f"font-size:12px; font-weight:bold;")
            text = Controles.LB(self, txt)
            text.setWordWrap(True)
            text.setTextFormat(QtCore.Qt.TextFormat.RichText)
            f = QtGui.QFont(self.font())
            f.setPointSize(11)
            text.setFont(f)
            text.setStyleSheet("color:#3A3A3A;")
            row.addWidget(num, 0, QtCore.Qt.AlignmentFlag.AlignTop)
            row.addWidget(text, 1)
            lay.addLayout(row)
        lay.addStretch(1)

        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea {border:none; background:#FFFFFF;}")
        self.scroll.setWidget(body)
        return self.scroll

    def _build_footer(self, accent) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        w.setStyleSheet("background:#FFFFFF; border-bottom-left-radius:14px;"
                        "border-bottom-right-radius:14px;")
        lay = Colocacion.V(w)
        lay.setContentsMargins(24, 0, 24, 20)
        lay.setSpacing(14)

        line = QtWidgets.QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background:#ECECEC; border:none;")
        lay.addWidget(line)

        row = Colocacion.H()
        row.espacio(12)
        if self._key:
            chk = Controles.CHB(self, _("Do not show again"), False)
            chk.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            f = QtGui.QFont(self.font())
            f.setPointSize(10)
            chk.setFont(f)
            chk.setStyleSheet("color:#6B6B6B;")
            row.controlc(chk)
            self.chk = chk
        row.addStretch(1)

        self.btn_accept = Controles.PB(self, _("Continue"), self.accept)
        self.btn_accept.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.btn_accept.setDefault(True)
        self.btn_accept.setAutoDefault(True)
        self.btn_accept.setMinimumSize(160, 44)
        light = QtGui.QColor(accent).lighter(115).name()
        dark = QtGui.QColor(accent).darker(115).name()
        self.btn_accept.setStyleSheet(f"""
            QPushButton {{background:{accent}; color:white; border:none; border-radius:10px;
                          padding:8px 28px; font-size:15px; font-weight:bold;}}
            QPushButton:hover {{background:{light};}}
            QPushButton:pressed {{background:{dark};}}
        """)
        self.btn_accept.clicked.connect(self.accept)
        row.addWidget(self.btn_accept, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(row)
        return w

    # ---------------------------------------------------------------- tamaño
    def _fit(self, width: int, m: int) -> None:
        avail = (self.screen() or QtWidgets.QApplication.primaryScreen()).availableGeometry()
        width = min(width, avail.width() - 2 * m - 40)
        self.setFixedWidth(width + 2 * m)
        self.adjustSize()
        # noinspection unresolved-references
        self.layout().activate()
        max_h = int(avail.height() * 0.88)
        if self.height() > max_h:  # objetivo muy largo -> scroll
            self.scroll.setMaximumHeight(max(150, self.scroll.height() - (self.height() - max_h)))
            self.adjustSize()
        self._center()

    def _center(self) -> None:
        p = self.parentWidget()
        if p:
            geometry = p.window().frameGeometry()
        else:
            screen = self.screen() or QtWidgets.QApplication.primaryScreen()
            geometry = screen.availableGeometry()
        self.move(geometry.center().x() - self.width() // 2, geometry.center().y() - self.height() // 2)

    # ------------------------------------------------------------- eventos
    def showEvent(self, e):
        super().showEvent(e)
        self._center()
        self._anim = QtCore.QPropertyAnimation(self, b"windowOpacity", self)
        self._anim.setDuration(180)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
        self._anim.start()

    def mousePressEvent(self, e):  # arrastrar por la cabecera/fondo
        if e.button() == QtCore.Qt.MouseButton.LeftButton:
            self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_pos is not None and e.buttons() & QtCore.Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
        super().mouseReleaseEvent(e)

    def accept(self):
        self.dont_show_again = bool(self.chk and self.chk.isChecked())
        super().accept()


def task_message(owner, key, title, message, svg_path, accent=INFO, tasks=None):
    if key is not None:
        db = Data2000.DB2000()
        if not db.is_enabled_task_message(key):
            return

    w = TaskDialog(owner, title, message, key=key, svg_path=svg_path, accent=accent, tasks=tasks)
    try:
        si_desactivar = w.exec() and key is not None and w.dont_show_again
    finally:
        # El diálogo queda con ciclos (botones -> w_parent -> diálogo), así que su wrapper
        # Python solo puede liberarse en un gc. Si ese gc se ejecuta en un hilo distinto del
        # hilo de la interfaz, PySide destruiría QWidgets fuera del hilo de GUI y la aplicación
        # muere con un segfault. Por eso se destruye aquí el objeto C++ en el hilo principal.
        w.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(w, QtCore.QEvent.DeferredDelete)

    if si_desactivar:
        db = Data2000.DB2000()
        db.disable_task_message(key)
