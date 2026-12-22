import os #Owen
import json
import re
import posixpath
from copy import copy
from datetime import datetime, timedelta
from hashlib import sha256
from io import BytesIO
from uuid import UUID
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZipFile
from zoneinfo import ZoneInfo
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.contrib.sessions.models import Session
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.utils import timezone #Owen
from django.utils.dateparse import parse_date
from django.conf import settings #Owen
from django.http import HttpResponse, JsonResponse #Owen
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl import Workbook, load_workbook #Owen
from openpyxl.cell import WriteOnlyCell
from django.core.paginator import Paginator
from .models import (
    Asistencia, Carrera, Clase, Equipo, EventoTallerConferencia, Externo, Grupo, BitacoraFalla,
    ImplementoTecnologico, Materia, Persona, ProgramacionClase, Registro, UsuarioSistema,
)
from openpyxl.drawing.image import Image  # Para insertar imágenes en Excel
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
from openpyxl.drawing.xdr import XDRPositiveSize2D
from openpyxl.utils.units import pixels_to_EMU, points_to_pixels
from .forms import AutoAccesoForm, RegistroUsuarioForm  # Importamos tu nuevo escudo de seguridad
from .forms import (
    EditarClaseAgendadaForm, EditarEventoAgendadoForm, EditarSerieClaseForm,
    RegistroClaseForm, RegistroClaseManualForm, RegistroEventoForm,
)
from .services.listas_clase import (
    alumnos_clase, estado_lista, guardar_lista, heredar_lista_programacion,
    validar_integrantes, alumnos_compatibles, carrera_clase, bloquear_sesion,
    sesion_activa, sesion_finalizada, alumnos_protegidos, guardar_listas_iniciales,
)
from .views_listas import (datos_alumno, puede_operar_sala, cuenta_institucional, obtener_clase,
    exigir_autorizacion, autorizacion_vigente, datos_lista, error_lista, carrera_preparacion)
from .services.nombres_sala import normalizar_nombre_sala, validar_nombre_sala


def _ordenar_equipos_por_numero(equipos):
    def clave(equipo):
        numero = equipo.no_equipo.strip()
        if numero.isdecimal():
            return (0, int(numero), numero.casefold())
        return (1, 0, numero.casefold())

    return sorted(equipos, key=clave)


def _es_numero_cuenta(cuenta):
    return bool(re.fullmatch(r'[0-9]+', cuenta))


def _registros_abiertos_de_equipo(*, fecha=None, fecha_antes_de=None):
    registros = Registro.objects.filter(
        equipo_id=OuterRef('pk'),
        hora_salida__isnull=True,
    )
    if fecha is not None:
        registros = registros.filter(fecha=fecha)
    if fecha_antes_de is not None:
        registros = registros.filter(fecha__lt=fecha_antes_de)
    return registros


def _equipos_disponibles(lugar):
    hoy = timezone.localdate()
    registros_hoy = _registros_abiertos_de_equipo(fecha=hoy)
    registros_anteriores = _registros_abiertos_de_equipo(fecha_antes_de=hoy)
    return (
        Equipo.objects.filter(
            lugar=lugar,
            estado__in=('Disponible', 'Ocupado'),
        )
        .filter(~Exists(registros_hoy))
        .filter(
            Q(estado='Disponible')
            | (Q(estado='Ocupado') & Exists(registros_anteriores))
        )
    )


def _contar_equipos_ocupados(equipos):
    hoy = timezone.localdate()
    registros_hoy = _registros_abiertos_de_equipo(fecha=hoy)
    registros_anteriores = _registros_abiertos_de_equipo(fecha_antes_de=hoy)
    return equipos.filter(estado='Ocupado').filter(
        Exists(registros_hoy) | ~Exists(registros_anteriores),
    ).count()


# AQUI EMPEZO A MODIFICAR OWEN
def exportar_auditoria_excel(request):
    ruta_plantilla = os.path.join(settings.BASE_DIR, 'inicio', 'plantillas', 'plantilla_auditoria.xlsx')
    workbook = load_workbook(ruta_plantilla)
    hoja = workbook.active

    # === 1. TÍTULO DINÁMICO ===
    fecha_actual = timezone.localtime().strftime('%d/%m/%Y')
    
    # Celda del título según tu nuevo formato en la imagen
    hoja['B3'] = f"Registro del día: {fecha_actual}"

    # === 2. INSERCIÓN DE LOGOS POR CÓDIGO ===
    # Logo Izquierdo
    ruta_logo_izq = os.path.join(settings.BASE_DIR, 'inicio', 'plantillas', 'logo_izq.png')
    if os.path.exists(ruta_logo_izq):
        img_izq = Image(ruta_logo_izq)
        img_izq.width = 90  # Puedes ajustar el ancho en píxeles según tu diseño
        img_izq.height = 90  # Puedes ajustar el alto en píxeles
        hoja.add_image(img_izq, 'A1')  # Ubica el logo en la celda A1

    # Logo Derecho
    ruta_logo_der = os.path.join(settings.BASE_DIR, 'inicio', 'plantillas', 'logo_der.png')
    if os.path.exists(ruta_logo_der):
        img_der = Image(ruta_logo_der)
        img_der.width = 170
        img_der.height = 85
        hoja.add_image(img_der, 'F1')  # Ubica el logo en la celda F1 (o la columna que prefieras)

    # === 2. INYECCIÓN DE DATOS DE HISTORIAL ===
    historial_registros = Registro.history.all().order_by('-history_date')

    # Comenzamos a inyectar datos debajo de los encabezados (Fila 5 según tu Excel)
    fila_actual = 5
    for registro in historial_registros:
        if registro.history_type == '+':
            accion = 'Creación'
        elif registro.history_type == '~':
            accion = 'Modificación'
        else:
            accion = 'Eliminación'

        operador = registro.history_user.username if registro.history_user else 'Sistema'
        hora_mexico = timezone.localtime(registro.history_date)

        hoja.cell(row=fila_actual, column=1, value=hora_mexico.strftime('%d/%m/%y %I:%M %p'))
        hoja.cell(row=fila_actual, column=2, value=operador)
        hoja.cell(row=fila_actual, column=3, value=registro.modulo)
        hoja.cell(row=fila_actual, column=4, value=registro.tipo_registro or 'N/A')
        hoja.cell(row=fila_actual, column=5, value=accion)
        hoja.cell(row=fila_actual, column=6, value=registro.observaciones or 'Sin observaciones')

        fila_actual += 1

    # === 3. DESCARGA DEL ARCHIVO ===
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="Auditoria_UAPIX_{fecha_actual.replace("/", "-")}.xlsx"'
    workbook.save(response)
    
    return response
# Hasta aqui modifico Owen


def _conservar_impresora_historial_sala(plantilla, archivo):
    """Restaura en la copia los ajustes binarios que openpyxl no conserva."""
    ns_relaciones = 'http://schemas.openxmlformats.org/package/2006/relationships'
    ns_documento = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    ns_hoja = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    ruta_hoja = 'xl/worksheets/sheet1.xml'
    ruta_relaciones = 'xl/worksheets/_rels/sheet1.xml.rels'
    resultado = BytesIO()

    with ZipFile(BytesIO(plantilla)) as original, ZipFile(archivo) as generado:
        relaciones_originales = ElementTree.fromstring(original.read(ruta_relaciones))
        impresoras = [
            relacion for relacion in relaciones_originales
            if relacion.get('Type') == f'{ns_documento}/printerSettings'
        ]
        if not impresoras:
            archivo.seek(0)
            return archivo

        relaciones = ElementTree.fromstring(generado.read(ruta_relaciones))
        hoja = ElementTree.fromstring(generado.read(ruta_hoja))
        tipos = ElementTree.fromstring(generado.read('[Content_Types].xml'))
        tipos_originales = ElementTree.fromstring(original.read('[Content_Types].xml'))
        reemplazos = {}
        ids = {relacion.get('Id') for relacion in relaciones}

        for impresora in impresoras:
            numero = 1
            while f'rId{numero}' in ids:
                numero += 1
            identificador = f'rId{numero}'
            ids.add(identificador)
            relacion = ElementTree.SubElement(
                relaciones, f'{{{ns_relaciones}}}Relationship', dict(impresora.attrib),
            )
            relacion.set('Id', identificador)
            hoja.find(f'{{{ns_hoja}}}pageSetup').set(
                f'{{{ns_documento}}}id', identificador,
            )
            ruta_binario = posixpath.normpath(posixpath.join(
                'xl/worksheets', impresora.get('Target'),
            ))
            reemplazos[ruta_binario] = original.read(ruta_binario)
            for tipo in tipos_originales:
                if (tipo.get('Extension') == 'bin'
                        or tipo.get('PartName') == f'/{ruta_binario}'):
                    if not any(dict(actual.attrib) == dict(tipo.attrib) for actual in tipos):
                        tipos.append(copy(tipo))

        for ruta, arbol in (
            (ruta_hoja, hoja), (ruta_relaciones, relaciones), ('[Content_Types].xml', tipos),
        ):
            reemplazos[ruta] = ElementTree.tostring(
                arbol, encoding='utf-8', xml_declaration=True,
            )
        with ZipFile(resultado, 'w', ZIP_DEFLATED) as destino:
            for entrada in generado.infolist():
                contenido = reemplazos.pop(entrada.filename, None)
                destino.writestr(
                    entrada, generado.read(entrada.filename) if contenido is None else contenido,
                )
            for ruta, contenido in reemplazos.items():
                destino.writestr(ruta, contenido)

    resultado.seek(0)
    return resultado


