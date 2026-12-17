"""Orbe de Jarvis: un globo estelar que cambia de forma segun lo que hace el asistente.

reposo      globo de estrellas con sus constelaciones, respirando despacio
escuchando  una malla cubre el globo y ondula con la voz
pensando    el globo colapsa en espiral hasta ser un agujero negro con disco de luz
hablando    el agujero negro lanza chorros de luz al ritmo de la respuesta
apagado     globo gris y quieto con una raya roja (microfono apagado)

Se dibuja con QPainter (sin OpenGL) y solo anima mientras se ve y hace falta: oculto o apagado y asentado no gasta CPU.
"""
import math

import numpy as np
from PySide6.QtCore import QElapsedTimer, QLineF, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget

ESTADOS = ("reposo", "escuchando", "pensando", "hablando", "apagado")

FONDO = QColor("#05070d")
# destino de cada estado: m colapso, w malla, j chorros, g gris, sp velocidad, e energia, al brillo, au ritmo de la voz
_AJUSTES = {
    "reposo": dict(m=0, w=0, j=0, g=0, sp=0.3, e=0.15, al=0.7, au=0, a=(54, 214, 201), b=(74, 168, 255)),
    "escuchando": dict(m=0, w=1, j=0, g=0, sp=0.7, e=1.0, al=0.95, au=1.0, a=(54, 214, 201), b=(74, 168, 255)),
    "pensando": dict(m=1, w=0, j=0, g=0, sp=1.6, e=0.5, al=0.95, au=0, a=(139, 149, 255), b=(192, 139, 255)),
    "hablando": dict(m=1, w=0, j=1, g=0, sp=1.0, e=1.0, al=1.0, au=1.6, a=(127, 227, 218), b=(255, 255, 255)),
    "apagado": dict(m=0, w=0, j=0, g=1, sp=0.0, e=0.0, al=0.35, au=0, a=(107, 114, 128), b=(107, 114, 128)),
}
_ESCALARES = ("w", "j", "g", "sp", "e", "al")

N_PARTICULAS = 180
RADIO_GLOBO = 52.0
NL, NN = 8, 16                      # anillos y meridianos de la malla
CUADROS_ACTIVO_MS, CUADROS_REPOSO_MS = 33, 66


def estado_orbe(microfono_activo, grabando, reconociendo, escuchando, pensando, hablando):
    """Que estado mostrar. Hablar gana a todo (tambien una orden escrita); luego pensar, escuchar y, si el microfono
    esta activo y en silencio, reposo. Sin nada en marcha, apagado."""
    if hablando:
        return "hablando"
    if reconociendo or pensando:
        return "pensando"
    if grabando or escuchando:
        return "escuchando"
    return "reposo" if microfono_activo else "apagado"


def _rotar(p, ax, ay):
    """Gira (n,3) alrededor de x y luego de y; devuelve x, y, z."""
    c, s = math.cos(ax), math.sin(ax)
    y = p[:, 1] * c - p[:, 2] * s
    z = p[:, 1] * s + p[:, 2] * c
    c, s = math.cos(ay), math.sin(ay)
    return p[:, 0] * c + z * s, y, -p[:, 0] * s + z * c


def _hash(i):
    s = np.sin(i * 127.1) * 43758.5453
    return s - np.floor(s)


class _Geometria:
    """Todo lo que no cambia entre cuadros: el globo, la ruta de cada estrella hacia el disco, las constelaciones y la malla."""

    def __init__(self):
        k = np.arange(N_PARTICULAS)
        y = 1 - 2 * (k + 0.5) / N_PARTICULAS
        r = np.sqrt(1 - y * y)
        t = k * 2.399963
        self.globo = np.stack([np.cos(t) * r, y, np.sin(t) * r], axis=1) * RADIO_GLOBO
        self.ang3 = np.arctan2(self.globo[:, 2], self.globo[:, 0]) * 3
        self.radio_disco = 26 + _hash(k + 1) ** 1.5 * 40
        self.ang0 = _hash(k + 2) * 2 * math.pi
        self.alto_disco = (_hash(k + 3) - 0.5) * 3
        self.retraso = _hash(k + 4)
        self.indice = k / N_PARTICULAS
        self.estrellas = np.arange(0, N_PARTICULAS, 3)
        pts = self.globo[self.estrellas]
        sep = math.sqrt(4 * math.pi * RADIO_GLOBO ** 2 / len(pts))
        d = np.linalg.norm(pts[:, None, :] - pts[None, :, :], axis=2)
        i, j = np.where(np.triu(d < 1.37 * sep, 1))
        self.aristas = (self.estrellas[i], self.estrellas[j])
        th = np.arange(NL + 1) / NL * math.pi
        ph = np.arange(NN) / NN * 2 * math.pi
        self.malla = np.stack([np.outer(np.sin(th), np.cos(ph)), np.outer(np.cos(th), np.ones(NN)),
                               np.outer(np.sin(th), np.sin(ph))], axis=2).reshape(-1, 3) * RADIO_GLOBO
        self.malla_ang3 = np.arctan2(self.malla[:, 2], self.malla[:, 0]) * 3


