from django.urls import path
from django.views.generic import RedirectView
from . import views, views_listas, bitacora_autoacceso

urlpatterns = [
    # Redirige el favicon directamente a la ruta estática compilada
    path('favicon.ico', RedirectView.as_view(url='/static/inicio/images/icono-pag.png')),

    path('', views.login_view, name='login'),
    path('homePage/', views.homePage, name='homePage'),
    path('auto-acceso/', views.auto_acceso_view, name='auto_acceso'),
    path('auto-acceso/buscar-alumno/', views.buscar_alumno_auto_acceso_view, name='buscar_alumno_auto_acceso'),

    # Ruta para la vista de auditoría y reportes
    path('auditoria-reportes/', views.auditoria_reportes_view, name='auditoria_reportes'),
    path('exportar-auditoria/', views.exportar_auditoria_excel, name='exportar_auditoria'),

    
    #===============================
    # SALA DE COMPUTO
    #===============================
    path('sala_computo/', views.sala_computo_view, name='sala_computo'),
    path('sala-computo/exportar-historial/', views.exportar_historial_sala_excel, name='exportar_historial_sala'),
    path('sala-computo/registros/confirmar-salida/', views.confirmar_salida_registros_view, name='confirmar_salida_registros'),
    path('sala-computo/agenda/', views.agenda_programada_sala_view, name='agenda_programada_sala'),
    path('sala-computo/disponibilidad-horario/', views.disponibilidad_horario_sala_view, name='disponibilidad_horario_sala'),
    path('sala-computo/listas/autorizar/', views_listas.autorizar_lista_view, name='autorizar_lista_clase'),
    path('sala-computo/listas/buscar/', views_listas.buscar_alumnos_view, name='buscar_alumnos_lista_clase'),
    path('sala-computo/listas/clase/<int:clase_id>/', views_listas.lista_alumnos_view, name='lista_alumnos_clase'),
    path('sala-computo/listas/clase/<int:clase_id>/datos/', views_listas.lista_datos_view, name='lista_alumnos_clase_datos'),
    path('sala-computo/listas/clase/<int:clase_id>/autorizar/', views_listas.autorizar_lista_view, name='autorizar_lista_clase_sesion'),
    path('sala-computo/listas/clase/<int:clase_id>/guardar/', views_listas.guardar_lista_view, name='guardar_lista_clase'),
    path('sala-computo/agenda/clase/<int:clase_id>/editar/', views.editar_clase_agendada_view, name='editar_clase_agendada'),
    path('sala-computo/agenda/clase/<int:clase_id>/eliminar/', views.eliminar_clase_agendada_view, name='eliminar_clase_agendada'),
    path('sala-computo/agenda/clase/serie/editar/', views.editar_serie_clase_agendada_view, name='editar_serie_clase_agendada'),
    path('sala-computo/agenda/clase/serie/eliminar/', views.eliminar_serie_clase_agendada_view, name='eliminar_serie_clase_agendada'),
    path('sala-computo/agenda/evento/<int:evento_id>/editar/', views.editar_evento_agendado_view, name='editar_evento_agendado'),
    path('sala-computo/agenda/evento/<int:evento_id>/eliminar/', views.eliminar_evento_agendado_view, name='eliminar_evento_agendado'),
    path('sala-computo/buscar-docente/', views.buscar_docente_sala_view, name='buscar_docente_sala'),
    path('sala-computo/catalogos-clase/', views.catalogos_clase_docente_view, name='catalogos_clase_docente'),
    path('sala-computo/buscar-ponente/', views.buscar_ponente_sala_view, name='buscar_ponente_sala'),
    path('sala-computo/clases-registro/', views.clases_registro_view, name='clases_registro'),
    path('sala-computo/buscar-clases-registro/', views.buscar_clases_registro_view, name='buscar_clases_registro'),
    path('sala-computo/alumnos-clase/', views.alumnos_clase_registro_view, name='alumnos_clase_registro'),
    path('sala-computo/alumnos-clase-manual/', views.alumnos_clase_manual_sala_view, name='alumnos_clase_manual_sala'),
    path('sala-computo/alumnos-grupo-agenda/', views.alumnos_grupo_agenda_view, name='alumnos_grupo_agenda'),
    path('sala-computo/eventos-registro/', views.eventos_registro_view, name='eventos_registro'),
    path('sala-computo/buscar-alumno/', views.alumnos_busqueda_view, name='buscar_alumno_sala'),
    path('sala-computo/equipos-disponibles/', views.equipos_sala_view, name='equipos_sala'),
    path('sala-computo/registrar-entrada/', views.registrar_entrada_view, name='registrar_entrada_sala'),
    path('sala-computo/registrar-asistencia/', views.registrar_asistencia_view, name='registrar_asistencia_sala'),
    path('sala-computo/validar-entrada-clase/', views.validar_entrada_clase_view, name='validar_entrada_clase_sala'),
    path('sala-computo/registrar-clase-manual/', views.registrar_clase_manual_view, name='registrar_clase_manual_sala'),
    path('sala-computo/buscar-salida/', views.buscar_salida_view, name='buscar_salida_sala'),
    path('sala-computo/registrar-salida/', views.registrar_salida_view, name='registrar_salida_sala'),
    path('sala-computo/historial-equipo/', views.historial_equipo_view, name='historial_equipo_sala'),
    path('sala-computo/registrar-incidencia/', views.registrar_incidencia_view, name='registrar_incidencia_sala'),
    path('sala-computo/historial-incidencias/', views.historial_incidencias_sala_view, name='historial_incidencias_sala'),
    path('sala-computo/incidencias/<int:falla_id>/editar/', views.editar_incidencia_sala_view, name='editar_incidencia_sala'),

    #Ruta para la vista de agregar usuario y logout
    path('agregar-usuario/', views.agregar_usuario_view, name='agregar_usuario'),
    # Ruta obligatoria para que el botón de cerrar sesión funcione
    path('logout/', views.logout_view, name='logout'),

    # ==================================================
    # MÓDULO AUTOACCESO
    # ==================================================

    path('autoacceso/bitacora/usos/', bitacora_autoacceso.historial_equipo_view, name='historial_equipo_autoacceso'),
    path('autoacceso/bitacora/registrar/', bitacora_autoacceso.registrar_incidencia_view, name='registrar_incidencia_autoacceso'),
    path('autoacceso/bitacora/historial/', bitacora_autoacceso.historial_incidencias_autoacceso_view, name='historial_incidencias_autoacceso'),
    path('autoacceso/bitacora/<int:falla_id>/editar/', bitacora_autoacceso.editar_incidencia_autoacceso_view, name='editar_incidencia_autoacceso'),
    path(
        'autoacceso/',
        views.autoacceso_view,
        name='autoacceso'
    ),
    path(
        'autoacceso/materias-carrera/',
        views.materias_autoacceso_carrera_view,
        name='materias_autoacceso_carrera',
    ),
    path(
        'autoacceso/alumnos-grupo/',
        views.alumnos_autoacceso_grupo_view,
        name='alumnos_autoacceso_grupo',
    ),

   
    # ==================================================
    # MODULO IMPLEMENTOS TECNOLOGICOS
    # ==================================================

    path('implementos_tecnologicos/', views.implementos_tecnologicos_view, name='implementos_tecnologicos'),

   
]
