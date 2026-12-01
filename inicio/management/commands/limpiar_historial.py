"""Depuración anual y conservadora de clases, eventos y asistencias."""

from collections import Counter
from datetime import datetime, time

from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, connections, transaction
from django.db.models.deletion import Collector
from django.utils import timezone

from inicio.models import Asistencia, Clase, EventoTallerConferencia, Registro


ESTADOS_AUTORIZADOS = ("Falta", "Asistió")


def fecha_referencia(ahora=None):
    """Devuelve la fecha civil actual en la zona activa de Django."""
    ahora = ahora or timezone.now()
    if timezone.is_aware(ahora):
        ahora = timezone.localtime(ahora)
    return ahora.date()


def _limite_para(campo, fecha):
    """Construye el límite exclusivo adecuado al tipo concreto del campo."""
    if campo.get_internal_type() == "DateTimeField":
        medianoche = datetime.combine(fecha, time.min)
        return timezone.make_aware(medianoche, timezone.get_current_timezone())
    return fecha


def construir_plan(using=DEFAULT_DB_ALIAS, ahora=None):
    """Calcula candidatos y omisiones sin escribir en la base de datos."""
    ahora = ahora or timezone.localtime()
    referencia = fecha_referencia(ahora)
    asistencias_por_estado = {}
    choices = dict(Asistencia.ESTADOS)
    for etiqueta in ESTADOS_AUTORIZADOS:
        if etiqueta not in choices.values():
            raise CommandError(
                f"El estado de asistencia {etiqueta!r} no coincide con las opciones "
                "definidas en el modelo; se cancela por seguridad."
            )
        valor = next(valor for valor, nombre in choices.items() if nombre == etiqueta)
        candidatas = Asistencia.objects.using(using).filter(
            clase__fecha__lt=_limite_para(Clase._meta.get_field("fecha"), referencia),
            estado=valor,
        )
        # Congelar los identificadores: no incorporar filas nuevas mientras el
        # operador revisa el resumen y responde las confirmaciones.
        ids = list(candidatas.order_by("pk").values_list("pk", flat=True))
        asistencias_por_estado[etiqueta] = candidatas.filter(pk__in=ids)

    valores_autorizados = [
        next(valor for valor, etiqueta in choices.items() if etiqueta == nombre)
        for nombre in ESTADOS_AUTORIZADOS
    ]
    clases_antiguas = Clase.objects.using(using).filter(
        fecha__lt=_limite_para(Clase._meta.get_field("fecha"), referencia)
    )
    eventos_antiguos = EventoTallerConferencia.objects.using(using).filter(
        fecha__lt=_limite_para(EventoTallerConferencia._meta.get_field("fecha"), referencia)
    )

    eventos_omitidos = {}
    eventos_candidatos = []
    for evento in eventos_antiguos.iterator():
        registros = Registro.objects.using(using).filter(evento_id=evento.pk).count()
        if registros:
            eventos_omitidos[evento.pk] = f"tiene {registros} registro(s) asociado(s)"
        else:
            eventos_candidatos.append(evento.pk)
    eventos_candidatos_set = set(eventos_candidatos)

    clases_omitidas = {}
    clases_candidatas = []
    for clase in clases_antiguas.iterator():
        registros = Registro.objects.using(using).filter(clase_id=clase.pk).count()
        if registros:
            clases_omitidas[clase.pk] = f"tiene {registros} registro(s) asociado(s)"
            continue

        estados_protegidos = list(
            clase.asistencias.using(using)
            .exclude(estado__in=valores_autorizados)
            .values_list("estado", flat=True)
            .distinct()
        )
        if estados_protegidos:
            clases_omitidas[clase.pk] = (
                "tiene asistencias con estado(s) no autorizado(s): "
                + ", ".join(map(str, estados_protegidos))
            )
            continue

        eventos_vinculados = EventoTallerConferencia.objects.using(using).filter(
            clase_id=clase.pk
        ).exclude(pk__in=eventos_candidatos_set)
        eventos_conservados = list(eventos_vinculados.values_list("pk", flat=True))
        if eventos_conservados:
            clases_omitidas[clase.pk] = (
                "tiene evento(s) que se conservarán y cuya relación clase no debe modificarse: "
                + ", ".join(map(str, eventos_conservados))
            )
            continue
        clases_candidatas.append(clase.pk)

    plan = {
        "referencia": referencia,
        "ahora": ahora,
        "asistencias": asistencias_por_estado,
        "clases": clases_candidatas,
        "eventos": eventos_candidatos,
        "clases_omitidas": clases_omitidas,
        "eventos_omitidos": eventos_omitidos,
    }
    plan["firma"] = _firma_plan(plan)
    return plan