@require_POST
def exportar_historial_sala_excel(request):
    """Exporta los textos ya filtrados en el navegador, sin consultar la BD."""
    try:
        datos = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'error': 'No se pudo leer el historial enviado.'}, status=400)
    filas = datos.get('filas') if isinstance(datos, dict) else None
    if (not isinstance(filas, list) or len(filas) > 1048572
            or any(not isinstance(fila, list) or len(fila) != 6 for fila in filas)):
        return JsonResponse({'error': 'El historial debe contener seis columnas por registro.'}, status=400)
    if any(
        not isinstance(valor, str) or len(valor) > 32767 or ILLEGAL_CHARACTERS_RE.search(valor)
        for fila in filas for valor in fila
    ):
        return JsonResponse({'error': 'Hay un valor que no se puede conservar en Excel.'}, status=400)

    carpeta = os.path.join(settings.BASE_DIR, 'inicio', 'plantillas')
    try:
        with open(os.path.join(carpeta, 'plantilla_historialsalacomputo.xlsx'), 'rb') as fuente:
            plantilla = fuente.read()
        workbook = load_workbook(BytesIO(plantilla))
        hoja = workbook['Hoja1']
        hoja['B3'] = 'Historial de uso'
        for nombre, ancla, ancho_maximo in (
            ('logo_izq.png', 'A1', 140), ('logo_der.png', 'F1', 240),
        ):
            imagen = Image(os.path.join(carpeta, nombre))
            escala = min(ancho_maximo / imagen.width, 90 / imagen.height, 1)
            imagen.width *= escala
            imagen.height *= escala
            if nombre == 'logo_izq.png':
                # Centra el logotipo dentro de la cabecera combinada A1:A3.
                ancho_cabecera = int(hoja.column_dimensions['A'].width * 7 + 5)
                alto_cabecera = sum(
                    points_to_pixels(
                        hoja.row_dimensions[fila].height or hoja.sheet_format.defaultRowHeight,
                    )
                    for fila in range(1, 4)
                )
                ancla = OneCellAnchor(
                    _from=AnchorMarker(
                        col=0, row=0,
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
            for celda in hoja[5][:6]
        ]
        altura = hoja.row_dimensions[5].height or hoja.sheet_format.defaultRowHeight
        for numero, fila in enumerate(filas, start=5):
            hoja.row_dimensions[numero].height = altura
            for columna, valor in enumerate(fila, start=1):
                celda = hoja.cell(row=numero, column=columna, value=valor)
                # Conserva texto literal, incluso cuentas con ceros o valores que empiezan con '='.
                celda.data_type = 's'
                celda._style = copy(estilos[columna - 1])

        archivo = BytesIO()
        try:
            workbook.save(archivo)
        finally:
            workbook.close()
        archivo.seek(0)
        archivo = _conservar_impresora_historial_sala(plantilla, archivo)
    except FileNotFoundError:
        return JsonResponse({'error': 'No se encuentra la plantilla del historial o uno de sus logotipos.'}, status=500)

    response = HttpResponse(
        archivo.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="historial-sala-computo.xlsx"'
    return response


# 1. VISTA DE LOGIN
def login_view(request):
    if request.method == 'POST':
        username_ingresado = request.POST.get('usuario')
        password_ingresado = request.POST.get('contrasena')
        
        user = authenticate(request, username=username_ingresado, password=password_ingresado)
        
        if user is not None:
            login(request, user)
            request.session['mostrar_splash_inicio'] = True
            
            # Inicializamos el sello de tiempo estricto para el administrador
            request.session['ultima_actividad'] = datetime.now().timestamp()
            request.session.pop('admin_reautenticado', None)
            request.session.modified = True
            
            return redirect('homePage')
        else:
            messages.error(request, "Usuario o contraseña incorrectos.")
            
    return render(request, 'inicio/login.html')

# 2. VISTA DEL HOMEPAGE (Con control de inactividad de 1 min solo para superusuario)
@login_required
def homePage(request):
    if request.user.is_superuser:
        ahora = datetime.now().timestamp()
        
        # Si no existe un registro previo, lo inicializamos
        if 'ultima_actividad' not in request.session:
            request.session['ultima_actividad'] = ahora
            request.session.modified = True
            
        ultima_actividad = request.session.get('ultima_actividad')
        
        # Evaluamos si han pasado más de 300 segundos (5 minutos) desde la última actividad
        if (ahora - ultima_actividad) > 300:
            logout(request)
            messages.error(request, "Sesión de administrador cerrada por inactividad de seguridad.")
            return redirect('login')
            
        # Actualizamos la marca de tiempo solo si el usuario interactúa explícitamente
        request.session['ultima_actividad'] = ahora
        request.session.modified = True
        
    # Los operadores comunes trabajan todo el día sin restricciones
    mostrar_splash = request.session.pop('mostrar_splash_inicio', False)
    return render(request, 'inicio/homePage.html', {'mostrar_splash': mostrar_splash})


def puede_acceder_auto_acceso(user):
    return user.is_superuser or user.mod_auto_acceso


@login_required
@user_passes_test(puede_acceder_auto_acceso, login_url='homePage')
def auto_acceso_view(request):
    form = AutoAccesoForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        ahora = timezone.localtime()
        registro = Registro(
            modulo='Auto_Acceso',
            motivo_uso=form.cleaned_data['motivo_uso'],
            fecha=ahora.date(),
            hora_entrada=ahora.time(),
            persona=form.cleaned_data['alumno'],
            registrado_por=request.user,
        )
        try:
            with transaction.atomic():
                registro.save()
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, 'La entrada de Auto Acceso se registró correctamente.')
            return redirect('auto_acceso')
    return render(request, 'inicio/auto_acceso.html', {'form': form})


@login_required
@user_passes_test(puede_acceder_auto_acceso, login_url='homePage')
def buscar_alumno_auto_acceso_view(request):
    if request.method != 'GET':
        return JsonResponse({'encontrado': False, 'error': 'Método no permitido.'}, status=405)

    cuenta = request.GET.get('cuenta', '').strip()
    if not cuenta:
        return JsonResponse({'encontrado': False, 'error': 'Ingresa el número de cuenta del alumno.'}, status=400)

    alumno = Persona.objects.con_perfiles('Alumno').select_related(
        'carrera', 'grupo',
    ).filter(matricula=cuenta).first()
    if alumno is None:
        return JsonResponse({'encontrado': False, 'error': 'No se encontró un alumno con ese número de cuenta.'}, status=404)
    return JsonResponse({
        'encontrado': True,
        'nombre': alumno.nombre,
        'apellidos': alumno.apellidos,
        'carrera': alumno.carrera.nombre_carrera if alumno.carrera_id else '',
        'grupo': str(alumno.grupo) if alumno.grupo_id else '',
    })


# 3. CANDADO DE SEGURIDAD
def es_admin_general(user):
    return user.is_superuser

# 4. VISTA PARA AGREGAR USUARIO
@login_required
@user_passes_test(es_admin_general, login_url='homePage')
def agregar_usuario_view(request):
    if request.method == 'POST':
        form = RegistroUsuarioForm(request.POST)
        
        if form.is_valid():
            form.save() 
            messages.success(request, "¡Usuario y Permisos Guardados Exitosamente!")
            return redirect('agregar_usuario')
        else:
            messages.error(request, "Error al crear el usuario. Verifica los datos ingresados.")
    else:
        form = RegistroUsuarioForm()

    return render(request, 'inicio/agregar_usuario.html', {'form': form})

# 5. VISTA DE LOGOUT
def logout_view(request):
    logout(request)
    return redirect('login')

#6. VISTA DE AUDITORÍA Y REPORTES

#7. VISTA DE RESPALDOS DE BASE DE DATOS
@login_required
@user_passes_test(es_admin_general, login_url='homePage')
def respaldos_bd_view(request):
    # Lógica para la vista de respaldos de base de datos
    return render(request, 'inicio/respaldos_bd.html')


#8. VISTAS DE SALA DE COMPUTO    --YES
@require_POST
def confirmar_salida_registros_view(request):
    username = (
        request.user.get_username()
        if puede_operar_sala(request.user)
        else request.POST.get('username', '').strip()
    )
    password = request.POST.get('password', '')
    admin = authenticate(request, username=username, password=password) if username and password else None
    if admin is None or not puede_operar_sala(admin):
        return JsonResponse({'error': 'Verifica las credenciales de un usuario autorizado.'}, status=403)
    return JsonResponse({'autorizado': True})


def sala_computo_view(request):
    es_envio_clase = request.method == 'POST' and request.POST.get('categoria') == 'clase'
    es_envio_evento = request.method == 'POST' and request.POST.get('categoria') == 'evento'
    catalogos_clase = _catalogos_clase_por_carrera()
    if es_envio_clase:
        cuenta = request.POST.get('numero_cuenta_docente', '').strip()
        carrera_id = request.POST.get('carrera', '')
        docente = Persona.objects.con_perfiles('Docente').select_related('carrera').filter(
            matricula=cuenta,
        ).first()
        if docente and docente.carrera_id:
            catalogos_clase = _catalogos_clase_por_carrera(docente.carrera, docente)
        elif docente:
            carrera = Carrera.objects.filter(pk=carrera_id).first() if carrera_id.isdecimal() else None
            catalogos_clase = _catalogos_clase_por_carrera(carrera, docente)

    clase_form = RegistroClaseForm(
        request.POST if es_envio_clase else None,
        catalogos=catalogos_clase,
    )
    evento_form = RegistroEventoForm(request.POST if es_envio_evento else None)
    if request.method == 'POST' and request.user.is_authenticated and not request.user.is_superuser and request.user.rol == 'visualizador':
        return JsonResponse({'error': 'La cuenta de visualización sólo tiene permisos de consulta.'}, status=403)
    if es_envio_clase and clase_form.is_valid():
        datos = clase_form.cleaned_data
        fechas = [
            datos['fecha'] + timedelta(days=offset)
            for offset in range((datos['fecha_fin_repeticion'] - datos['fecha']).days + 1)
            if (datos['fecha'] + timedelta(days=offset)).weekday() in {
                int(dia) for dia in datos['dias_repeticion']
            }
        ]
        clases = [
            Clase(
                materia_id=datos['materia'],
                grupo_id=datos['grupo'],
                docente=datos['numero_cuenta_docente'],
                fecha=fecha,
                hora_inicio=datos['hora_inicio'],
                hora_fin=datos['hora_fin'],
            )
            for fecha in fechas
        ]
        try:
            if not clases:
                raise ValidationError('Selecciona al menos una fecha de clase.')
            ids = _integrantes_preparados(request.POST, clases[0])
            with transaction.atomic():
                programacion = ProgramacionClase.objects.create()
                for clase in clases:
                    clase.programacion = programacion
                    clase.cierre_asistencia_habilitado = True
                    clase.save()
                guardar_listas_iniciales(clases, ids)
        except (ValidationError, ValueError, TypeError) as error:
            clase_form.add_error(None, error.messages if isinstance(error, ValidationError) else 'La lista preparada no es válida.')
        else:
            messages.success(request, f'Se registraron {len(clases)} fechas de clase con su lista.')
            return redirect('sala_computo')
    if es_envio_evento and evento_form.is_valid():
        datos = evento_form.cleaned_data
        with transaction.atomic():
            ponente_externo = None
            tipo_ponente = 'Interno'
            if datos['pertenece_al_plantel'] == 'no':
                tipo_ponente = 'Externo'
                ponente_externo = Externo.objects.create(
                    nombre=datos['nombre_ponente_externo'].strip(),
                    apellidos=datos['apellidos_ponente_externo'].strip(),
                    institucion=datos['institucion_ponente_externo'].strip() or None,
                )
            EventoTallerConferencia.objects.create(
                tipo_evento=datos['tipo_evento'],
                nombre_evento=datos['nombre_evento'].strip(),
                tipo_ponente=tipo_ponente,
                ponente_interno=datos.get('persona'),
                ponente_externo=ponente_externo,
                fecha=datos['fecha'],
                hora_inicio=datos['hora_inicio'],
                hora_fin=datos['hora_fin'],
            )
        messages.success(request, 'El evento se guardó correctamente.')
        return redirect('sala_computo')

    equipos_sala = Equipo.objects.filter(lugar='Sala')
    equipos_sala_disponibles = _equipos_disponibles('Sala')
    total_equipos = equipos_sala.count()
    equipos_ocupados = _contar_equipos_ocupados(equipos_sala)
    registros = Registro.objects.filter(modulo='Sala_Computo').select_related(
        'persona', 'externo', 'equipo', 'clase__materia', 'clase__grupo', 'evento',
    ).order_by('-fecha', '-hora_entrada')
    contexto = {
        'clase_form': clase_form,
        'lista_alumnos_preparados': _borrador_preparado(request) if es_envio_clase else None,
        'evento_form': evento_form,
        'active_schedule_view': 'clase' if es_envio_clase else 'evento' if es_envio_evento else '',
        'equipos_total': total_equipos,
        'equipos_ocupados': equipos_ocupados,
        'equipos_disponibles': equipos_sala_disponibles.count(),
        'equipos_ocupados_porcentaje': round(equipos_ocupados * 100 / total_equipos) if total_equipos else 0,
        'fecha_hoy': timezone.localdate().isoformat(),
        'historial_registros': registros,
    }
    return render(request, 'inicio/Sala_Computo/sala_computo.html', contexto)


def agenda_programada_sala_view(request):
    hoy = timezone.localdate()
    clases = Clase.objects.filter(fecha__gte=hoy).select_related(
        'materia', 'grupo', 'docente', 'docente__carrera',
    ).order_by('fecha', 'hora_inicio')
    eventos = EventoTallerConferencia.objects.filter(fecha__gte=hoy).select_related(
        'ponente_interno', 'ponente_externo',
    ).order_by('fecha', 'hora_inicio')
    return render(request, 'inicio/Sala_Computo/agenda_programada.html', {
        'clases_agendadas': clases,
        'puede_editar_listas': request.user.is_active and puede_operar_sala(request.user),
        'eventos_agendados': eventos,
        'fecha_hoy': hoy,
    })


def _serie_futura_de_clase(clase):
    """Sesiones futuras contiguas de la misma programación y horario."""
    if not clase.programacion_id:
        return [clase]
    sesiones = list(Clase.objects.filter(
        programacion_id=clase.programacion_id,
        materia_id=clase.materia_id,
        grupo_id=clase.grupo_id,
        docente_id=clase.docente_id,
        hora_inicio=clase.hora_inicio,
        hora_fin=clase.hora_fin,
        fecha__gte=timezone.localdate(),
    ).order_by('fecha', 'pk'))
    bloques = []
    bloque = []
    anterior = None
    for sesion in sesiones:
        if anterior and (sesion.fecha - anterior.fecha).days > 7:
            bloques.append(bloque)
            bloque = []
        bloque.append(sesion)
        anterior = sesion
    if bloque:
        bloques.append(bloque)
    return next((grupo for grupo in bloques if any(item.pk == clase.pk for item in grupo)), [clase])


def _clases_serie_desde_ids(ids_texto, minimo=2):
    try:
        ids = list(dict.fromkeys(int(item) for item in ids_texto.split(',') if item.strip()))
    except (AttributeError, TypeError, ValueError):
        return []
    if len(ids) < minimo:
        return []
    clases = list(Clase.objects.filter(pk__in=ids).select_related('materia', 'grupo', 'docente').order_by('fecha', 'hora_inicio'))
    if len(clases) != len(ids):
        return []
    firma = (clases[0].materia_id, clases[0].grupo_id, clases[0].docente_id, clases[0].hora_inicio, clases[0].hora_fin)
    if any((clase.materia_id, clase.grupo_id, clase.docente_id, clase.hora_inicio, clase.hora_fin) != firma for clase in clases):
        return []
    if any((clases[index].fecha - clases[index - 1].fecha).days > 7 for index in range(1, len(clases))):
        return []
    return clases


def editar_serie_clase_agendada_view(request):
    ids_texto = request.POST.get('clases_ids', '') if request.method == 'POST' else request.GET.get('clases', '')
    clases = _clases_serie_desde_ids(ids_texto, minimo=1)
    if (
        not clases
        or not clases[0].programacion_id
        or any(clase.programacion_id != clases[0].programacion_id for clase in clases)
    ):
        messages.error(request, 'No se pudo identificar una serie recurrente válida para editar.')
        return redirect('agenda_programada_sala')

    dias_guardados = sorted({str(clase.fecha.weekday()) for clase in clases})
    clase_base = clases[0]
    sesion_id = request.POST.get('sesion_clase_id', '') if request.method == 'POST' else request.GET.get('sesion', '')
    sesion_seleccionada = next((clase for clase in clases if str(clase.pk) == str(sesion_id)), clase_base)
    catalogos = _catalogos_clase_por_carrera(clase_base.materia.carrera)
    inicial = {
        'numero_cuenta_docente': clase_base.docente.matricula,
        'nombre_docente': str(clase_base.docente),
        'docente_id': clase_base.docente_id,
        'carrera': str(clase_base.materia.carrera_id),
        'materia': str(clase_base.materia_id),
        'grupo': str(clase_base.grupo_id),
        'fecha': clase_base.fecha,
        'fecha_fin_repeticion': clases[-1].fecha,
        'hora_inicio': clase_base.hora_inicio,
        'hora_fin': clase_base.hora_fin,
        'dias_repeticion': dias_guardados,
    }
    if request.method == 'POST':
        cuenta = request.POST.get('numero_cuenta_docente', '').strip()
        docente_post = Persona.objects.con_perfiles('Docente').select_related('carrera').filter(matricula=cuenta).first()
        carrera_id = request.POST.get('carrera', '')
        carrera_post = Carrera.objects.filter(pk=carrera_id).first() if carrera_id.isdecimal() else None
        catalogos = _catalogos_clase_por_carrera(docente_post.carrera if docente_post and docente_post.carrera_id else carrera_post)
    form = EditarSerieClaseForm(request.POST or None, initial=inicial, catalogos=catalogos, sesion=sesion_seleccionada)
    if request.method == 'POST' and form.is_valid():
        datos = form.cleaned_data
        dias = {int(dia) for dia in datos['dias_repeticion']}
        fechas = [
            datos['fecha'] + timedelta(days=offset)
            for offset in range((datos['fecha_fin_repeticion'] - datos['fecha']).days + 1)
            if (datos['fecha'] + timedelta(days=offset)).weekday() in dias
        ]
        fechas_conservadas = set(fechas)
        try:
            with transaction.atomic():
                programacion = ProgramacionClase.objects.select_for_update().filter(
                    pk=clase_base.programacion_id,
                ).first()
                if programacion is None:
                    raise ValidationError('La programación cambió. Recarga la agenda.')
                exigir_autorizacion(request, obtener_clase(sesion_seleccionada.pk))
                _comprobar_revision_edicion(request, obtener_clase(sesion_seleccionada.pk))
                clases_bloqueadas = list(Clase.objects.select_for_update().filter(
                    pk__in=[clase.pk for clase in clases],
                    programacion_id=programacion.pk,
                ))
                if len(clases_bloqueadas) != len(clases):
                    raise ValidationError('Las sesiones cambiaron. Recarga la agenda.')
                if any(not autorizacion_vigente(request, clase) for clase in clases_bloqueadas):
                    raise ValidationError('No estás autorizado para todas las sesiones de esta edición.', code='autorizacion_requerida')
                integrantes_anteriores = {clase.pk: list(alumnos_clase(clase).values_list('pk', flat=True)) for clase in clases_bloqueadas}
                existentes_por_fecha = {
                    clase.fecha: clase for clase in clases_bloqueadas
                }
                obsoletas = [
                    clase for clase in clases_bloqueadas
                    if clase.fecha not in fechas_conservadas
                ]
                if any(alumnos_protegidos(clase) or sesion_finalizada(clase) for clase in obsoletas):
                    raise ValidationError(
                        'No se puede quitar una fecha de la recurrencia porque tiene asistencias registradas.'
                    )
                planeadas = []
                for fecha in fechas:
                    clase = existentes_por_fecha.get(fecha) or Clase()
                    clase.programacion = programacion
                    clase.materia_id = datos['materia']
                    clase.grupo_id = datos['grupo']
                    clase.docente = datos['numero_cuenta_docente']
                    clase.fecha = fecha
                    clase.hora_inicio = datos['hora_inicio']
                    clase.hora_fin = datos['hora_fin']
                    if clase.pk:
                        _validar_cambio_academico(clase)
                        reemplazada = request.POST.get('alumnos') is not None and (
                            clase.pk == sesion_seleccionada.pk or (request.POST.get('alcance_lista') == 'siguientes'
                            and clase.fecha >= sesion_seleccionada.fecha and not alumnos_protegidos(clase))
                        )
                        ids_comprobar = json.loads(request.POST['alumnos']) if reemplazada else integrantes_anteriores[clase.pk]
                        validar_integrantes(ids_comprobar, clase=clase)
                    if clase.pk and sesion_activa(clase):
                        clase._captura_manual_sala = True
                    try:
                        clase.full_clean()
                    finally:
                        if hasattr(clase, '_captura_manual_sala'):
                            del clase._captura_manual_sala
                    planeadas.append(clase)
                nuevas = []
                for clase in planeadas:
                    nueva = clase.pk is None
                    clase.save(captura_manual_sala=not nueva and sesion_activa(clase))
                    if nueva:
                        nuevas.append(clase)
                if request.POST.get('alumnos') is not None:
                    seleccionada = next((item for item in planeadas if item.pk == sesion_seleccionada.pk), None)
                    if seleccionada is None:
                        raise ValidationError('Conserva la sesión seleccionada para aplicar el alcance de integrantes.')
                    guardar_lista(
                        seleccionada, json.loads(request.POST['alumnos']),
                        alcance=request.POST.get('alcance_lista', 'sesion'),
                        revision=estado_lista(seleccionada)['revision'],
                        autorizar=lambda destino: autorizacion_vigente(request, destino),
                    )
                for nueva in nuevas:
                    heredar_lista_programacion(nueva)
                if obsoletas:
                    Clase.objects.filter(pk__in=[clase.pk for clase in obsoletas]).delete()
        except (ValidationError, ValueError, TypeError) as error:
            form.add_error(None, error.messages if isinstance(error, ValidationError) else 'La lista preparada no es válida.')
        else:
            messages.success(request, f'La serie quedó actualizada con {len(fechas)} fechas.')
            sesion_actual = next((item for item in planeadas if item.pk == sesion_seleccionada.pk), planeadas[0])
            return redirect(reverse('editar_serie_clase_agendada', query={
                'clases': ','.join(str(item.pk) for item in planeadas),
                'sesion': sesion_actual.pk,
            }))

    return render(request, 'inicio/Sala_Computo/editar_agenda.html', {
        'form': form,
        'titulo': 'Editar serie de clase',
        'lista_alumnos_edicion': _contexto_lista_edicion(request, obtener_clase(sesion_seleccionada.pk), form, 'serie'),
        'tipo_edicion': 'serie_clase',
        'clases_serie_ids': ','.join(str(clase.pk) for clase in clases),
        'clases_serie_total': len(clases),
        'tiene_programacion': bool(clase_base.programacion_id),
        'sesion_clase_id': sesion_seleccionada.pk,
        'fecha_sesion_seleccionada': sesion_seleccionada.fecha,
        'editar_sesion_url': reverse('editar_clase_agendada', args=[sesion_seleccionada.pk]),
        'fecha_fin_serie': clases[-1].fecha,
        'dias_serie': dias_guardados,
        'dias_serie_opciones': form.fields['dias_repeticion'].choices,
    })


@require_POST
def eliminar_serie_clase_agendada_view(request):
    clases = _clases_serie_desde_ids(request.POST.get('clases_ids', ''))
    if not clases:
        messages.error(request, 'No se pudo identificar una serie recurrente válida para eliminar.')
    elif any(clase.asistencias.exists() for clase in clases):
        messages.error(request, 'No se puede eliminar la serie completa porque una o más fechas tienen asistencias registradas.')
    else:
        ids = [clase.pk for clase in clases]
        with transaction.atomic():
            Clase.objects.filter(pk__in=ids).delete()
        messages.success(request, f'Se eliminaron {len(ids)} fechas de la serie.')
    return redirect('agenda_programada_sala')


def _comprobar_revision_edicion(request, clase):
    if request.POST.get('alumnos') is not None and request.POST.get('revision_lista') != estado_lista(clase)['revision']:
        raise ValidationError('La lista o sus entradas cambiaron. Recarga antes de guardar.')


def _contexto_lista_edicion(request, clase, form, alcance):
    datos = datos_lista(clase, request)
    datos['alcance'] = alcance
    datos['alcance_guardado'] = request.POST.get('alcance_lista', 'sesion') if form.is_bound else 'sesion'
    if form.is_bound and request.POST.get('alumnos') is not None:
        try:
            ids = json.loads(request.POST['alumnos'])
            if isinstance(ids, list) and all(type(pk) is int for pk in ids):
                personas = {p.pk: p for p in Persona.objects.filter(pk__in=ids).select_related('grupo', 'carrera')}
                datos['incluidos'] = [datos_alumno(personas[pk], privado=datos['autorizada']) for pk in ids if pk in personas]
                datos['revision'] = request.POST.get('revision_lista', datos['revision'])
                datos['grupo_id'] = request.POST.get('grupo', clase.grupo_id)
        except (ValueError, TypeError):
            pass
    return datos

def editar_clase_agendada_view(request, clase_id):
    clase = get_object_or_404(Clase.objects.select_related('materia__carrera', 'grupo', 'docente__carrera'), pk=clase_id)
    clases_serie = _serie_futura_de_clase(clase)
    catalogos = _catalogos_clase_por_carrera(clase.materia.carrera)
    if request.method == 'POST':
        cuenta = request.POST.get('numero_cuenta_docente', '').strip()
        docente_post = Persona.objects.con_perfiles('Docente').select_related('carrera').filter(matricula=cuenta).first()
        carrera_id = request.POST.get('carrera', '')
        carrera_post = Carrera.objects.filter(pk=carrera_id).first() if carrera_id.isdecimal() else None
        catalogos = _catalogos_clase_por_carrera(docente_post.carrera if docente_post and docente_post.carrera_id else carrera_post)
    inicial = {
        'numero_cuenta_docente': clase.docente.matricula,
        'nombre_docente': str(clase.docente),
        'docente_id': clase.docente_id,
        'carrera': str(clase.materia.carrera_id),
        'materia': str(clase.materia_id),
        'grupo': str(clase.grupo_id),
        'fecha': clase.fecha,
        'hora_inicio': clase.hora_inicio,
        'hora_fin': clase.hora_fin,
    }
    form = EditarClaseAgendadaForm(request.POST or None, initial=inicial, catalogos=catalogos, sesion=clase)
    if request.method == 'POST' and form.is_valid():
        datos = form.cleaned_data
        try:
            with transaction.atomic():
                clase = bloquear_sesion(clase)
                exigir_autorizacion(request, clase)
                _comprobar_revision_edicion(request, clase)
                ids = _integrantes_preparados(request.POST, clase)
                clase.materia_id = datos['materia']
                clase.grupo_id = datos['grupo']
                clase.docente = datos['numero_cuenta_docente']
                clase.fecha = datos['fecha']
                clase.hora_inicio = datos['hora_inicio']
                clase.hora_fin = datos['hora_fin']
                _validar_cambio_academico(clase)
                validar_integrantes(ids, clase=clase)
                clase.save(captura_manual_sala=sesion_activa(clase))
                guardar_lista(clase, ids, alcance=request.POST.get('alcance_lista', 'sesion'),
                    revision=estado_lista(clase)['revision'],
                    autorizar=lambda destino: autorizacion_vigente(request, destino))
        except (ValidationError, ValueError, TypeError) as error:
            form.add_error(None, error.messages if isinstance(error, ValidationError) else 'La lista preparada no es válida.')
        else:
            messages.success(request, 'La fecha de clase se actualizó correctamente.')
            return redirect('editar_clase_agendada', clase_id=clase.pk)
    return render(request, 'inicio/Sala_Computo/editar_agenda.html', {
        'form': form,
        'titulo': 'Editar fecha de clase',
        'lista_alumnos_edicion': _contexto_lista_edicion(request, obtener_clase(clase.pk), form, 'sesion'),
        'tipo_edicion': 'clase',
        'clases_serie_ids': ','.join(str(item.pk) for item in clases_serie),
        'clases_serie_total': len(clases_serie),
        'tiene_programacion': bool(clase.programacion_id),
        'sesion_clase_id': clase.pk,
        'fecha_sesion_seleccionada': clase.fecha,
        'editar_sesion_url': request.path,
        'editar_serie_url': reverse('editar_serie_clase_agendada'),
        'fecha_fin_serie': clases_serie[-1].fecha,
        'dias_serie': sorted({str(item.fecha.weekday()) for item in clases_serie}),
        'dias_serie_opciones': EditarSerieClaseForm.base_fields['dias_repeticion'].choices,
    })


def editar_evento_agendado_view(request, evento_id):
    evento = get_object_or_404(EventoTallerConferencia.objects.select_related('ponente_interno', 'ponente_externo'), pk=evento_id)
    inicial = {
        'tipo_evento': evento.tipo_evento,
        'nombre_evento': evento.nombre_evento,
        'pertenece_al_plantel': 'si' if evento.tipo_ponente == 'Interno' else 'no',
        'numero_cuenta_ponente': evento.ponente_interno.matricula if evento.ponente_interno_id else '',
        'nombre_ponente_interno': str(evento.ponente_interno) if evento.ponente_interno_id else '',
        'persona_id': evento.ponente_interno_id,
        'nombre_ponente_externo': evento.ponente_externo.nombre if evento.ponente_externo_id else '',
        'apellidos_ponente_externo': evento.ponente_externo.apellidos if evento.ponente_externo_id else '',
        'institucion_ponente_externo': evento.ponente_externo.institucion if evento.ponente_externo_id else '',
        'fecha': evento.fecha,
        'hora_inicio': evento.hora_inicio,
        'hora_fin': evento.hora_fin,
        'estado_bloque': evento.estado_bloque,
    }
    form = EditarEventoAgendadoForm(request.POST or None, initial=inicial)
    if request.method == 'POST' and form.is_valid():
        datos = form.cleaned_data
        try:
            with transaction.atomic():
                evento.tipo_evento = datos['tipo_evento']
                evento.nombre_evento = datos['nombre_evento'].strip()
                evento.fecha = datos['fecha']
                evento.hora_inicio = datos['hora_inicio']
                evento.hora_fin = datos['hora_fin']
                evento.estado_bloque = datos.get('estado_bloque', False)
                if datos['pertenece_al_plantel'] == 'si':
                    evento.tipo_ponente = 'Interno'
                    evento.ponente_interno = datos['persona']
                    evento.ponente_externo = None
                else:
                    externo = evento.ponente_externo or Externo()
                    externo.nombre = datos['nombre_ponente_externo'].strip()
                    externo.apellidos = datos['apellidos_ponente_externo'].strip()
                    externo.institucion = datos.get('institucion_ponente_externo', '').strip() or None
                    externo.save()
                    evento.tipo_ponente = 'Externo'
                    evento.ponente_interno = None
                    evento.ponente_externo = externo
                evento.save()
        except ValidationError as error:
            form.add_error(None, error.messages)
        else:
            messages.success(request, 'El evento se actualizó correctamente.')
            return redirect('editar_evento_agendado', evento_id=evento.pk)
    return render(request, 'inicio/Sala_Computo/editar_agenda.html', {
        'form': form,
        'titulo': 'Editar evento',
        'tipo_edicion': 'evento',
    })


@require_POST
def eliminar_clase_agendada_view(request, clase_id):
    clase = get_object_or_404(Clase, pk=clase_id)
    if clase.asistencias.exists():
        messages.error(request, 'No se puede borrar esta fecha porque ya tiene asistencias registradas.')
    else:
        clase.delete()
        messages.success(request, 'La fecha de clase se eliminó correctamente.')
    return redirect('agenda_programada_sala')


@require_POST
def eliminar_evento_agendado_view(request, evento_id):
    evento = get_object_or_404(EventoTallerConferencia, pk=evento_id)
    evento.delete()
    messages.success(request, 'El evento se eliminó correctamente.')
    return redirect('agenda_programada_sala')

def buscar_docente_sala_view(request):
    if request.method != 'GET':
        return JsonResponse({'encontrado': False, 'error': 'Método no permitido.'}, status=405)

    cuenta = request.GET.get('cuenta', '').strip()
    if not cuenta:
        return JsonResponse({'encontrado': False, 'error': 'Ingresa el número de cuenta del docente.'}, status=400)
    if request.GET.get('numeric_only') == '1' and not _es_numero_cuenta(cuenta):
        return JsonResponse({
            'encontrado': False,
            'error': 'El número de cuenta debe contener únicamente números.',
        }, status=400)

    docente = Persona.objects.con_perfiles('Docente').select_related('carrera').filter(
        matricula=cuenta,
    ).first()
    if docente is None:
        return JsonResponse({
            'encontrado': False,
            'error': 'No se encontró un docente con ese número de cuenta.',
        }, status=404)

    return JsonResponse({
        'encontrado': True,
        'persona_id': docente.pk,
        'nombre': f'{docente.nombre} {docente.apellidos}'.strip(),
        'carrera_id': docente.carrera_id,
        'carrera': docente.carrera.nombre_carrera if docente.carrera_id else '',
    })


def _catalogos_clase_por_carrera(carrera=None, docente=None):
    carreras = (
        [docente.carrera]
        if docente and docente.carrera_id
        else Carrera.objects.order_by('nombre_carrera')
    )
    return {
        'carreras': [{'id': item.pk, 'nombre': item.nombre_carrera} for item in carreras],
        'materias': [
            {'id': materia.pk, 'nombre': materia.nombre_materia}
            for materia in Materia.objects.filter(carrera=carrera).order_by('nombre_materia')
        ],
        'grupos': [
            {'id': grupo.pk, 'nombre': str(grupo)}
            for grupo in Grupo.objects.filter(carrera=carrera).order_by(
                'nombre_grupo', 'semestre', 'turno',
            )
        ],
    }


def catalogos_clase_docente_view(request):
    if request.method != 'GET':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    cuenta = request.GET.get('cuenta', '').strip()
    carrera_id = request.GET.get('carrera', '').strip()
    if not cuenta or not carrera_id:
        return JsonResponse({
            'error': 'Indica el número de cuenta del docente y la carrera.',
        }, status=400)
    if not _es_numero_cuenta(cuenta):
        return JsonResponse({
            'error': 'El número de cuenta debe contener únicamente números.',
        }, status=400)

    docente = Persona.objects.con_perfiles('Docente').select_related('carrera').filter(
        matricula=cuenta,
    ).first()
    if docente is None:
        return JsonResponse({'error': 'No se encontró un docente con ese número de cuenta.'}, status=404)
    permitir_otra_carrera = request.GET.get('allow_other_career') == '1'
    if docente.carrera_id and str(docente.carrera_id) != carrera_id and not permitir_otra_carrera:
        return JsonResponse({'error': 'La carrera seleccionada no corresponde al docente.'}, status=400)
    if not carrera_id.isdecimal():
        return JsonResponse({'error': 'Selecciona una carrera válida.'}, status=400)
    carrera = Carrera.objects.filter(pk=carrera_id).first()
    if carrera is None:
        return JsonResponse({'error': 'No se encontró la carrera seleccionada.'}, status=404)

    return JsonResponse(_catalogos_clase_por_carrera(carrera, docente))


def _clases_para_registro(fecha):
    return Clase.objects.filter(fecha=fecha).select_related(
        'docente', 'materia', 'grupo__carrera',
    ).order_by('hora_inicio')


def _actividad_en_horario_sala(actividad, momento):
    inicio = datetime.combine(actividad.fecha, actividad.hora_inicio) - timedelta(minutes=5)
    fin = datetime.combine(actividad.fecha, actividad.hora_fin)
    return inicio <= momento.replace(tzinfo=None) < fin


def _datos_clase_sala(clase, momento):
    return {
        'id': clase.pk, 'nombre': f'{clase.materia} · Grupo {clase.grupo} · {clase.hora_inicio:%H:%M}–{clase.hora_fin:%H:%M}',
        'docente': f'{clase.docente.nombre} {clase.docente.apellidos}'.strip(),
        'cuenta_docente': '', 'materia': str(clase.materia), 'grupo': str(clase.grupo),
        'nombre_grupo': clase.grupo.nombre_grupo, 'grupo_id': clase.grupo_id,
        'carrera': str(clase.grupo.carrera), 'semestre': clase.grupo.semestre, 'turno': clase.grupo.turno,
        'hora_inicio': clase.hora_inicio.strftime('%H:%M'), 'hora_fin': clase.hora_fin.strftime('%H:%M'),
        'startsAt': f'{clase.fecha.isoformat()}T{clase.hora_inicio:%H:%M}',
        'endsAt': f'{clase.fecha.isoformat()}T{clase.hora_fin:%H:%M}',
        'en_horario': sesion_activa(clase, momento),
        'proxima': datetime.combine(clase.fecha, clase.hora_inicio) > momento.replace(tzinfo=None),
        'origen': 'manual' if clase.origen_manual else 'agendada',
        'entradas_registradas': Asistencia.objects.filter(clase=clase, estado='Asistió').count(),
    }


def _respuesta_clases_registro(clases, momento):
    return JsonResponse({'clases': [_datos_clase_sala(clase, momento) for clase in clases]})


def clases_registro_view(request):
    if request.method != 'GET':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    momento = timezone.localtime()
    try:
        fecha = datetime.strptime(request.GET['fecha'], '%Y-%m-%d').date() if 'fecha' in request.GET else momento.date()
    except ValueError:
        return JsonResponse({'error': 'Selecciona una fecha válida.'}, status=400)
    return _respuesta_clases_registro(_clases_para_registro(fecha), momento)


def buscar_clases_registro_view(request):
    if request.method != 'GET':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    cuenta = request.GET.get('docente', '').strip()
    grupo = request.GET.get('grupo', '').strip()
    materia = request.GET.get('materia', '').strip()
    if not any((cuenta, grupo, materia)):
        return JsonResponse({'error': 'Indica al menos un dato para buscar la clase.'}, status=400)
    if cuenta and not _es_numero_cuenta(cuenta):
        return JsonResponse({
            'error': 'El número de cuenta debe contener únicamente números.',
        }, status=400)

    momento = timezone.localtime()
    clases = _clases_para_registro(momento.date())
    if cuenta:
        clases = clases.filter(docente__matricula__icontains=cuenta)
    if grupo:
        clases = clases.filter(grupo__nombre_grupo__icontains=grupo)
    if materia:
        clases = clases.filter(materia__nombre_materia__icontains=materia)
    return _respuesta_clases_registro(clases, momento)


@require_GET
def alumnos_clase_registro_view(request):
    try:
        clase = obtener_clase(_id_formulario(request.GET, 'clase_id'))
        alumnos = []
        asistencias = {a.alumno_id: a for a in Asistencia.objects.filter(clase=clase).select_related('registro__equipo')}
        entradas = {r.persona_id: r for r in Registro.objects.filter(clase=clase, persona_id__isnull=False).select_related('equipo').order_by('pk')}
        for alumno in alumnos_clase(clase).select_related('grupo', 'carrera'):
            fila = datos_alumno(alumno, privado=False)
            asistencia = asistencias.get(alumno.pk)
            entrada = asistencia.registro if asistencia and asistencia.registro_id else entradas.get(alumno.pk)
            fila['entrada'] = _entrada_confirmada(entrada) if entrada else None
            fila['incorporado'] = alumno.grupo_id != clase.grupo_id
            alumnos.append(fila)
        return JsonResponse({
            'clase': _datos_clase_sala(clase, timezone.localtime()),
            'alumnos': alumnos, 'equipos': _equipos_sala_json(),
        })
    except (ValidationError, ValueError, TypeError) as error:
        return error_lista(error if isinstance(error, ValidationError) else ValidationError('Selecciona una clase válida.'))


def _equipos_sala_json():
    return [{'id': equipo.pk, 'nombre': equipo.no_equipo} for equipo in _ordenar_equipos_por_numero(_equipos_disponibles('Sala'))]


def _entrada_confirmada(registro):
    return {
        'confirmada': True, 'registro_id': registro.pk,
        'hora': registro.hora_entrada.strftime('%H:%M'), 'hora_entrada': registro.hora_entrada.strftime('%H:%M'),
        'equipo': registro.equipo.no_equipo if registro.equipo_id else None,
        'equipo_id': registro.equipo_id, 'salida': registro.hora_salida.strftime('%H:%M') if registro.hora_salida else None,
    }


def _alumno_entrada_clase(clase, datos):
    alumno_id = _id_formulario(datos, 'alumno_id')
    cuenta = cuenta_institucional(datos.get('cuenta'))
    alumnos = validar_integrantes([alumno_id], clase=clase)
    alumno = alumnos[alumno_id]
    if alumno.matricula != cuenta:
        raise ValidationError('La cuenta no corresponde al alumno seleccionado.')
    if not alumnos_clase(clase).filter(pk=alumno_id).exists():
        raise ValidationError('El alumno no pertenece a la lista efectiva de esta clase.')
    return alumno


@require_POST
def validar_entrada_clase_view(request):
    try:
        clase = obtener_clase(_id_formulario(request.POST, 'clase_id'))
        alumno = _alumno_entrada_clase(clase, request.POST)
        asistencia = Asistencia.objects.filter(clase=clase, alumno=alumno).select_related('registro__equipo').first()
        if asistencia and asistencia.registro_id and asistencia.estado == 'Asistió':
            return JsonResponse({'validada': True, 'yaRegistrado': True, 'entrada': _entrada_confirmada(asistencia.registro)})
        previa = Registro.objects.filter(clase=clase, persona=alumno).select_related('equipo').order_by('pk').first()
        if previa:
            return JsonResponse({'validada': True, 'yaRegistrado': True, 'entrada': _entrada_confirmada(previa)})
        if asistencia:
            raise ValidationError('Este alumno ya tiene una asistencia protegida.', code='conflicto')
        if not sesion_activa(clase):
            raise ValidationError('La clase no está activa.', code='conflicto')
        return JsonResponse({'validada': True, 'equipos': _equipos_sala_json()})
    except (ValidationError, ValueError, TypeError) as error:
        return error_lista(error if isinstance(error, ValidationError) else ValidationError('Los datos enviados no son válidos.'))






@require_GET
def alumnos_clase_manual_sala_view(request):
    return alumnos_grupo_agenda_view(request)


@require_GET
def alumnos_grupo_agenda_view(request):
    try:
        carrera = carrera_preparacion(request)
        grupo_id = _id_formulario(request.GET, 'grupo')
        if not Grupo.objects.filter(pk=grupo_id, carrera_id=carrera).exists():
            raise ValidationError('El grupo no corresponde a la carrera seleccionada.')
        materia = request.GET.get('materia')
        if materia and (not materia.isdecimal() or not Materia.objects.filter(pk=materia, carrera_id=carrera).exists()):
            raise ValidationError('La materia no corresponde a la carrera seleccionada.')
        alumnos = alumnos_compatibles(carrera).filter(grupo_id=grupo_id).order_by('apellidos', 'nombre', 'pk')
        return JsonResponse({'alumnos': [datos_alumno(p) for p in alumnos]})
    except (ValidationError, ValueError, TypeError) as error:
        return error_lista(error if isinstance(error, ValidationError) else ValidationError('Selecciona datos académicos válidos.'))


def eventos_registro_view(request):
    if request.method != 'GET':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    momento = timezone.localtime()
    eventos = [
        evento
        for evento in EventoTallerConferencia.objects.filter(
            fecha=momento.date(),
        ).order_by('hora_inicio')
        if _actividad_en_horario_sala(evento, momento)
    ]
    return JsonResponse({
        'eventos': [
            {
                'id': evento.pk,
                'nombre': (
                    f'{evento.nombre_evento} · '
                    f'{evento.hora_inicio:%H:%M}–{evento.hora_fin:%H:%M}'
                ),
            }
            for evento in eventos
        ],
    })


def _persona_tiene_sesion_activa_sala(persona, fecha):
    return Registro.objects.filter(
        modulo='Sala_Computo',
        persona=persona,
        fecha=fecha,
        hora_salida__isnull=True,
    ).exists()


def alumnos_busqueda_view(request):
    if request.method != 'GET':
        return JsonResponse({'encontrado': False, 'error': 'Método no permitido.'}, status=405)

    cuenta = request.GET.get('cuenta', '').strip()
    if not cuenta:
        return JsonResponse({'encontrado': False, 'error': 'Ingresa el número de cuenta del alumno.'}, status=400)
    if not _es_numero_cuenta(cuenta):
        return JsonResponse({
            'encontrado': False,
            'error': 'El número de cuenta debe contener únicamente números.',
        }, status=400)
    alumno = Persona.objects.con_perfiles('Alumno').filter(matricula=cuenta).first()
    if alumno is None:
        return JsonResponse({'encontrado': False, 'error': 'No se encontró un alumno con ese número de cuenta.'}, status=404)
    if request.GET.get('tipo') == 'visita' and _persona_tiene_sesion_activa_sala(alumno, timezone.localdate()):
        return JsonResponse({
            'encontrado': False,
            'error': 'La persona ya tiene una sesión activa en Sala de Cómputo.',
            'codigo': 'sesion_activa',
        }, status=409)
    return JsonResponse({
        'encontrado': True,
        'persona_id': alumno.pk,
        'nombre': f'{alumno.nombre} {alumno.apellidos}'.strip(),
    })


def equipos_sala_view(request):
    if request.method != 'GET':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)
    equipos = Equipo.objects.filter(lugar='Sala')
    if request.GET.get('todos') != '1':
        equipos = _equipos_disponibles('Sala')
    equipos = _ordenar_equipos_por_numero(equipos)
    return JsonResponse({
        'equipos': [
            {
                'id': equipo.pk,
                'nombre': equipo.no_equipo,
                'bien_patrimonial': equipo.no_bien_patrimonial or '',
            }
            for equipo in equipos
        ],
    })


