"""Ayudante de pruebas: un GUION es una conversacion de varios turnos con Jarvis sobre un entorno falso y un reloj
controlado. Cada `dice` devuelve el `Resultado` del turno; `espera` mueve el reloj (vencimientos y caducidad)."""
from app.jarvis.nucleo import Entrada, Jarvis
from entorno_falso import EntornoFalso
from reloj_falso import Reloj

ZONAS = ["Ingreso", "Patio", "Estacionamiento", "Pasillo"]


class Guion:
    def __init__(self, jarvis, reloj):
        self.jarvis = jarvis
        self.reloj = reloj

    def dice(self, frase, origen="texto", *alternativas):
        """`origen` 'texto' (escrito) o 'voz'; con voz, `alternativas` son las otras hipotesis del reconocedor."""
        if origen == "voz":
            return self.jarvis.procesar(Entrada(frase, origen="voz", hipotesis=(frase, *alternativas)))
        return self.jarvis.procesar(Entrada(frase, origen="texto"))

    def espera(self, segundos):
        self.reloj.avanzar(segundos)


def nuevo_guion(zonas=ZONAS, **entorno):
    """(Guion, EntornoFalso): un Jarvis nuevo con el entorno y el reloj del guion."""
    reloj = Reloj()
    ent = EntornoFalso(zonas=tuple(zonas))
    for atributo, valor in entorno.items():
        setattr(ent, atributo, valor)
    return Guion(Jarvis(ent, lambda: list(zonas), ahora=reloj), reloj), ent
