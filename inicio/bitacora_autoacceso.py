"""Bitácora exclusiva de Autoacceso."""
import json
import os
from copy import copy
from datetime import datetime
from functools import wraps
from io import BytesIO

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from openpyxl import load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.drawing.image import Image
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
from openpyxl.drawing.xdr import XDRPositiveSize2D
from openpyxl.utils.units import pixels_to_EMU, points_to_pixels

from .models import BitacoraFalla, Equipo, Registro
from .views import _conservar_impresora_historial_sala, _id_formulario, _ordenar_equipos_por_numero


def acceso_autoacceso(view):
    @wraps(view)
    def protegida(request, *args, **kwargs):
        usuario = request.user
        if not usuario.is_authenticated or not (usuario.is_superuser or usuario.mod_auto_acceso):
            return JsonResponse({'error': 'Acceso denegado.'}, status=403)
        return view(request, *args, **kwargs)
    return protegida


@acceso_autoacceso
def historial_equipo_view(request):
    if request.method != 'GET':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)
    try:
        equipo_id = _id_formulario(request.GET, 'equipo_id')
    except ValidationError as error:
        return JsonResponse({'error': '; '.join(error.messages)}, status=400)
    fecha = request.GET.get('fecha', '')
    fecha_desde = request.GET.get('fecha_desde', fecha)
    fecha_hasta = request.GET.get('fecha_hasta', fecha)
    try:
        inicio = datetime.fromisoformat(fecha_desde).date()
        fin = datetime.fromisoformat(fecha_hasta).date()
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Selecciona un rango de fechas válido.'}, status=400)
    if inicio > fin:
        return JsonResponse({'error': 'La fecha inicial debe ser anterior o igual a la fecha final.'}, status=400)

    registros = Registro.objects.filter(
        modulo='Auto_Acceso', equipo__lugar='Auto Acceso',
        equipo_id=equipo_id,
        fecha__range=(inicio, fin),
    ).select_related('persona', 'externo').order_by('fecha', 'hora_entrada', 'pk')
    return JsonResponse({
        'registros': [
            {
                'id': registro.pk,
                'tipo': registro.tipo_registro or '',
                'persona': (
                    f'{registro.persona.nombre} {registro.persona.apellidos}'.strip()
                    if registro.persona_id else
                    f'{registro.externo.nombre} {registro.externo.apellidos}'.strip()
                ),
                'cuenta': registro.persona.matricula if registro.persona_id else '',
                'fecha': registro.fecha.isoformat(),
                'hora': registro.hora_entrada.strftime('%H:%M'),
            }
            for registro in registros
        ],
    })


@acceso_autoacceso
def registrar_incidencia_view(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)
    try:
        equipo_id = _id_formulario(request.POST, 'equipo_id')
        impide_uso = request.POST.get('impide_uso')
        if impide_uso not in {'si', 'no'}:
            raise ValidationError('Indica si la falla impide usar el equipo.')
        with transaction.atomic():
            equipo = Equipo.objects.select_for_update().filter(pk=equipo_id, lugar='Auto Acceso').first()
            if equipo is None:
                return JsonResponse({'error': 'No se encontró el equipo afectado en Autoacceso.'}, status=404)
            referencia = None
            if request.POST.get('registro_id'):
                registro_id = _id_formulario(request.POST, 'registro_id')
                if not Registro.objects.filter(pk=registro_id, equipo=equipo, modulo='Auto_Acceso').exists():
                    return JsonResponse({'error': 'Registro de uso inválido.'}, status=400)
                referencia = f'Registro de uso: {registro_id}'
            falla = BitacoraFalla(
                lugar='Auto Acceso',
                observaciones=referencia,
                equipo=equipo,
                usuario_sistema=request.user if request.user.is_authenticated else None,
                descripcion_falla=request.POST.get('descripcion', '').strip(),
                estado='Mantenimiento' if impide_uso == 'si' else 'Disponible',
            )
            falla.save()
    except ValidationError as error:
        return JsonResponse({'error': '; '.join(error.messages)}, status=400)
    return JsonResponse({'guardado': True, 'incidencia_id': falla.pk})


