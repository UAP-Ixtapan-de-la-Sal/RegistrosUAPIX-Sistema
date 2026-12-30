"""Reglas institucionales de horario para la agenda de Sala de Cómputo."""

from datetime import time

from django.core.exceptions import ValidationError


DIAS_HABILES_SALA = (0, 1, 2, 3, 4)
NOMBRES_DIAS_SALA = ('Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes')
OPCIONES_DIAS_HABILES_SALA = tuple(
    (str(dia), NOMBRES_DIAS_SALA[dia]) for dia in DIAS_HABILES_SALA
)
MENSAJE_DIAS_HABILES_SALA = 'Solo se permiten programaciones de lunes a viernes.'
REGLAS_HORARIO_SALA = {
    'clase': {
        'dias': DIAS_HABILES_SALA,
        'inicio': time(7, 0),
        'fin': time(15, 0),
        'mensaje_horario': 'Las clases solo pueden programarse de 07:00 a 15:00.',
    },
    'evento': {
        'dias': DIAS_HABILES_SALA,
        'inicio': time(7, 0),
        'fin': time(17, 0),
        'mensaje_horario': 'Los eventos solo pueden programarse de 07:00 a 17:00.',
    },
}


def obtener_regla_horario_sala(tipo_actividad):
    try:
        return REGLAS_HORARIO_SALA[tipo_actividad]
    except KeyError as error:
        raise ValueError('El tipo de actividad de Sala de Cómputo no es válido.') from error


def errores_programacion_sala(fecha, hora_inicio, hora_fin, tipo_actividad):
    regla = obtener_regla_horario_sala(tipo_actividad)
    errores = {}
    if fecha is not None and fecha.weekday() not in regla['dias']:
        errores['fecha'] = MENSAJE_DIAS_HABILES_SALA
    if hora_inicio is not None and hora_inicio < regla['inicio']:
        errores['hora_inicio'] = regla['mensaje_horario']
    if hora_inicio is not None and hora_inicio >= regla['fin']:
        errores['hora_inicio'] = regla['mensaje_horario']
    if hora_fin is not None and hora_fin > regla['fin']:
        errores['hora_fin'] = regla['mensaje_horario']
    return errores


def validar_programacion_sala(fecha, hora_inicio, hora_fin, tipo_actividad):
    errores = errores_programacion_sala(fecha, hora_inicio, hora_fin, tipo_actividad)
    if errores:
        raise ValidationError(errores)


def _minutos(hora):
    return hora.hour * 60 + hora.minute


def calcular_espacios_disponibles_sala(reservaciones, tipo_actividad):
    """Devuelve los huecos libres dentro del horario autorizado de la actividad."""
    regla = obtener_regla_horario_sala(tipo_actividad)
    apertura = _minutos(regla['inicio'])
    cierre = _minutos(regla['fin'])
    ocupados = []
    for reserva in reservaciones:
        inicio = max(apertura, _minutos(reserva['inicio']))
        fin = min(cierre, _minutos(reserva['fin']))
        if inicio < fin:
            ocupados.append((inicio, fin))
    ocupados.sort()

    espacios = []
    cursor = apertura
    for inicio, fin in ocupados:
        if inicio > cursor:
            espacios.append((cursor, inicio))
        cursor = max(cursor, fin)
    if cursor < cierre:
        espacios.append((cursor, cierre))

    return [
        {'inicio': time(inicio // 60, inicio % 60), 'fin': time(fin // 60, fin % 60)}
        for inicio, fin in espacios
    ]


def interseccion_espacios_disponibles_sala(espacios_por_fecha):
    """Interseca los huecos de todas las fechas, incluidas las fechas sin reservas."""
    conjuntos = list(espacios_por_fecha.values())
    if not conjuntos:
        return []

    comunes = [( _minutos(item['inicio']), _minutos(item['fin'])) for item in conjuntos[0]]
    for espacios in conjuntos[1:]:
        actuales = [(_minutos(item['inicio']), _minutos(item['fin'])) for item in espacios]
        siguientes = []
        for inicio_comun, fin_comun in comunes:
            for inicio_actual, fin_actual in actuales:
                inicio = max(inicio_comun, inicio_actual)
                fin = min(fin_comun, fin_actual)
                if inicio < fin:
                    siguientes.append((inicio, fin))
        comunes = siguientes
        if not comunes:
            break

    return [
        {'inicio': time(inicio // 60, inicio % 60), 'fin': time(fin // 60, fin % 60)}
        for inicio, fin in comunes
    ]
