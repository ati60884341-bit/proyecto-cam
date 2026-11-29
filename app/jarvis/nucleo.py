"""Nucleo despachador de Jarvis (spec 5.1): puerta -> normalizador -> intérprete -> riesgo -> acción.

Sin Qt, sin BD y sin LLM. Todo lo que Jarvis hace pasa por aquí: las acciones de bajo riesgo se
ejecutan directo; las que escriben con duda, o de alto impacto, quedan como CONFIRMACION PENDIENTE
(voz, texto o botón, 15 s, y nunca se ejecutan al vencer). `procesar` JAMAS lanza una excepción al
llamador: en un hilo de Qt eso abortaria el proceso."""
import re
import traceback
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Callable, Iterable, Optional, Sequence

from app.jarvis.acciones import (MENSAJE_NADA_QUE_ATENDER, REGISTRO, Entorno, Rechazo, Respuesta, Riesgo,
                                 solo_atendibles_por_voz)
from app.jarvis.activacion import contiene_palabra, elegir_hipotesis, menciona_la_palabra, quitar_palabra
from app.jarvis.confirmacion import GestorDeConfirmacion, Pendiente, clasificar_respuesta
from app.jarvis import dialogo
from app.jarvis.aclaracion import GestorDeAclaracion, completar
from app.jarvis.contexto import Contexto
from app.jarvis.interprete import Intencion, interpretar
from app.jarvis.sugerencias import sugerir
from app.jarvis.normalizador import normalizar
from app.services.asistente_herramientas import sin_tildes
from app.services.asistente_reglas import zonas_mencionadas
from app.services.asistente_sensibilidad import MENSAJE_SENSIBLE_VOZ

MENSAJE_PROHIBIDA = "Eso se hace a mano en pantalla."
MENSAJE_ERROR = "No pude ejecutar eso."
MENSAJE_REPETIR = "No lo escuché con claridad; repítelo."
MENSAJE_UNA_ORDEN = "Dime una orden a la vez."
MENSAJE_POSICION = "Di «jarvis» al principio o al final de la frase."
MENSAJE_ACLARACION_CANCELADA = "No entendí; cancelo la pregunta."
MAXIMO_DE_OPCIONES = 5
MENSAJE_TE_ESCUCHO = "Te escucho."
_ACLARABLES = ("zona", "direccion", "numero")          # faltantes que Jarvis pregunta y espera 10 s
_SIN_PALABRA = (Riesgo.LEER, Riesgo.MOSTRAR, Riesgo.CAMARA)   # solo estas se aclaran por voz sin decir "jarvis"
_CONECTORES = frozenset({"y", "e", "luego", "despues", "ademas", "tambien", "pero", "inmediatamente", "enseguida",
                         "mientras", "antes"})
_ESCRITURA = (Riesgo.ESCRIBIR_BAJO, Riesgo.ESCRIBIR_ALTO, Riesgo.EXTERNO)
# lo que "otra vez" puede repetir y de lo que "acercalo mas" puede hablar: solo acciones YA ejecutadas
_REPETIBLES = frozenset({"zoom_in", "zoom_out", "zoom_reset", "mover", "ampliar", "capturar", "reconectar",
                         "abrir_pantalla"})
# acciones que NO se repiten con 'otra vez' ni con '¿y en el ingreso?': al ejecutarlas se olvida la accion anterior (si no,
# 'otra vez' tras iniciar la ronda repetiria el 'amplia el patio' de antes)
_NO_SE_REPITEN = frozenset({"telegram_prueba", "telegram_evidencia", "generar_reporte", "ronda_iniciar",
                            "ronda_detener"})
_FALTANTE = {"zona": "Indica en qué zona.", "direccion": "Indica hacia dónde.",
             "numero": "Indica el número de la evidencia.", "pantalla": "Indica qué pantalla abrir.",
             "referencia": "Indica cuáles: «todas», una zona o un tipo, o «la última del patio».",
             "deshacer": "Dime qué quieres deshacer: la zona y la acción."}