_GEO = None


def _geometria():
    global _GEO
    if _GEO is None:
        _GEO = _Geometria()
    return _GEO


class OrbeJarvis(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._geo = _geometria()
        self._estado = "reposo"
        self._nivel = None                       # volumen real (0..1); None = movimiento de voz simulado
        self._t_nivel = 0.0                      # cuando llego (si nadie lo renueva, vuelve la simulacion)
        self._lev = 0.0
        self._t = 0.0
        self._fase = 1.0
        self._giro = 0.0
        self._m = 0.0
        self._v = {n: _AJUSTES["reposo"][n] for n in _ESCALARES}
        self._a = np.array(_AJUSTES["reposo"]["a"], float)
        self._b = np.array(_AJUSTES["reposo"]["b"], float)
        self._reloj = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFixedSize(150, 150)
        self.setToolTip("Jarvis")

    # ---------------- estado ----------------
    @property
    def estado(self):
        return self._estado

    colapso = property(lambda self: self._m)
    malla = property(lambda self: self._v["w"])
    chorro = property(lambda self: self._v["j"])
    gris = property(lambda self: self._v["g"])
    nivel = property(lambda self: self._nivel if self._nivel is not None else self._lev)

    def set_estado(self, estado):
        if estado not in ESTADOS:
            raise ValueError(f"estado desconocido: {estado}")
        self._estado = estado
        self._sincronizar_timer()

    def set_nivel(self, nivel):
        """Volumen real del microfono o de la voz de Jarvis (0..1); sin llamarlo, la voz se simula."""
        self._nivel = min(1.0, max(0.0, float(nivel)))
        self._t_nivel = self._t

    def necesita_animar(self):
        if self._estado != "apagado":
            return True
        t = _AJUSTES["apagado"]
        return (abs(self._m - t["m"]) > 0.002 or any(abs(self._v[n] - t[n]) > 0.002 for n in _ESCALARES)
                or float(np.abs(self._a - t["a"]).max()) > 0.5)

    def intervalo_ms(self):
        return CUADROS_REPOSO_MS if self._estado == "reposo" else CUADROS_ACTIVO_MS

    def animando(self):
        return self._timer.isActive()

    # ---------------- animacion ----------------
    def avanzar(self, dt):
        """Adelanta la animacion dt segundos (lo llama el temporizador; las pruebas lo llaman a mano)."""
        t = _AJUSTES[self._estado]
        self._t += dt
        self._m += (t["m"] - self._m) * (1 - math.exp(-dt * 1.8))
        k_malla = 1 - math.exp(-dt * 3)
        k = 1 - math.exp(-dt * 5)
        self._v["w"] += (t["w"] - self._v["w"]) * k_malla
        for n in ("j", "g", "sp", "e", "al"):
            self._v[n] += (t[n] - self._v[n]) * k
        self._a += (np.array(t["a"], float) - self._a) * k
        self._b += (np.array(t["b"], float) - self._b) * k
        avance = dt * self._v["sp"] * 0.96
        self._fase += avance
        self._giro += avance * 0.4 * (1 - self._m)
        if t["au"]:
            real = self._nivel is not None and self._t - self._t_nivel < 0.5
            objetivo = (self._nivel if real else
                        0.55 + 0.45 * math.sin(self._t * 7 * t["au"]) * math.sin(self._t * 2.3 * t["au"] + 1))
        else:
            objetivo = 0.0
        self._lev += (objetivo - self._lev) * (1 - math.exp(-dt * 12))

    def _tick(self):
        dt = min(0.1, self._reloj.restart() / 1000.0)
        self.avanzar(dt)
        self.update()
        if not self.necesita_animar():
            self._timer.stop()

    def _sincronizar_timer(self):
        if self.isVisible() and self.necesita_animar():
            self._timer.setInterval(self.intervalo_ms())
            if not self._timer.isActive():
                self._reloj.start()
                self._timer.start()
        elif not self.isVisible():
            self._timer.stop()

    def showEvent(self, evento):
        super().showEvent(evento)
        self._sincronizar_timer()

    def hideEvent(self, evento):
        super().hideEvent(evento)
        self._timer.stop()

    # ---------------- dibujo ----------------
    def _color(self, f, alfa):
        c = self._a + (self._b - self._a) * f
        return QColor(int(c[0]), int(c[1]), int(c[2]), int(255 * min(1.0, max(0.0, alfa * self._v["al"]))))

    def _brillo(self, painter, x, y, radio, f, alfa):
        g = QRadialGradient(QPointF(x, y), radio)
        g.setColorAt(0, self._color(f, alfa))
        g.setColorAt(1, self._color(f, 0))
        painter.setBrush(g)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(x, y), radio, radio)

    def _estrella(self, painter, x, y, r, f, alfa):
        self._brillo(painter, x, y, r * 3.2, f, alfa)
        painter.setBrush(QColor(255, 255, 255, int(230 * alfa * self._v["al"])))
        painter.drawEllipse(QPointF(x, y), r * 0.55, r * 0.55)
        painter.setPen(QPen(self._color(f, alfa * 0.8), 0.8))
        painter.drawLines([QLineF(x - r * 4.5, y, x + r * 4.5, y), QLineF(x, y - r * 4.5, x, y + r * 4.5)])
        painter.setPen(Qt.PenStyle.NoPen)

    def _posiciones(self):
        """Posicion 3D (ya girada) de cada particula, mas lo que hace falta para pintarla."""
        g, m, w, lev, e_en = self._geo, self._m, self._v["w"], self._lev, self._v["e"]
        ph = self._fase
        e = np.clip(m * 1.5 - g.retraso * 0.5, 0, 1)
        e = e * e * (3 - 2 * e)
        a = g.ang0 + ph * 1.4 * 30 / g.radio_disco
        desp = w * lev * 0.26 * np.sin(g.globo[:, 1] * 0.13 - ph * 7) * (0.55 + 0.45 * np.sin(g.ang3 + ph * 2))
        s = (1 + lev * e_en * 0.08 * (1 - m)) * (1 + desp * (1 - m))
        px = g.globo[:, 0] * s * (1 - e) + np.cos(a) * g.radio_disco * e
        py = g.globo[:, 1] * s * (1 - e) + g.alto_disco * e
        pz = g.globo[:, 2] * s * (1 - e) + np.sin(a) * g.radio_disco * e
        sw = e * (1 - e) * 5
        cs, sn = np.cos(sw), np.sin(sw)
        x, y, z = _rotar(np.stack([px * cs + pz * sn, py, -px * sn + pz * cs], axis=1), 0.32, self._giro)
        return x, y, z, e, a

    def paintEvent(self, evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(FONDO)
        p.drawRoundedRect(QRectF(self.rect()), 10, 10)
        lado = min(self.width(), self.height())
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(lado / 200, lado / 200)
        g, m, w, lev = self._geo, self._m, self._v["w"], self._lev
        x, y, z, e, a = self._posiciones()
        k = 260 / (260 - z)
        sx, sy = x * k, y * k
        prof = np.clip((z + 60) / 120, 0.1, 1)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)

        # constelaciones: se estiran y apagan mientras las estrellas caen al disco, y se atenuan con la malla
        ga = (1 - m) ** 1.5 * 0.55 * (1 - 0.6 * w)
        if ga > 0.01:
            ia, ib = g.aristas
            for n in range(len(ia)):
                p.setPen(QPen(self._color(n / len(ia), ga * (0.5 + 0.5 * (prof[ia[n]] + prof[ib[n]]) / 2)), 0.9))
                p.drawLine(QPointF(sx[ia[n]], sy[ia[n]]), QPointF(sx[ib[n]], sy[ib[n]]))
        p.setPen(Qt.PenStyle.NoPen)

        # malla de escucha
        wm = w * (1 - m)
        if wm > 0.02:
            self._pintar_malla(p, wm)

        # particulas: primero las de atras, luego el agujero, luego las de adelante
        f = g.indice * (1 - e) + (1 - (g.radio_disco - 26) / 40) * e
        br = prof * (1 - e) + (0.35 + 0.6 * (0.5 - 0.5 * np.cos(a))) * e
        radio = (0.7 + 1.0 * prof) * (1 - e) + 1.3 * e
        atras = np.where(z < 0)[0]
        delante = np.where(z >= 0)[0]
        for i in atras:
            p.setBrush(self._color(f[i], br[i]))
            p.drawEllipse(QPointF(sx[i], sy[i]), radio[i], radio[i])
            if m > 0.6 and e[i] > 0.8 and g.radio_disco[i] < 52:   # luz doblada por encima del agujero
                rr = g.radio_disco[i] * 0.8
                lx = math.cos(a[i]) * rr
                p.setBrush(self._color(f[i], br[i] * 0.7 * m * m))
                p.drawEllipse(QPointF(lx, -math.sqrt(max(0.0, rr * rr - lx * lx)) * 0.9), 1.1, 1.1)
        horizonte = min(1.0, m * 1.3) * 23
        if m > 0.03:
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            p.setBrush(FONDO)
            p.drawEllipse(QPointF(0, 0), horizonte, horizonte)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(self._color(0.9, 0.9 * m), 2.4 + lev * self._v["e"] * 2))
            p.drawEllipse(QPointF(0, 0), horizonte + 0.5, horizonte + 0.5)
            p.setPen(QPen(self._color(0.5, 0.18 * m), 6))
            p.drawEllipse(QPointF(0, 0), horizonte + 2, horizonte + 2)
            p.setPen(Qt.PenStyle.NoPen)
        for i in delante:
            p.setBrush(self._color(f[i], br[i]))
            p.drawEllipse(QPointF(sx[i], sy[i]), radio[i], radio[i])

        # estrellas grandes con destello (solo mientras es globo)
        for n, i in enumerate(g.estrellas):
            if n % 3 == 0:
                alfa = (1 - e[i]) * prof[i] * (1 - 0.5 * w)
                if alfa > 0.15:
                    self._estrella(p, sx[i], sy[i], 1.8, g.indice[i], alfa)
        if m < 1:
            self._brillo(p, 0, 0, 16 * (1 - m), 0.5, (1 - m) * 0.6)

        # chorros de luz del agujero al hablar
        if m > 0.7:
            j = self._v["j"]
            largo = (10 + 6 * (1 - j) + j * lev * self._v["e"] * 52) * m
            for sg in (-1, 1):
                gr = QLinearGradient(0, sg * horizonte, 0, sg * (horizonte + largo))
                gr.setColorAt(0, self._color(1, 0.95 * m))
                gr.setColorAt(1, self._color(0, 0))
                p.setPen(QPen(gr, 3))
                p.drawLine(QPointF(0, sg * horizonte), QPointF(0, sg * (horizonte + largo)))

        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if self._v["g"] > 0.5:                      # microfono apagado: raya roja
            p.setPen(QPen(QColor(255, 107, 107), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(-34, 34), QPointF(34, -34))
        p.end()

    def _pintar_malla(self, p, wm):
        g, m, lev = self._geo, self._m, self._lev
        desp = self._v["w"] * lev * 0.26 * np.sin(g.malla[:, 1] * 0.13 - self._fase * 7) * (
            0.55 + 0.45 * np.sin(g.malla_ang3 + self._fase * 2))
        pts = g.malla * (1 + desp)[:, None] * (1 + lev * self._v["e"] * 0.08)
        x, y, z = _rotar(pts, 0.32, self._giro)
        k = 260 / (260 - z)
        sx, sy = (x * k).reshape(NL + 1, NN), (y * k).reshape(NL + 1, NN)
        prof = np.clip((z + 60) / 120, 0.1, 1).reshape(NL + 1, NN)
        for i in range(NL + 1):
            for j in range(NN):
                a = QPointF(sx[i, j], sy[i, j])
                p.setPen(QPen(self._color(i / NL, 0.6 * wm * prof[i, j]), 1))
                p.drawLine(a, QPointF(sx[i, (j + 1) % NN], sy[i, (j + 1) % NN]))
                if i < NL:
                    p.drawLine(a, QPointF(sx[i + 1, j], sy[i + 1, j]))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(self._color(i / NL, 0.9 * wm * prof[i, j]))
                p.drawEllipse(a, 1 + 0.9 * prof[i, j], 1 + 0.9 * prof[i, j])