def _id_formulario(data, campo, requerido=True):
    valor = data.get(campo, '')
    if not valor and not requerido:
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        raise ValidationError(f'El campo {campo} debe contener un identificador válido.')


def _crear_registro(request, *, momento, persona=None, externo=None, equipo=None, clase=None, evento=None,
                    tipo_registro=None, motivo_uso=None):
    registro = Registro(
        modulo='Sala_Computo',
        tipo_registro=tipo_registro,
        motivo_uso=motivo_uso,
        fecha=momento.date(),
        hora_entrada=momento.time(),
        persona=persona,
        externo=externo,
        equipo=equipo,
        clase=clase,
        evento=evento,
        registrado_por=request.user if request.user.is_authenticated else None,
    )
    registro.save()
    return registro


def _registros_sala_por_institucion(institucion):
    registros = Registro.objects.filter(
        modulo='Sala_Computo',
        externo__isnull=False,
    )
    if institucion:
        return registros.filter(externo__institucion__iexact=institucion)
    return registros.filter(
        Q(externo__institucion__isnull=True)
        | Q(externo__institucion=''),
    )


def _existe_externo_en_registros(registros, nombre, apellidos):
    externos = registros.values_list('externo__nombre', 'externo__apellidos')
    return any(
        normalizar_nombre_sala(nombre_guardado) == nombre
        and normalizar_nombre_sala(apellidos_guardados) == apellidos
        for nombre_guardado, apellidos_guardados in externos.iterator()
    )