@acceso_autoacceso
def historial_incidencias_autoacceso_view(request):
    if request.method not in ('GET', 'POST'):
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    if request.method == 'POST':
        try:
            datos_exportacion = json.loads(request.body)
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({'error': 'No se pudieron leer los reportes enviados.'}, status=400)
        filas = datos_exportacion.get('filas') if isinstance(datos_exportacion, dict) else None
        if (not isinstance(filas, list) or len(filas) > 1048572
                or any(not isinstance(fila, list) or len(fila) != 4 for fila in filas)):
            return JsonResponse({'error': 'Cada reporte debe contener cuatro columnas.'}, status=400)
        if any(
            not isinstance(valor, str) or len(valor) > 32767 or ILLEGAL_CHARACTERS_RE.search(valor)
            for fila in filas for valor in fila
        ):
            return JsonResponse({'error': 'Hay un valor que no se puede conservar en Excel.'}, status=400)

        carpeta = os.path.join(settings.BASE_DIR, 'inicio', 'plantillas')
        try:
            with open(os.path.join(carpeta, 'plantilla_incidencias.xlsx'), 'rb') as fuente:
                plantilla = fuente.read()
            libro = load_workbook(BytesIO(plantilla))
            try:
                hoja = libro['Hoja1']
                ingles = datos_exportacion.get('idioma') == 'en'
                hoja['B3'] = 'Fault history' if ingles else 'Historial de fallas'
                # La descripción ocupa D:E; son cuatro campos, no cinco.
                hoja.merge_cells('D4:E4')
                for columna, titulo in enumerate((
                    'Date and time', 'Affected computer', 'Asset number', 'Fault description',
                ) if ingles else (
                    'Fecha y hora', 'Equipo afectado', 'Bien patrimonial', 'Descripción de la falla',
                ), start=1):
                    hoja.cell(row=4, column=columna, value=titulo)
                alto_cabecera = sum(
                    points_to_pixels(
                        hoja.row_dimensions[fila].height or hoja.sheet_format.defaultRowHeight,
                    )
                    for fila in range(1, 4)
                )
                for nombre, columna, indice in (
                    ('logo_izq.png', 'A', 0), ('logo_der.png', 'E', 4),
                ):
                    imagen = Image(os.path.join(carpeta, nombre))
                    ancho_cabecera = int(hoja.column_dimensions[columna].width * 7 + 5)
                    escala = min(ancho_cabecera / imagen.width, alto_cabecera / imagen.height, 1)
                    imagen.width *= escala
                    imagen.height *= escala
                    ancla = OneCellAnchor(
                        _from=AnchorMarker(
                            col=indice, row=0,
                            colOff=pixels_to_EMU(max(0, (ancho_cabecera - imagen.width) / 2)),
                            rowOff=pixels_to_EMU(max(0, (alto_cabecera - imagen.height) / 2)),
                        ),
                        ext=XDRPositiveSize2D(
                            cx=pixels_to_EMU(imagen.width), cy=pixels_to_EMU(imagen.height),
                        ),
                    )
                    hoja.add_image(imagen, ancla)

                estilos = [
                    copy(celda._style if celda.has_style else hoja.column_dimensions[celda.column_letter]._style)
                    for celda in hoja[5][:4]
                ]
                altura = hoja.row_dimensions[5].height or hoja.sheet_format.defaultRowHeight
                for numero, fila in enumerate(filas, start=5):
                    hoja.row_dimensions[numero].height = altura
                    # Conserva el ancho de la descripción y lo extiende a las
                    # filas que excedan las combinaciones de la plantilla.
                    hoja.merge_cells(start_row=numero, start_column=4, end_row=numero, end_column=5)
                    for columna, valor in enumerate(fila, start=1):
                        celda = hoja.cell(row=numero, column=columna, value=valor)
                        celda.data_type = 's'
                        celda._style = copy(estilos[columna - 1])
                    alineacion = copy(hoja.cell(row=numero, column=4).alignment)
                    alineacion.wrap_text = True
                    hoja.cell(row=numero, column=4).alignment = alineacion
                archivo = BytesIO()
                libro.save(archivo)
            finally:
                libro.close()
            archivo.seek(0)
            archivo = _conservar_impresora_historial_sala(plantilla, archivo)
        except FileNotFoundError:
            return JsonResponse({'error': 'No se encuentra la plantilla de incidencias o uno de sus logotipos.'}, status=500)

        response = HttpResponse(
            archivo.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        response['Content-Disposition'] = 'attachment; filename="incidencias-autoacceso.xlsx"'
        return response

    fallas = BitacoraFalla.objects.filter(equipo__lugar='Auto Acceso').select_related(
        'equipo', 'usuario_sistema',
    ).order_by('-fecha_reporte', '-pk')

    def datos(falla):
        return (
            timezone.localtime(falla.fecha_reporte).strftime('%d/%m/%Y %H:%M'),
            falla.equipo.no_equipo,
            falla.descripcion_falla,
            falla.usuario_sistema.get_username() if falla.usuario_sistema_id else '—',
            None if falla.estado is None else falla.estado == 'Mantenimiento',
        )

    pagina = Paginator(fallas, 25).get_page(request.GET.get('pagina', 1))
    return JsonResponse({
        'incidencias': [datos(falla) for falla in pagina],
        'edicion': [
            {
                'id': falla.pk,
                'url': reverse('editar_incidencia_autoacceso', kwargs={'falla_id': falla.pk}),
            }
            for falla in pagina
        ],
        'pagina': pagina.number,
        'paginas': pagina.paginator.num_pages,
    })


@require_http_methods(['GET', 'POST'])
@acceso_autoacceso
def editar_incidencia_autoacceso_view(request, falla_id):
    if request.method == 'GET':
        falla = BitacoraFalla.objects.select_related('equipo').filter(
            pk=falla_id, equipo__lugar='Auto Acceso',
        ).first()
        if falla is None:
            return JsonResponse({'error': 'No se encontró el reporte en Autoacceso.'}, status=404)
        equipos = _ordenar_equipos_por_numero(Equipo.objects.filter(lugar='Auto Acceso'))
        return JsonResponse({
            'id': falla.pk,
            'equipo_id': falla.equipo_id,
            'equipo': falla.equipo.no_equipo,
            'bien_patrimonial': falla.equipo.no_bien_patrimonial or '',
            'descripcion': falla.descripcion_falla,
            'impide_uso': None if falla.estado is None else falla.estado == 'Mantenimiento',
            'fecha_reporte': timezone.localtime(falla.fecha_reporte).strftime('%d/%m/%Y %H:%M'),
            'usuario': falla.usuario_sistema.get_username() if falla.usuario_sistema_id else '—',
            'equipos': [
                {'id': equipo.pk, 'nombre': equipo.no_equipo, 'bien_patrimonial': equipo.no_bien_patrimonial or ''}
                for equipo in equipos
            ],
        })
    try:
        datos = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'error': 'No se pudieron leer los cambios enviados.'}, status=400)
    if not isinstance(datos, dict):
        return JsonResponse({'error': 'Selecciona los campos que deseas editar.'}, status=400)
    campos = datos.get('campos')
    if campos is None and 'descripcion' in datos:
        campos = ['descripcion']
    campos_validos = {'equipo', 'descripcion', 'impide_uso'}
    if (not isinstance(campos, list) or not campos
            or any(not isinstance(campo, str) or campo not in campos_validos for campo in campos)):
        return JsonResponse({'error': 'Selecciona uno o más campos válidos para editar.'}, status=400)
    campos = set(campos)

    descripcion = None
    if 'descripcion' in campos:
        descripcion = datos.get('descripcion')
        if not isinstance(descripcion, str) or not descripcion.strip():
            return JsonResponse({'error': 'Escribe la descripción de la falla.'}, status=400)
        descripcion = descripcion.strip()

    equipo_id = None
    if 'equipo' in campos:
        valor_equipo = datos.get('equipo_id')
        if isinstance(valor_equipo, bool) or not isinstance(valor_equipo, (str, int)):
            return JsonResponse({'error': 'Selecciona un equipo de Autoacceso.'}, status=400)
        try:
            equipo_id = int(valor_equipo)
        except (TypeError, ValueError):
            return JsonResponse({'error': 'Selecciona un equipo de Autoacceso.'}, status=400)

    impide_uso = None
    if 'impide_uso' in campos:
        impide_uso = datos.get('impide_uso')
        if not isinstance(impide_uso, bool):
            return JsonResponse({'error': 'Indica si la falla impide usar el equipo.'}, status=400)

    try:
        with transaction.atomic():
            falla = BitacoraFalla.objects.select_for_update().filter(
                pk=falla_id, equipo__lugar='Auto Acceso',
            ).first()
            if falla is None:
                return JsonResponse({'error': 'No se encontró el reporte en Autoacceso.'}, status=404)
            cambios = []
            if 'equipo' in campos:
                equipo = Equipo.objects.select_for_update().filter(pk=equipo_id, lugar='Auto Acceso').first()
                if equipo is None:
                    return JsonResponse({'error': 'No se encontró el equipo seleccionado en Autoacceso.'}, status=404)
                if falla.equipo_id != equipo.pk:
                    if (falla.observaciones or '').startswith('Registro de uso: '):
                        falla.observaciones = None
                        cambios.append('observaciones')
                    falla.equipo = equipo
                    cambios.append('equipo')
            if 'descripcion' in campos and falla.descripcion_falla != descripcion:
                falla.descripcion_falla = descripcion
                cambios.append('descripcion_falla')
            if 'impide_uso' in campos:
                estado = 'Mantenimiento' if impide_uso else 'Disponible'
                if falla.estado != estado:
                    falla.estado = estado
                    cambios.append('estado')
            if cambios:
                falla._history_user = request.user
                falla._change_reason = 'Edición de campos seleccionados desde la bitácora de Autoacceso.'
                falla.save(update_fields=cambios)
    except ValidationError as error:
        return JsonResponse({'error': '; '.join(error.messages)}, status=400)
    return JsonResponse({
        'guardado': True,
        'incidencia_id': falla.pk,
        'equipo_id': falla.equipo_id,
        'equipo': falla.equipo.no_equipo,
        'descripcion': falla.descripcion_falla,
        'impide_uso': falla.estado == 'Mantenimiento',
    })