def _firma_plan(plan):
    return (
        tuple(sorted(plan["clases"])),
        tuple(sorted(plan["eventos"])),
        tuple(
            (estado, tuple(queryset.order_by("pk").values_list("pk", flat=True)))
            for estado, queryset in plan["asistencias"].items()
        ),
    )


def _borrar_sin_efectos_indirectos(queryset):
    """Rechaza cascadas o actualizaciones de otras filas antes de borrar."""
    collector = Collector(using=queryset.db, origin=queryset)
    collector.collect(queryset)
    if any(modelo is not queryset.model and objetos for modelo, objetos in collector.data.items()):
        raise CommandError("Se detectó una cascada no autorizada; se cancela la limpieza.")
    if any(qs.model is not queryset.model and qs.exists() for qs in collector.fast_deletes):
        raise CommandError("Se detectó una cascada no autorizada; se cancela la limpieza.")
    for lotes in collector.field_updates.values():
        for objetos in lotes:
            hay_filas = objetos.exists() if hasattr(objetos, "exists") else bool(objetos)
            if hay_filas:
                raise CommandError("Se detectó una actualización indirecta; se cancela la limpieza.")
    return queryset.delete()[0]


def eliminar_plan(plan, using=DEFAULT_DB_ALIAS):
    """Revalida y borra el plan atómicamente, sin modificar relaciones conservadas."""
    eliminados = Counter()
    with transaction.atomic(using=using):
        firma_aprobada = plan["firma"]
        clases_bloqueadas = set(plan["clases"])
        for queryset in plan["asistencias"].values():
            clases_bloqueadas.update(queryset.values_list("clase_id", flat=True))
        # Los bloqueos de padres impiden insertar nuevas referencias FK durante
        # la eliminación en MariaDB/InnoDB.
        list(Clase.objects.using(using).select_for_update().filter(
            pk__in=clases_bloqueadas
        ).order_by("pk"))
        list(EventoTallerConferencia.objects.using(using).select_for_update().filter(
            pk__in=plan["eventos"]
        ).order_by("pk"))
        for queryset in plan["asistencias"].values():
            list(queryset.select_for_update().order_by("pk"))
        actualizado = construir_plan(using=using, ahora=plan["ahora"])
        if firma_aprobada != _firma_plan(actualizado):
            raise CommandError(
                "Los candidatos cambiaron después del resumen; no se modificó ningún dato. "
                "Ejecute nuevamente --dry-run y revise el plan."
            )
        for etiqueta, queryset in plan["asistencias"].items():
            eliminados[f"Asistencias {etiqueta}"] += _borrar_sin_efectos_indirectos(queryset.using(using))
        if plan["eventos"]:
            eliminados["Eventos"] += _borrar_sin_efectos_indirectos(EventoTallerConferencia.objects.using(using).filter(
                pk__in=plan["eventos"]
            ))
        if plan["clases"]:
            eliminados["Clases"] += _borrar_sin_efectos_indirectos(Clase.objects.using(using).filter(
                pk__in=plan["clases"]
            ))
    return eliminados