def registrar_entrada_view(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    tipo = request.POST.get('tipo', '')
    folios_evento = []
    try:
        equipo_id = _id_formulario(request.POST, 'equipo_id', requerido=False)
        with transaction.atomic():
            equipo = None

            if tipo == 'visita':
                persona_id = _id_formulario(request.POST, 'persona_id')
                persona = Persona.objects.select_for_update().con_perfiles('Alumno').filter(pk=persona_id).first()
                if persona is None:
                    return JsonResponse({'error': 'No se encontró al alumno seleccionado.'}, status=404)
                if _persona_tiene_sesion_activa_sala(persona, timezone.localdate()):
                    return JsonResponse({
                        'error': 'La persona ya tiene una sesión activa en Sala de Cómputo.',
                        'codigo': 'sesion_activa',
                    }, status=409)
                if equipo_id is not None:
                    equipo = _equipos_disponibles('Sala').select_for_update().filter(
                        pk=equipo_id,
                    ).first()
                    if equipo is None:
                        return JsonResponse({
                            'error': 'El equipo seleccionado ya no está disponible.',
                            'codigo': 'equipo_no_disponible',
                        }, status=409)
                registro = _crear_registro(
                    request, momento=timezone.localtime(), persona=persona, equipo=equipo,
                    tipo_registro='Visita', motivo_uso='Visita',
                )
            elif tipo == 'evento':
                try:
                    evento_ids = {int(valor) for valor in request.POST.getlist('evento_id')}
                except ValueError:
                    raise ValidationError('Selecciona talleres o eventos válidos.')
                if not evento_ids:
                    raise ValidationError('Selecciona al menos un taller o evento.')
                momento = timezone.localtime()
                # Serializa las entradas del día incluso si las selecciones no se cruzan.
                eventos = [
                    evento for evento in EventoTallerConferencia.objects.select_for_update()
                    .filter(fecha=momento.date()).order_by('pk')
                    if evento.pk in evento_ids
                ]
                if len(eventos) != len(evento_ids):
                    return JsonResponse({'error': 'No se encontró un evento vigente para hoy.'}, status=404)
                if any(not _actividad_en_horario_sala(evento, momento) for evento in eventos):
                    return JsonResponse({
                        'error': 'El evento no puede registrarse fuera de su horario.',
                    }, status=409)
                nombre = normalizar_nombre_sala(request.POST.get('nombre', ''))
                apellidos = normalizar_nombre_sala(request.POST.get('apellidos', ''))
                institucion = request.POST.get('institucion', '').strip()
                if not nombre or not apellidos:
                    return JsonResponse({'error': 'Captura nombre y apellidos del asistente.'}, status=400)
                validar_nombre_sala(nombre, 'el nombre del asistente')
                validar_nombre_sala(apellidos, 'los apellidos del asistente')
                registros_externos = _registros_sala_por_institucion(institucion)
                asistentes_previos = registros_externos.filter(evento_id__in=evento_ids)
                if _existe_externo_en_registros(asistentes_previos, nombre, apellidos):
                    return JsonResponse({
                        'error': 'Esta persona ya está registrada para el evento.',
                    }, status=409)
                sesiones_activas = registros_externos.filter(fecha=momento.date(), hora_salida__isnull=True)
                if _existe_externo_en_registros(sesiones_activas, nombre, apellidos):
                    return JsonResponse({
                        'error': 'La persona ya tiene una sesión activa en Sala de Cómputo.',
                    }, status=409)
                if equipo_id is not None:
                    equipo = _equipos_disponibles('Sala').select_for_update().filter(
                        pk=equipo_id,
                    ).first()
                    if equipo is None:
                        return JsonResponse({
                            'error': 'El equipo seleccionado ya no está disponible.',
                        }, status=409)
                externo = Externo(nombre=nombre, apellidos=apellidos, institucion=institucion or None)
                externo.full_clean()
                externo.save()
                # El equipo se conserva hasta que cierre el evento que termina al último.
                evento_equipo = max(eventos, key=lambda evento: evento.hora_fin)
                for evento in eventos:
                    registro = _crear_registro(
                        request, momento=momento, externo=externo,
                        equipo=equipo if evento == evento_equipo else None,
                        evento=evento, tipo_registro='Evento', motivo_uso='Visita',
                    )
                    folios_evento.append(registro.pk)
            else:
                return JsonResponse({'error': 'El tipo de entrada no es válido.'}, status=400)
    except ValidationError as error:
        return JsonResponse({'error': '; '.join(error.messages)}, status=400)
    except IntegrityError:
        return JsonResponse({'error': 'No se pudo guardar la entrada por un conflicto de datos.'}, status=409)

    if folios_evento:
        return JsonResponse({
            'guardado': True, 'registro_id': folios_evento[0], 'registro_ids': folios_evento,
        })
    return JsonResponse({'guardado': True, 'registro_id': registro.pk})








@require_POST
def registrar_asistencia_view(request):
    if request.user.is_authenticated and not request.user.is_superuser and request.user.rol == 'visualizador':
        return JsonResponse({'error': 'La cuenta de visualización sólo tiene permisos de consulta.'}, status=403)
    try:
        with transaction.atomic():
            clase = bloquear_sesion(obtener_clase(_id_formulario(request.POST, 'clase_id')))
            alumno = _alumno_entrada_clase(clase, request.POST)
            Persona.objects.select_for_update().get(pk=alumno.pk)
            existente = Asistencia.objects.filter(clase=clase, alumno=alumno).select_related('registro__equipo').first()
            equipo_id = _id_formulario(request.POST, 'equipo_id', requerido=False)
            if existente:
                if existente.estado == 'Asistió' and existente.registro_id:
                    if existente.equipo_id != equipo_id:
                        raise ValidationError('Esta entrada ya fue guardada con otro equipo; no se modificó.')
                    return JsonResponse(dict(_entrada_confirmada(existente.registro), guardado=True, yaRegistrado=True, total=1))
                raise ValidationError('La asistencia de este alumno ya está protegida.')
            if Registro.objects.filter(clase=clase, persona=alumno).exists():
                raise ValidationError('El alumno ya tiene una entrada para esta clase; recarga la lista.', code='conflicto')
            momento = timezone.localtime()
            if not sesion_activa(clase, momento):
                raise ValidationError('La clase no está activa; no se registró la entrada.', code='conflicto')
            if Registro.objects.filter(modulo='Sala_Computo', persona=alumno, fecha=momento.date(), hora_salida__isnull=True).exists():
                raise ValidationError('El alumno ya tiene una sesión activa en Sala de Cómputo.', code='conflicto')
            equipo = None
            if equipo_id:
                Equipo.objects.select_for_update().filter(pk=equipo_id).first()
                equipo = _equipos_disponibles('Sala').filter(pk=equipo_id).first()
                if equipo is None:
                    raise ValidationError('El equipo ya no está disponible; selecciona otro o continúa sin equipo.', code='conflicto')
            registro = _crear_registro(request, momento=momento, persona=alumno, equipo=equipo, clase=clase, tipo_registro='Clase', motivo_uso='Clase')
            asistencia = Asistencia(clase=clase, alumno=alumno, estado='Asistió', registro=registro, equipo=equipo)
            asistencia.save(force_insert=True, permitir_alumno_adicional_sala=True)
            respuesta = dict(_entrada_confirmada(registro), guardado=True, total=1, equiposDisponibles=_equipos_sala_json())
        return JsonResponse(respuesta)
    except (ValidationError, ValueError, TypeError) as error:
        return error_lista(error if isinstance(error, ValidationError) else ValidationError('Confirma la cuenta del alumno seleccionado.'))
    except (IntegrityError, OperationalError) as error:
        return error_lista(error)


@require_POST
def registrar_clase_manual_view(request):
    """Prepara una clase persistente. Sus entradas se confirman después, una a una."""
    if request.user.is_authenticated and not request.user.is_superuser and request.user.rol == 'visualizador':
        return JsonResponse({'error': 'La cuenta de visualización sólo tiene permisos de consulta.'}, status=403)
    try:
        operacion = str(UUID(request.POST.get('operacion', '')))
        cuenta = cuenta_institucional(request.POST.get('numero_cuenta_docente'))
        ids = json.loads(request.POST.get('alumnos', 'null'))
        if not isinstance(ids, list) or any(type(pk) is not int for pk in ids):
            raise ValidationError('Envía los integrantes preparados de la clase.')
        form = RegistroClaseManualForm(request.POST)
        huella_datos = {campo: str(_id_formulario(request.POST, campo)) for campo in ('carrera', 'grupo', 'materia')}
        huella_datos.update(cuenta=cuenta, alumnos=sorted(ids))
        for campo in ('fecha', 'hora_inicio', 'hora_fin'):
            huella_datos[campo] = form.fields[campo].clean(request.POST.get(campo, '')).isoformat()
        huella = sha256(json.dumps(huella_datos, sort_keys=True).encode()).hexdigest()
        clave = 'manual:' + sha256(f'preparacion:{cuenta}:{operacion}'.encode()).hexdigest()[:33]
        with transaction.atomic():
            Session.objects.get_or_create(session_key=clave, defaults={
                'session_data': request.session.encode({'preparacion_manual': True}),
                'expire_date': request.session.get_expiry_date(),
            })
            recibo = Session.objects.select_for_update().get(session_key=clave)
            contenido = recibo.get_decoded()
            if not contenido.get('preparacion_manual'):
                raise ValidationError('No se pudo identificar la preparación.')
            if contenido.get('resultado'):
                if contenido.get('huella') != huella:
                    raise ValidationError('Esta preparación ya fue guardada con otros datos. Abre una captura nueva.')
                respuesta = contenido['resultado']
            else:
                if not form.is_valid():
                    raise ValidationError([str(e) for errores in form.errors.values() for e in errores])
                datos = form.cleaned_data
                clase = Clase(
                    docente=datos['numero_cuenta_docente'], materia=datos['materia'], grupo=datos['grupo'],
                    fecha=datos['fecha'], hora_inicio=datos['hora_inicio'], hora_fin=datos['hora_fin'],
                    origen_manual=True, cierre_asistencia_habilitado=True,
                )
                validar_integrantes(ids, clase=clase)
                clase.save(captura_manual_sala=True)
                guardar_listas_iniciales([clase], ids)
                respuesta = {'guardado': True, 'clase_id': clase.pk, 'clase': _datos_clase_sala(clase, timezone.localtime())}
                recibo.session_data = request.session.encode({
                    'preparacion_manual': True, 'huella': huella, 'resultado': respuesta,
                })
                recibo.save(update_fields=['session_data'])
        return JsonResponse(respuesta)
    except (ValidationError, ValueError, TypeError) as error:
        return error_lista(error if isinstance(error, ValidationError) else ValidationError('Los datos enviados no son válidos.'))
    except (IntegrityError, OperationalError) as error:
        return error_lista(error)


def _borrador_preparado(request):
    """Recupera la selección enviada cuando el formulario vuelve con errores."""
    try:
        ids = json.loads(request.POST.get('alumnos', 'null'))
        if not isinstance(ids, list) or any(type(pk) is not int for pk in ids):
            return None
        carrera = carrera_preparacion(request)
        grupo = _id_formulario(request.POST, 'grupo')
        personas = {p.pk: p for p in Persona.objects.filter(pk__in=ids).select_related('grupo', 'carrera')}
        return {
            'grupo_id': grupo,
            'grupoOriginal': [datos_alumno(p) for p in alumnos_compatibles(carrera).filter(grupo_id=grupo)],
            'incluidos': [datos_alumno(personas[pk]) for pk in ids if pk in personas],
        }
    except (ValidationError, ValueError, TypeError):
        return None


def _integrantes_preparados(post, clase):
    valor = post.get('alumnos')
    ids = list(alumnos_clase(clase).values_list('pk', flat=True)) if valor is None else json.loads(valor)
    validar_integrantes(ids, clase=clase)
    return ids


def _validar_cambio_academico(clase):
    anterior = Clase.objects.get(pk=clase.pk)
    if sesion_finalizada(anterior):
        raise ValidationError('La sesión finalizada y su lista se conservan.')
    campos = ('materia_id', 'grupo_id', 'docente_id', 'fecha', 'hora_inicio', 'hora_fin')
    if alumnos_protegidos(anterior) and any(getattr(anterior, campo) != getattr(clase, campo) for campo in campos):
        raise ValidationError('No puedes cambiar datos académicos u horarios de una sesión con entradas o asistencias.')




def buscar_salida_view(request):
    if request.method != 'GET':
        return JsonResponse({'encontrado': False, 'error': 'Método no permitido.'}, status=405)
    cuenta = request.GET.get('cuenta', '').strip()
    folio = request.GET.get('folio', '').strip()
    filtros = Registro.objects.filter(
        modulo='Sala_Computo',
        fecha=timezone.localdate(),
        hora_salida__isnull=True,
    )
    if folio:
        try:
            if folio[:2].lower() == 'r-':
                folio = folio[2:]
            filtros = filtros.filter(pk=int(folio))
        except ValueError:
            return JsonResponse({'encontrado': False, 'error': 'Ingresa un folio válido, por ejemplo R-123.'}, status=400)
    elif cuenta:
        if not _es_numero_cuenta(cuenta):
            return JsonResponse({
                'encontrado': False,
                'error': 'El número de cuenta debe contener únicamente números.',
            }, status=400)
        filtros = filtros.filter(persona__matricula=cuenta)
    else:
        return JsonResponse({'encontrado': False, 'error': 'Ingresa tu número de cuenta o folio de entrada.'}, status=400)

    registros = list(
        filtros.select_related('persona', 'externo', 'equipo').order_by('-fecha', '-hora_entrada')[:2]
    )
    if not registros:
        return JsonResponse({'encontrado': False, 'error': 'No se encontró una entrada activa para esos datos.'}, status=404)
    if len(registros) > 1:
        return JsonResponse({'encontrado': False, 'error': 'Hay más de una entrada activa; solicita apoyo al encargado.'}, status=409)
    registro = registros[0]
    return JsonResponse({
        'encontrado': True,
        'registro_id': registro.pk,
        'nombre': (
            f'{registro.persona.nombre} {registro.persona.apellidos}'.strip()
            if registro.persona_id else
            f'{registro.externo.nombre} {registro.externo.apellidos}'.strip()
        ),
        'cuenta': registro.persona.matricula or '' if registro.persona_id else '',
        'entrada': registro.hora_entrada.strftime('%H:%M'),
        'tipo': registro.tipo_registro or 'Sin tipo',
        'equipo': registro.equipo.no_equipo if registro.equipo else 'Sin equipo',
    })


def registrar_salida_view(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)
    try:
        registro_id = _id_formulario(request.POST, 'registro_id')
        with transaction.atomic():
            registros = Registro.objects.filter(
                pk=registro_id, modulo='Sala_Computo',
                fecha=timezone.localdate(), hora_salida__isnull=True,
            )
            entrada = registros.values('equipo_id').first()
            if entrada is None:
                return JsonResponse({'error': 'La entrada ya fue cerrada o no existe.'}, status=404)
            equipo_id = entrada['equipo_id']
            # El cierre automático también bloquea el equipo antes del registro.
            if equipo_id is not None:
                Equipo.objects.select_for_update().filter(pk=equipo_id).first()
            registro = registros.select_for_update().first()
            if registro is None:
                return JsonResponse({'error': 'La entrada ya fue cerrada o no existe.'}, status=404)
            if registro.equipo_id != equipo_id:
                return JsonResponse({'error': 'El equipo del registro cambió. Vuelve a buscar la entrada.'}, status=409)
            registro.hora_salida = timezone.localtime().time()
            registro.save()
    except ValidationError as error:
        return JsonResponse({'error': '; '.join(error.messages)}, status=400)
    return JsonResponse({'guardado': True, 'hora_salida': registro.hora_salida.strftime('%H:%M')})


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
    tipo = request.GET.get('tipo', '').strip()
    try:
        inicio = datetime.fromisoformat(fecha_desde).date()
        fin = datetime.fromisoformat(fecha_hasta).date()
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Selecciona un rango de fechas válido.'}, status=400)
    if inicio > fin:
        return JsonResponse({'error': 'La fecha inicial debe ser anterior o igual a la fecha final.'}, status=400)

    registros = Registro.objects.filter(
        modulo='Sala_Computo',
        equipo_id=equipo_id,
        fecha__range=(inicio, fin),
    ).select_related('persona', 'externo').order_by('fecha', 'hora_entrada', 'pk')
    if tipo:
        registros = registros.filter(tipo_registro=tipo.title())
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


def registrar_incidencia_view(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)
    try:
        equipo_id = _id_formulario(request.POST, 'equipo_id')
        equipo = Equipo.objects.filter(pk=equipo_id, lugar='Sala').first()
        if equipo is None:
            return JsonResponse({'error': 'No se encontró el equipo afectado en la Sala de Cómputo.'}, status=404)
        # La pantalla actual solo captura equipo y descripción. Los datos del
        # objeto no capturados permanecen NULL; no se deducen del uso anterior.
        falla = BitacoraFalla(
            equipo=equipo,
            usuario_sistema=request.user if request.user.is_authenticated else None,
            descripcion_falla=request.POST.get('descripcion', '').strip(),
        )
        falla.save()
    except ValidationError as error:
        return JsonResponse({'error': '; '.join(error.messages)}, status=400)
    return JsonResponse({'guardado': True, 'incidencia_id': falla.pk})


def historial_incidencias_sala_view(request):
    if request.method not in ('GET', 'POST'):
        return JsonResponse({'error': 'Método no permitido.'}, status=405)
    if not puede_operar_sala(request.user):
        return JsonResponse({'error': 'Inicia sesión con una cuenta autorizada de Sala de Cómputo.'}, status=403)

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
                hoja['B3'] = 'Historial de fallas'
                # La descripción ocupa D:E; son cuatro campos, no cinco.
                hoja.merge_cells('D4:E4')
                for columna, titulo in enumerate((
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
        response['Content-Disposition'] = 'attachment; filename="incidencias-sala.xlsx"'
        return response

    fallas = BitacoraFalla.objects.filter(equipo__lugar='Sala').select_related(
        'equipo', 'usuario_sistema',
    ).order_by('-fecha_reporte', '-pk')

    def datos(falla):
        return (
            timezone.localtime(falla.fecha_reporte).strftime('%d/%m/%Y %H:%M'),
            falla.equipo.no_equipo,
            falla.descripcion_falla,
            falla.usuario_sistema.get_username() if falla.usuario_sistema_id else '—',
        )

    pagina = Paginator(fallas, 25).get_page(request.GET.get('pagina', 1))
    return JsonResponse({
        'incidencias': [datos(falla) for falla in pagina],
        'edicion': [
            {
                'id': falla.pk,
                'url': reverse('editar_incidencia_sala', kwargs={'falla_id': falla.pk}),
            }
            for falla in pagina
        ],
        'pagina': pagina.number,
        'paginas': pagina.paginator.num_pages,
    })


@require_POST
def editar_incidencia_sala_view(request, falla_id):
    if not puede_operar_sala(request.user):
        return JsonResponse({'error': 'Inicia sesión con una cuenta autorizada de Sala de Cómputo.'}, status=403)
    try:
        datos = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'error': 'No se pudieron leer los cambios enviados.'}, status=400)
    descripcion = datos.get('descripcion') if isinstance(datos, dict) else None
    if not isinstance(descripcion, str) or not descripcion.strip():
        return JsonResponse({'error': 'Escribe la descripción de la falla.'}, status=400)
    descripcion = descripcion.strip()

    try:
        with transaction.atomic():
            falla = BitacoraFalla.objects.select_for_update().filter(
                pk=falla_id, equipo__lugar='Sala',
            ).first()
            if falla is None:
                return JsonResponse({'error': 'No se encontró el reporte en la Sala de Cómputo.'}, status=404)
            if falla.descripcion_falla != descripcion:
                falla.descripcion_falla = descripcion
                falla._history_user = request.user
                falla._change_reason = 'Edición de la descripción desde Sala de Cómputo.'
                falla.save(update_fields=['descripcion_falla'])
    except ValidationError as error:
        return JsonResponse({'error': '; '.join(error.messages)}, status=400)
    return JsonResponse({'guardado': True, 'incidencia_id': falla.pk, 'descripcion': falla.descripcion_falla})


def buscar_ponente_sala_view(request):
    if request.method != 'GET':
        return JsonResponse({'encontrado': False, 'error': 'Método no permitido.'}, status=405)

    cuenta = request.GET.get('cuenta', '').strip()
    if not cuenta:
        return JsonResponse({'encontrado': False, 'error': 'Ingresa el número de cuenta del ponente.'}, status=400)
    if not _es_numero_cuenta(cuenta):
        return JsonResponse({
            'encontrado': False,
            'error': 'El número de cuenta debe contener únicamente números.',
        }, status=400)

    persona = Persona.objects.con_perfiles('Administrativo', 'Docente').filter(
        matricula=cuenta,
    ).first()
    if persona is None:
        return JsonResponse({
            'encontrado': False,
            'error': 'No se encontró un administrativo o docente con ese número de cuenta.',
        }, status=404)

    return JsonResponse({
        'encontrado': True,
        'persona_id': persona.pk,
        'nombre': f'{persona.nombre} {persona.apellidos}'.strip(),
    })

@login_required
@user_passes_test(es_admin_general, login_url='homePage')
def auditoria_reportes_view(request):
    # Lógica para la vista de auditoría y reportes
    return render(request, 'inicio/auditoria_reportes.html')
# ==================================================
# MÓDULO AUTOACCESO
# ==================================================

@login_required
def autoacceso_view(request):

    if not (
        request.user.is_superuser
        or request.user.mod_auto_acceso
    ):
        messages.error(
            request,
            "No tienes permisos para acceder al módulo AutoAcceso."
        )
        return redirect('homePage')

    if request.method == 'POST':
        datos_formulario = request.POST.copy()
        motivo_ui = datos_formulario.get('motivo_uso', '')
        datos_formulario['motivo_uso'] = {
            'visita': 'Visita',
            'conversacion': 'Conversacion',
        }.get(motivo_ui, motivo_ui)
        form = AutoAccesoForm(datos_formulario)

        if not form.is_valid():
            errores = [
                str(error)
                for errores_campo in form.errors.values()
                for error in errores_campo
            ]
            return JsonResponse({'error': ' '.join(errores)}, status=400)

        necesita_equipo = request.POST.get('aaNecesitaEquipo')
        if necesita_equipo not in ('si', 'no'):
            return JsonResponse(
                {'error': 'Indica si necesitas equipo de cómputo.'},
                status=400,
            )

        equipo_id = request.POST.get('numero_equipo', '').strip()
        if necesita_equipo == 'si' and not equipo_id.isdecimal():
            return JsonResponse(
                {'error': 'Selecciona un equipo disponible.'},
                status=400,
            )

        equipo = None
        try:
            with transaction.atomic():
                if necesita_equipo == 'si':
                    equipo = _equipos_disponibles('Auto Acceso').select_for_update().filter(
                        pk=equipo_id,
                    ).first()
                    if equipo is None:
                        return JsonResponse(
                            {'error': 'El equipo seleccionado ya no está disponible.'},
                            status=409,
                        )

                ahora = timezone.localtime()
                registro = Registro(
                    modulo='Auto_Acceso',
                    motivo_uso=form.cleaned_data['motivo_uso'],
                    fecha=ahora.date(),
                    hora_entrada=ahora.time(),
                    persona=form.cleaned_data['alumno'],
                    equipo=equipo,
                    observaciones=request.POST.get(
                        'descripcion_actividad',
                        '',
                    ).strip(),
                    registrado_por=request.user,
                )
                registro.save()
        except ValidationError as error:
            return JsonResponse(
                {'error': ' '.join(error.messages)},
                status=409 if equipo is not None else 400,
            )

        return JsonResponse(
            {'message': 'La entrada de Auto Acceso se registró correctamente.'},
            status=201,
        )

    equipos_autoacceso = Equipo.objects.filter(lugar='Auto Acceso')
    equipos_disponibles = _ordenar_equipos_por_numero(
        _equipos_disponibles('Auto Acceso')
    )
    equipos_total = equipos_autoacceso.count()
    equipos_ocupados = _contar_equipos_ocupados(equipos_autoacceso)

    return render(
        request,
        'inicio/AutoAcceso/autoacceso.html',
        {
            'equipos_autoacceso': equipos_disponibles,
            'carreras': Carrera.objects.order_by('nombre_carrera'),
            'materias': Materia.objects.select_related('carrera').order_by('nombre_materia'),
            'grupos': Grupo.objects.order_by(
                'carrera_id', 'nombre_grupo', 'semestre', 'turno',
            ),
            'equipos_total': equipos_total,
            'equipos_ocupados': equipos_ocupados,
            'equipos_disponibles': len(equipos_disponibles),
            'equipos_ocupados_porcentaje': (
                round(equipos_ocupados * 100 / equipos_total)
                if equipos_total else 0
            ),
        },
    )


@login_required
@user_passes_test(puede_acceder_auto_acceso, login_url='homePage')
def materias_autoacceso_carrera_view(request):
    if request.method != 'GET':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    carrera_id = request.GET.get('carrera', '').strip()
    if not carrera_id.isdecimal():
        return JsonResponse({'error': 'Selecciona una carrera válida.'}, status=400)

    carrera = Carrera.objects.filter(pk=carrera_id).first()
    if carrera is None:
        return JsonResponse({'error': 'No se encontró la carrera seleccionada.'}, status=404)

    return JsonResponse({
        'materias': [
            {'id': materia.pk, 'nombre': materia.nombre_materia}
            for materia in Materia.objects.filter(carrera=carrera).order_by(
                'nombre_materia',
            )
        ],
    })


@login_required
@user_passes_test(puede_acceder_auto_acceso, login_url='homePage')
def alumnos_autoacceso_grupo_view(request):
    if request.method != 'GET':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    carrera_id = request.GET.get('carrera', '').strip()
    materia_id = request.GET.get('materia', '').strip()
    grupo_texto = request.GET.get('grupo', '').strip()
    if not carrera_id.isdecimal() or not materia_id.isdecimal() or not grupo_texto:
        return JsonResponse({
            'error': 'Selecciona carrera y materia e indica el grupo.',
        }, status=400)

    carrera = Carrera.objects.filter(pk=carrera_id).first()
    materia = Materia.objects.filter(pk=materia_id, carrera_id=carrera_id).first()
    if carrera is None or materia is None:
        return JsonResponse({
            'error': 'La materia seleccionada no corresponde a la carrera.',
        }, status=400)

    grupos = list(Grupo.objects.filter(carrera=carrera))
    grupos_coincidentes = [
        grupo for grupo in grupos
        if grupo.nombre_grupo.casefold() == grupo_texto.casefold()
        or str(grupo).casefold() == grupo_texto.casefold()
    ]
    if not grupos_coincidentes:
        return JsonResponse({'error': 'No se encontró el grupo en esa carrera.'}, status=404)
    if len(grupos_coincidentes) > 1:
        return JsonResponse({
            'error': 'Hay varios grupos con ese nombre. Especifica semestre y turno.',
        }, status=409)

    grupo = grupos_coincidentes[0]
    alumnos = Persona.objects.con_perfiles('Alumno').filter(
        grupo=grupo,
    ).select_related('carrera', 'grupo').order_by(
        'apellidos', 'nombre',
    ).distinct()
    return JsonResponse({
        'alumnos': [
            {
                'id': alumno.pk,
                'matricula': alumno.matricula or '',
                'nombre': f'{alumno.nombre} {alumno.apellidos}'.strip(),
                'carrera': alumno.carrera.nombre_carrera if alumno.carrera_id else '',
                'grupo': str(grupo),
            }
            for alumno in alumnos
        ],
        'grupo': str(grupo),
        'carrera': carrera.nombre_carrera,
        'materia': materia.nombre_materia,
    })


# ==================================================
# MÓDULO IMPLEMENTOS_TECNOLOGICOS
# ==================================================

@login_required
def implementos_tecnologicos_view(request):
    if not (request.user.is_superuser or request.user.mod_tecnologicos):
        messages.error(request, 'No tienes permisos para acceder a Implementos Tecnológicos.')
        return redirect('homePage')

    busqueda = request.GET.get('q', '').strip()
    implementos = ImplementoTecnologico.objects.order_by('tipo_implemento', 'codigo_interno')
    if busqueda:
        implementos = implementos.filter(
            Q(codigo_interno__icontains=busqueda) | Q(tipo_implemento__icontains=busqueda)
            | Q(marca__icontains=busqueda) | Q(serie__icontains=busqueda)
        )

    return render(request, 'inicio/ImplementosTecnologicos/inventario.html', {
        'pagina': Paginator(implementos, 25).get_page(request.GET.get('page')),
        'busqueda': busqueda,
    })