@dataclass(frozen=True)
class Entrada:
    texto: str
    origen: str = "texto"            # "voz" | "texto"
    hipotesis: tuple = ()            # voz: alternativas del reconocedor, en orden; si esta vacia se usa `texto`


@dataclass(frozen=True)
class Resultado:
    tipo: str   # ejecutado | pendiente | datos | ignorado | faltante | prohibida | error | confirmada | cancelada |
                # vencida | sin_efecto (nada que hacer: se muestra y se dice, no se audita)
    texto_pantalla: str = ""
    texto_hablado: str = ""
    accion: Optional[str] = None     # con direccion: "mover_derecha"
    zona: Optional[str] = None
    consulta: Optional[str] = None   # texto para el asistente de datos, sin la palabra de activacion
    pendiente: Optional[Pendiente] = None
    sensible: bool = False
    confirmada_por: Optional[str] = None   # voz | texto | boton | directa
    texto: str = ""                         # lo que Jarvis realmente uso: la hipotesis elegida o el texto escrito


def _coincide(fila, filtro):
    """La incidencia del contexto cumple lo que el usuario dijo ('esa de sabotaje', 'esa del patio')."""
    for campo, clave in (("Zona", "zona"), ("Tipo", "tipo")):
        if filtro.get(clave) and sin_tildes(str(fila.get(campo, "")).lower()) != sin_tildes(filtro[clave].lower()):
            return False
    return True


def _hora(fila):
    valor = fila.get("FechaHora")
    if isinstance(valor, datetime):
        return valor.strftime("%H:%M")
    return str(valor or "")[11:16]


def _mensaje_de(aclaracion):
    """La pregunta que corresponde a la aclaracion abierta (tambien al repetirla)."""
    if aclaracion.faltante != "eleccion":
        return _FALTANTE[aclaracion.faltante]
    partes = []
    for i, f in enumerate(aclaracion.opciones, 1):
        hora = _hora(f)
        partes.append(f"{i}) {f.get('Tipo', '')} en {f.get('Zona', '')}" + (f" a las {hora}" if hora else ""))
    omitidas = aclaracion.intencion.ranuras.get("omitidas", 0)
    return "¿Cuál? " + "; ".join(partes) + (f" (y {omitidas} más)" if omitidas else "")


def _resultado_fijo(tipo, texto="", **resto):
    return Resultado(tipo, texto_pantalla=texto, texto_hablado=texto, **resto)


def _texto_y_sensible(valor):
    """Un ejecutor devuelve `str`, `(str, sensible)` o una `Respuesta` (pantalla y voz distintas)."""
    if isinstance(valor, Respuesta):
        return valor.pantalla, False
    if isinstance(valor, tuple):
        return str(valor[0]), bool(valor[1])
    return str(valor), False


def _con_sensibilidad(tipo, texto, sensible, **resto):
    """Pantalla con el texto completo; la VOZ de lo sensible solo dice el mensaje neutro (spec 6.2)."""
    hablado = MENSAJE_SENSIBLE_VOZ if sensible else texto
    return Resultado(tipo, texto_pantalla=texto, texto_hablado=hablado, sensible=sensible, **resto)