class Command(BaseCommand):
    help = "Depura clases, eventos y asistencias anteriores al día actual."

    def add_arguments(self, parser):
        modos = parser.add_mutually_exclusive_group(required=True)
        modos.add_argument("--dry-run", action="store_true", help="Simula y muestra el plan sin modificar datos.")
        modos.add_argument("--confirmar", action="store_true", help="Ejecuta la limpieza tras confirmar la base y responder afirmativamente dos veces.")

    def handle(self, *args, **options):
        using = DEFAULT_DB_ALIAS
        conexion = connections[using]
        nombre_bd = str(conexion.settings_dict.get("NAME", ""))
        ahora = timezone.localtime()
        plan = construir_plan(using=using, ahora=ahora)
        simulacion = options["dry_run"]

        self.stdout.write("SIMULACIÓN DE LIMPIEZA" if simulacion else "RESUMEN PREVIO A LA LIMPIEZA")
        self.stdout.write(f"Base de datos: {nombre_bd}")
        self.stdout.write(f"Fecha y hora de ejecución: {ahora.isoformat()}")
        self.stdout.write(f"Fecha local de referencia: {plan['referencia'].isoformat()}")
        self.stdout.write(f"Límite de eliminación: inicio del día {plan['referencia'].isoformat()} (exclusivo)")

        total_asistencias = 0
        for etiqueta in ESTADOS_AUTORIZADOS:
            cantidad = plan["asistencias"][etiqueta].count()
            total_asistencias += cantidad
            self.stdout.write(f"Asistencias {etiqueta} elegibles: {cantidad}")
        self.stdout.write(f"Clases elegibles: {len(plan['clases'])}")
        self.stdout.write(f"Eventos elegibles: {len(plan['eventos'])}")
        self.stdout.write(f"Clases omitidas: {len(plan['clases_omitidas'])}")
        for pk, motivo in plan["clases_omitidas"].items():
            self.stdout.write(f"  Clase {pk}: {motivo}")
        self.stdout.write(f"Eventos omitidos: {len(plan['eventos_omitidos'])}")
        for pk, motivo in plan["eventos_omitidos"].items():
            self.stdout.write(f"  Evento {pk}: {motivo}")
        total = total_asistencias + len(plan["clases"]) + len(plan["eventos"])
        self.stdout.write(f"Total estimado de registros que se eliminarían: {total}")

        if simulacion:
            self.stdout.write(self.style.SUCCESS("Simulación terminada. No se modificó ningún dato."))
            return

        self.stdout.write(f"Para continuar, escriba exactamente el nombre de la base de datos: {nombre_bd}")
        try:
            confirmacion = input("> ")
        except (EOFError, KeyboardInterrupt) as exc:
            raise CommandError("No se recibió la confirmación del nombre de la base de datos.") from exc
        if confirmacion != nombre_bd:
            raise CommandError("El nombre no coincide; no se modificó ningún dato.")

        preguntas = (
            "¿Estás segur@ de que quieres limpiar? ¿Ya tienes tu repaldo? Escribe SI para continuar.",
            "Se ejecutará limpiar_historial y se borrarán datos. ¿Estás de acuerdo? ¿Segur@ que tienes un repaldo? "
            "Escribe SI para confirmar.",
        )
        for pregunta in preguntas:
            self.stdout.write(pregunta)
            try:
                respuesta = input("> ")
            except (EOFError, KeyboardInterrupt) as exc:
                raise CommandError("Limpieza cancelada. No se modificó ningún dato.") from exc
            if respuesta.strip().casefold() not in ("sí", "si"):
                raise CommandError("Limpieza cancelada. No se modificó ningún dato.")

        try:
            eliminados = eliminar_plan(plan, using=using)
        except CommandError:
            raise
        except Exception as exc:
            raise CommandError(
                "Error durante la limpieza; la transacción se revirtió."
            ) from exc
        for categoria, cantidad in eliminados.items():
            self.stdout.write(f"{categoria} eliminadas/os: {cantidad}")
        self.stdout.write(f"Total de registros eliminados: {sum(eliminados.values())}")
        self.stdout.write(self.style.SUCCESS("Limpieza terminada correctamente."))
