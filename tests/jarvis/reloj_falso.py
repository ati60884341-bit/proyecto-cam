from datetime import datetime, timedelta

INICIO = datetime(2026, 11, 27, 12, 0, 0)


class Reloj:
    def __init__(self):
        self.t = INICIO

    def __call__(self):
        return self.t

    def avanzar(self, segundos):
        self.t += timedelta(seconds=segundos)