class Jarvis:
    def __init__(self, entorno: Entorno, zonas: Callable[[], Sequence[str]], alias: Iterable[str] = (),
                 ahora: Callable[[], datetime] = datetime.now):
        self._entorno = entorno
        self._zonas = zonas
        self._ahora = ahora
        self._alias = list(alias)
        self._texto_usado = ""
        self._gestor = GestorDeConfirmacion(ahora)
        self._contexto = Contexto(ahora)
        self._aclaraciones = GestorDeAclaracion(ahora)
        self._sugerencia_viva = None        # (Pendiente, Sugerencia) de la ultima sugerencia propuesta

    # ---------------- API ----------------
    @property
    def contexto(self) -> Contexto:
        return self._contexto

    def recordar_incidencias(self, filas) -> None:
        """El controlador avisa de las incidencias que mostro (respuesta del asistente o pantalla abierta por voz)."""
        try:
            self._contexto.recordar_incidencias(filas)
        except Exception:
            traceback.print_exc()

    def actualizar_alias(self, alias: Iterable[str]) -> None:
        """Cambia los alias de la palabra de activacion sin recrear a Jarvis (p. ej. tras calibrar)."""
        self._alias = list(alias)

    def procesar(self, entrada: Entrada) -> Resultado:
        self._texto_usado = entrada.texto
        try:
            resultado = self._procesar(entrada)
        except Exception:
            traceback.print_exc()
            resultado = _resultado_fijo("error", MENSAJE_ERROR)
        return replace(resultado, texto=self._texto_usado)

    def proponer(self, acciones, origen: str, descripcion: str, sensible: bool = False,
                 hablada: Optional[str] = None) -> Resultado:
        """Deja una confirmacion pendiente (la usan las sugerencias y las acciones de alto impacto). Con `sensible` la
        pantalla dice todo y la VOZ solo el mensaje neutro (spec 6.2c: sugerencia de la regla 1)."""
        try:
            if not acciones or any(nombre not in REGISTRO for nombre, _ in acciones):
                return _resultado_fijo("error", MENSAJE_ERROR)   # nunca una pendiente que no se puede ejecutar
            pendiente = self._gestor.proponer(acciones, origen, descripcion, sensible)
            pregunta = f"{descripcion}. ¿Lo hago?"
            pantalla = f"{pregunta} Di «jarvis, sí» o usa el botón (15 s)."
            hablado = f"{MENSAJE_SENSIBLE_VOZ} ¿Lo hago?" if sensible else f"{hablada or descripcion}. ¿Lo hago?"
            if self._gestor.reemplazada is not None:
                hablado = f"Reemplazo la confirmación anterior. {hablado}"
                pantalla = f"Reemplazo la confirmación anterior. {pantalla}"
            # la VOZ no dice la frase que confirma: un eco residual del altavoz no debe poder confirmar solo
            return Resultado("pendiente", texto_pantalla=pantalla, texto_hablado=hablado, pendiente=pendiente,
                             sensible=sensible)
        except Exception:
            traceback.print_exc()
            return _resultado_fijo("error", MENSAJE_ERROR)

    # los botones y el vencimiento se conectan a slots de Qt: una excepcion no atrapada ahi aborta el proceso
    def aceptar_por_boton(self) -> Resultado:
        return self._segura(lambda: self._aceptar("boton"))

    def cancelar_por_boton(self) -> Resultado:
        return self._segura(self._cancelar)

    def pendiente(self) -> Optional[Pendiente]:
        """La confirmacion viva (la tarjeta de la ventana la muestra) o None."""
        try:
            return self._gestor.pendiente()
        except Exception:
            traceback.print_exc()
            return None

    def revisar_vencimiento(self) -> Optional[Resultado]:
        try:
            vencida = self._gestor.tomar_vencida()
        except Exception:
            traceback.print_exc()
            return None
        if vencida is None:
            return None
        return _resultado_fijo("vencida", "La confirmación venció; no se ejecutó nada.", pendiente=vencida)

    @staticmethod
    def _segura(funcion):
        try:
            return funcion()
        except Exception:
            traceback.print_exc()
            return _resultado_fijo("error", MENSAJE_ERROR)

    # ---------------- flujo ----------------
    def _procesar(self, entrada):
        principal = True
        if entrada.origen == "voz":
            hipotesis = entrada.hipotesis or (entrada.texto,)
            decision = self._decidir_si_o_no_por_voz(hipotesis)
            if decision is not None:
                return decision
            texto = elegir_hipotesis(hipotesis, self._alias)
            if texto is None:
                aclarada = self._aclarar_sin_palabra(hipotesis)
                if aclarada is not None:
                    return aclarada
                if any(menciona_la_palabra(h, self._alias) for h in hipotesis):
                    return Resultado("ignorado", texto_pantalla=MENSAJE_POSICION)    # solo pantalla: no se dice
                return Resultado("ignorado")
            # la hipotesis de menor confianza se acepta para comandos reversibles, pero NO para
            # confirmar ni para escribir: ahi la palabra de activacion debe estar en la principal
            principal = texto == hipotesis[0]
            self._texto_usado = texto
        else:
            texto = entrada.texto

        sin_palabra = quitar_palabra(texto, self._alias)
        normal = normalizar(sin_palabra)
        if not normal:
            return self._frase_vacia(texto, sin_palabra, principal)

        respuesta = self._gestor.respuesta(normal)
        if respuesta and ("?" in sin_palabra or "¿" in sin_palabra):
            if respuesta == "cancelar":
                return self._cancelar()                            # '¿no?' cancela: cancelar es el lado seguro
            return _resultado_fijo("ignorado", MENSAJE_REPETIR)    # '¿si?' es una pregunta, no una respuesta
        if respuesta == "aceptar":
            if not principal:
                return _resultado_fijo("ignorado", MENSAJE_REPETIR)   # ej.: oyo "no" y "jarvis si": no se confirma
            return self._aceptar("voz" if entrada.origen == "voz" else "texto")
        if respuesta == "cancelar":
            return self._cancelar()
        if clasificar_respuesta(normal) is not None:
            return self._si_o_no_sin_pendiente(clasificar_respuesta(normal))

        intencion = interpretar(sin_palabra, self._zonas(), ahora=self._ahora())
        aclaracion = self._aclaraciones.vigente()
        if aclaracion is not None:
            if intencion.tipo == "datos":
                respondida = self._responder_aclaracion(aclaracion, normal, principal)
                if respondida is not None:
                    return respondida
            else:
                self._aclaraciones.cerrar()            # una orden nueva cancela la pregunta pendiente
        if intencion.tipo == "prohibida":
            return _resultado_fijo("prohibida", MENSAJE_PROHIBIDA)
        if self._son_dos_ordenes(sin_palabra, intencion):
            return _resultado_fijo("faltante", MENSAJE_UNA_ORDEN)
        if intencion.tipo == "datos":
            resuelta = dialogo.resolver(normal, normal.split(), self._zonas(), self._contexto)
            if resuelta is None:
                self._recordar_consulta(sin_palabra)
                return Resultado("datos", consulta=sin_palabra)
            if resuelta.tipo == "datos":                       # '¿y en el ingreso?' sobre una consulta
                consulta = resuelta.ranuras["consulta"]
                self._recordar_consulta(consulta)
                return Resultado("datos", consulta=consulta)
            intencion = resuelta
        elif intencion.faltantes == ("zona",) and not zonas_mencionadas(normal, self._zonas()):
            intencion = dialogo.completar_zona(intencion, self._contexto)    # solo si no dijo NINGUNA zona
        return self._comando(intencion, principal)

    def _son_dos_ordenes(self, sin_palabra, intencion):
        """'apaga la deteccion y toma una foto': ejecutar una y perder la otra en silencio es peor que pedir que se
        diga de una en una. Cuenta cuando AMBOS lados de un conector (o de una coma) son ordenes."""
        if intencion.tipo == "prohibida":
            return False
        tokens = normalizar(re.sub(r"[,;]", " y ", sin_palabra)).split()     # una coma separa ordenes como una 'y'
        for i, token in enumerate(tokens):
            if token not in _CONECTORES or i == 0:
                continue
            derecha = tokens[i + 1:]
            while derecha and derecha[0] in _CONECTORES:
                derecha = derecha[1:]
            if not derecha:
                continue
            if interpretar(" ".join(derecha), self._zonas(), ahora=self._ahora()).tipo == "datos":
                continue
            if interpretar(" ".join(tokens[:i]), self._zonas(), ahora=self._ahora()).tipo != "datos":
                return True
        return False

    def _es_orden(self, hipotesis):
        return interpretar(quitar_palabra(hipotesis, self._alias), self._zonas(), ahora=self._ahora()).tipo != "datos"

    def _es_respuesta_corta(self, hipotesis):
        """La hipotesis principal ES una respuesta (a lo sumo una palabra, sin la de activacion) y no es una orden:
        'abre incidencias' o 'acercar' son ordenes aunque sean cortas."""
        sin_palabra = quitar_palabra(hipotesis, self._alias)
        return len(normalizar(sin_palabra).split()) <= 1 and not self._es_orden(hipotesis)

    def _decidir_si_o_no_por_voz(self, hipotesis):
        """Un 'si' o un 'no' hablado se decide mirando TODAS las hipotesis que traen la palabra (medido: 'jarvis
        si' llego como 'jarvis y' y 'jarvis sí'). Con una pendiente: cualquier 'no' CANCELA (el lado seguro) salvo
        que la principal sea otra orden; un 'si' acepta solo si la principal es ella misma una respuesta corta y trae
        la palabra, y ninguna hipotesis con '?' acepta (asi un 'no' ajeno mal oido como 'jarvis si' no confirma, ni
        se confirma otra orden). Sin pendiente, un si/no sin mas se ignora, pero una orden o consulta con una
        alternativa si/no sigue su camino. None = no es un si/no: sigue el flujo normal. `texto` del Resultado es la
        hipotesis que decidio."""
        clases = [(h, clasificar_respuesta(normalizar(quitar_palabra(h, self._alias))))
                  for h in hipotesis if contiene_palabra(h, self._alias)]
        if not any(clase for _, clase in clases):
            return None
        principal = hipotesis[0]
        if self._gestor.pendiente() is None:
            if not self._es_respuesta_corta(principal):
                return None
            return self._si_o_no_sin_pendiente("cancelar" if any(c == "cancelar" for _, c in clases) else "aceptar")
        cancelan = [h for h, clase in clases if clase == "cancelar"]
        aceptan = [h for h, clase in clases if clase == "aceptar" and "?" not in h and "¿" not in h]
        if cancelan and not self._es_orden(principal):
            self._texto_usado = cancelan[0]
            return self._cancelar()
        if aceptan and self._es_respuesta_corta(principal) and contiene_palabra(principal, self._alias):
            self._texto_usado = aceptan[0]
            return self._aceptar("voz")
        return None

    def _sugerir(self):
        """'¿que me recomiendas?': las REGLAS leen el estado y proponen una o dos acciones; nada se ejecuta sin 'si'."""
        s = sugerir(self._entorno.incidencias_pendientes(), self._entorno.estado_de_camaras(),
                    self._entorno.zonas_con_camara())
        resultado = self.proponer(s.acciones, "sugerencia", s.descripcion, sensible=s.sensible)
        if resultado.pendiente is not None:
            self._sugerencia_viva = (resultado.pendiente, s)
        return resultado

    def sugerencia_de(self, pendiente):
        """La `Sugerencia` (con sus hechos) que dio origen a esa pendiente, o None."""
        viva = self._sugerencia_viva
        return viva[1] if viva is not None and viva[0] is pendiente else None

    def _comando(self, intencion, principal=True):
        if intencion.accion == "sugerir":
            if not principal:
                return _resultado_fijo("ignorado", MENSAJE_REPETIR)    # una pendiente nueva no sale de una hipotesis secundaria
            return self._sugerir()
        if intencion.faltantes:
            faltante = intencion.faltantes[0]
            if faltante == "referencia" and "referencia" in intencion.ranuras:
                if not principal:
                    return _resultado_fijo("ignorado", MENSAJE_REPETIR)  # propondria atender: la palabra va en la principal
                return self._resolver_referencia(intencion)
            if faltante in _ACLARABLES:
                self._aclaraciones.abrir(intencion, faltante)
            return _resultado_fijo("faltante", _FALTANTE[faltante], accion=intencion.accion)
        zona = self._zona_con_camara(intencion.zona)
        if intencion.zona is not None and zona is None:
            return _resultado_fijo("faltante", "No hay cámara en esa zona.", accion=intencion.accion)

        accion = REGISTRO[intencion.accion]
        ranuras = {k: v for k, v in (("zona", zona), ("direccion", intencion.direccion)) if v is not None}
        ranuras.update(intencion.ranuras)
        etiqueta = f"mover_{intencion.direccion}" if accion.nombre == "mover" else accion.nombre

        if not principal and accion.riesgo in _ESCRITURA:
            return _resultado_fijo("ignorado", MENSAJE_REPETIR)

        directa = accion.riesgo in (Riesgo.LEER, Riesgo.MOSTRAR, Riesgo.CAMARA) or (
            accion.riesgo is Riesgo.ESCRIBIR_BAJO and intencion.orden_explicita
            and (zona is not None or "zona" not in accion.ranuras_obligatorias)   # sin zona: solo si no la necesita
            and not intencion.inferida)       # lo resuelto con contexto que escribe va SIEMPRE a confirmacion
        if directa:
            valor = accion.ejecutar(self._entorno, ranuras)
            texto, sensible = _texto_y_sensible(valor)
            self._recordar_accion(accion, intencion, zona)       # solo lo que SE EJECUTO (si lanzo, no se llega aqui)
            resultado = _con_sensibilidad("ejecutado" if accion.auditable else "sin_efecto", texto, sensible,
                                          accion=etiqueta, zona=zona, confirmada_por="directa")
            if isinstance(valor, Respuesta) and not sensible:
                resultado = replace(resultado, texto_hablado=valor.hablado)
            return resultado
        if accion.preparar is not None and accion.riesgo in (Riesgo.ESCRIBIR_ALTO, Riesgo.EXTERNO):
            preparadas = accion.preparar(self._entorno, ranuras)     # una excepcion la atrapa `procesar`
            if isinstance(preparadas, str):
                return _resultado_fijo("sin_efecto", preparadas)
            ranuras = preparadas
        origen = "ambigua" if accion.riesgo is Riesgo.ESCRIBIR_BAJO else "alto_impacto"
        return self.proponer(((accion.nombre, ranuras),), origen, accion.describir(ranuras),
                             sensible=bool(ranuras.get("sensible")), hablada=ranuras.get("descripcion_hablada"))

    def _frase_vacia(self, texto, sin_palabra, principal):
        """Lo que queda tras quitar la palabra y las cortesias es nada: un saludo con la palabra ('hola jarvis') se
        responde, y la palabra SOLA contesta 'Te escucho.' solo en PANTALLA (D5: una falsa activacion no habla)."""
        saludo = interpretar(sin_palabra, self._zonas(), ahora=self._ahora())
        if saludo.accion == "saludo":
            return self._comando(saludo, principal)
        if contiene_palabra(texto, self._alias):
            return Resultado("sin_efecto", texto_pantalla=MENSAJE_TE_ESCUCHO)
        return Resultado("ignorado")

    # ---------------- aclaraciones ----------------
    def _resolver_referencia(self, intencion):
        """'atiende esa': las candidatas salen de lo que el usuario VIO (contexto), se vuelven a leer del entorno (sin
        atender, nunca Panico/Amenaza) y: ninguna -> nada atendible (mismo texto exista o no un panico); una -> se
        propone; varias -> se pregunta cual. Nunca se adivina."""
        filtro = intencion.ranuras["referencia"]
        pedir = _resultado_fijo("faltante", _FALTANTE["referencia"], accion=intencion.accion)
        candidatas = [f for f in self._contexto.incidencias if _coincide(f, filtro)]
        if not candidatas:
            return pedir
        ids = [int(f["IdIncidencia"]) for f in candidatas]
        vigentes = {int(f["IdIncidencia"]): f
                    for f in solo_atendibles_por_voz(self._entorno.incidencias_atendibles({"ids": ids}))
                    if int(f["IdIncidencia"]) in ids}
        atendibles = [vigentes[i] for i in ids if i in vigentes]
        if not atendibles:
            return _resultado_fijo("sin_efecto", MENSAJE_NADA_QUE_ATENDER)
        if len(atendibles) == 1:
            filtros = {"alcance": "una", "ids": [int(atendibles[0]["IdIncidencia"])]}
            return self._comando(replace(intencion, faltantes=(), ranuras={"filtros": filtros}))
        opciones = tuple(dict(f) for f in atendibles[:MAXIMO_DE_OPCIONES])
        omitidas = len(atendibles) - len(opciones)
        abierta = self._aclaraciones.abrir(replace(intencion, ranuras={**intencion.ranuras, "omitidas": omitidas}),
                                           "eleccion", opciones)
        return _resultado_fijo("faltante", _mensaje_de(abierta), accion=intencion.accion)

    def _si_o_no_sin_pendiente(self, clase):
        """Un 'si' sin nada pendiente no significa nada; un 'no' cierra la pregunta abierta, si la hay."""
        if clase == "cancelar" and self._aclaraciones.vigente() is not None:
            self._aclaraciones.cerrar()
            return _resultado_fijo("cancelada", "Cancelado.")
        return Resultado("ignorado")

    def _responder_aclaracion(self, aclaracion, normal, principal):
        """La frase es candidata a RESPUESTA de la pregunta abierta. None = no lo es (sigue su camino normal)."""
        completada = completar(aclaracion, normal, self._zonas())
        if completada is not None:
            registro = REGISTRO.get(completada.accion)
            if not principal and registro is not None and registro.riesgo in _ESCRITURA:
                return _resultado_fijo("ignorado", MENSAJE_REPETIR)    # escribir exige "jarvis" en la principal
            self._aclaraciones.cerrar()
            return self._comando(completada, principal)
        if not self._parece_respuesta(aclaracion, normal):
            self._aclaraciones.cerrar()
            return None                                               # otra cosa: la pregunta se abandona
        if self._aclaraciones.reintento():
            return _resultado_fijo("faltante", _mensaje_de(aclaracion), accion=aclaracion.intencion.accion)
        self._aclaraciones.cerrar()
        return _resultado_fijo("ignorado", MENSAJE_ACLARACION_CANCELADA)

    def _parece_respuesta(self, aclaracion, normal):
        """Una frase corta, o una que nombra de mas (dos zonas, dos direcciones), es una respuesta mal dada; una
        pregunta larga de datos no."""
        tokens = normal.split()
        if len(tokens) <= 4:
            return True
        if aclaracion.faltante == "zona":
            return len(zonas_mencionadas(normal, self._zonas())) > 1
        if aclaracion.faltante == "direccion":
            return len({t for t in tokens if t in ("izquierda", "derecha", "arriba", "abajo")}) > 1
        return False

    def _aclarar_sin_palabra(self, hipotesis):
        """Por voz SIN 'jarvis', la respuesta a una pregunta de LEER/MOSTRAR/CAMARA se acepta (un tercero que diga
        'patio' no puede escribir nada: para ESCRIBIR_* se exige la palabra). None si no aplica."""
        aclaracion = self._aclaraciones.vigente()
        registro = REGISTRO.get(aclaracion.intencion.accion) if aclaracion is not None else None
        if registro is None or registro.riesgo not in _SIN_PALABRA:
            return None
        for i, h in enumerate(hipotesis):
            normal = normalizar(quitar_palabra(h, self._alias))
            if not normal or interpretar(h, self._zonas(), ahora=self._ahora()).tipo != "datos":
                continue
            completada = completar(aclaracion, normal, self._zonas())
            if completada is not None:
                self._texto_usado = h
                self._aclaraciones.cerrar()
                return self._comando(completada, i == 0)
        return None

    def _recordar_accion(self, accion, intencion, zona):
        if accion.nombre in _NO_SE_REPITEN:
            self._contexto.olvidar_accion()
        if accion.nombre not in _REPETIBLES:
            return
        if zona is not None:
            self._contexto.recordar_zona(zona)
        self._contexto.recordar_accion(replace(intencion, zona=zona))

    def _recordar_confirmada(self, acciones):
        """Lo confirmado y ejecutado tambien es de lo que se habla ('otra vez'), pero repetirlo vuelve a pedir
        confirmacion."""
        for _, ranuras in acciones:
            if ranuras.get("zona"):
                self._contexto.recordar_zona(ranuras["zona"])
        if any(nombre in _NO_SE_REPITEN for nombre, _ in acciones):
            self._contexto.olvidar_accion()
        if len(acciones) != 1 or acciones[0][0] not in _REPETIBLES | {"amenaza_on", "amenaza_off"}:
            return
        nombre, ranuras = acciones[0]
        resto = {k: v for k, v in ranuras.items() if k not in ("zona", "direccion")}
        self._contexto.recordar_accion(Intencion("comando", accion=nombre, zona=ranuras.get("zona"),
                                                 direccion=ranuras.get("direccion"), ranuras=resto))

    def _recordar_consulta(self, texto):
        zonas = zonas_mencionadas(normalizar(texto), self._zonas())
        self._contexto.recordar_consulta(texto, zonas[0] if len(zonas) == 1 else None)

    def _zona_con_camara(self, zona):
        if zona is None:
            return None
        return next((z for z in self._entorno.zonas_con_camara() if z.lower() == zona.lower()), None)

    def _aceptar(self, por):
        pendiente = self._gestor.aceptar()
        if pendiente is None:
            return Resultado("ignorado")
        if any(nombre not in REGISTRO for nombre, _ in pendiente.acciones):
            return _resultado_fijo("error", MENSAJE_ERROR)        # la accion ya no existe: no se ejecuta nada
        textos, sensible = [], pendiente.sensible
        for nombre, ranuras in pendiente.acciones:
            try:
                texto_accion, es_sensible_accion = _texto_y_sensible(REGISTRO[nombre].ejecutar(self._entorno, ranuras))
                textos.append(texto_accion)
                sensible = sensible or es_sensible_accion
            except Exception as error:
                rechazo = isinstance(error, Rechazo)
                if not rechazo:
                    traceback.print_exc()
                # fallo parcial: se informa lo que SI se hizo y lo que no (no se ejecutan las siguientes)
                if not textos:
                    if rechazo:                      # una razon legible (la evidencia cambio...): se dice, no es un fallo tecnico
                        return _con_sensibilidad("error", str(error), sensible)
                    return _resultado_fijo("error", MENSAJE_ERROR)
                hecho = " ".join(t if t.rstrip().endswith((".", "!", "?")) else t.rstrip() + "." for t in textos)
                faltante = REGISTRO[nombre].describir(ranuras)
                # lo sensible (sugerencia de la regla 1) sigue siendo sensible aunque falle a medias: la voz calla
                return _con_sensibilidad("error", f"{hecho} No pude completar: {faltante}.", sensible)
        self._recordar_confirmada(pendiente.acciones)
        nombre, ranuras = pendiente.acciones[0]
        texto = " ".join(textos)
        return _con_sensibilidad("confirmada", texto, sensible, accion=nombre, zona=ranuras.get("zona"),
                                 confirmada_por=por)

    def _cancelar(self):
        if self._gestor.cancelar() is None:
            return Resultado("ignorado")
        return _resultado_fijo("cancelada", "Cancelado.")
