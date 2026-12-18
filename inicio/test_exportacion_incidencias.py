"""La exportación se comprueba en memoria, sin consultar la base de datos."""

import json
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.test import RequestFactory, SimpleTestCase
from openpyxl import load_workbook

from .models import UsuarioSistema
from .views import historial_incidencias_sala_view


class ExportacionIncidenciasTests(SimpleTestCase):
    def exportar(self, filas):
        request = RequestFactory().post(
            '/sala-computo/historial-incidencias/',
            data=json.dumps({'filas': filas}), content_type='application/json',
        )
        request.user = UsuarioSistema(username='operador_prueba', is_superuser=True)
        return historial_incidencias_sala_view(request)

    def test_exporta_cuatro_campos_con_descripcion_amplia_sin_modificar_la_plantilla(self):
        plantilla = Path(settings.BASE_DIR) / 'inicio/plantillas/plantilla_incidencias.xlsx'
        original = plantilla.read_bytes()
        filas = [
            ['17/12/2026 11:23', '001', '000480479', '=1+1'],
            ['17/12/2026 11:24', '002', '000480480', 'Teclado sin respuesta'],
        ]
        response = self.exportar(filas)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        libro = load_workbook(BytesIO(response.content))
        try:
            hoja = libro['Hoja1']
            self.assertEqual(list(hoja.iter_rows(min_row=5, max_row=6, max_col=4, values_only=True)), [tuple(fila) for fila in filas])
            self.assertEqual([hoja.cell(4, columna).value for columna in range(1, 5)], [
                'Fecha y hora', 'Equipo afectado', 'Bien patrimonial', 'Descripción de la falla',
            ])
            for rango in ('D4:E4', 'D5:E5', 'D6:E6'):
                self.assertIn(rango, hoja.merged_cells)
            self.assertIsNone(hoja['E4'].value)
            self.assertIsNone(hoja['E5'].value)
            self.assertEqual(hoja['D5'].data_type, 's')
            self.assertTrue(hoja['D5'].alignment.wrap_text)
            self.assertIn('B1:D1', hoja.merged_cells)
            self.assertIn('A1:A3', hoja.merged_cells)
        finally:
            libro.close()
        self.assertEqual(plantilla.read_bytes(), original)

    def test_conserva_combinaciones_y_las_extiende_a_nuevas_filas(self):
        def cargar_con_combinaciones(*args, **kwargs):
            libro = load_workbook(*args, **kwargs)
            libro['Hoja1'].merge_cells('D5:E5')
            if 'D6:E6' in libro['Hoja1'].merged_cells:
                libro['Hoja1'].unmerge_cells('D6:E6')
            return libro

        filas = [
            ['17/12/2026 11:23', '1', '480479', 'Falla de prueba'],
            ['17/12/2026 11:24', '2', '480480', 'Segunda falla'],
        ]
        with patch('inicio.views.load_workbook', side_effect=cargar_con_combinaciones):
            response = self.exportar(filas)
        self.assertEqual(response.status_code, 200)
        libro = load_workbook(BytesIO(response.content))
        try:
            self.assertEqual(libro['Hoja1']['D5'].value, 'Falla de prueba')
            self.assertIsNone(libro['Hoja1']['E5'].value)
            self.assertIn('D5:E5', libro['Hoja1'].merged_cells)
            self.assertIn('D6:E6', libro['Hoja1'].merged_cells)
            self.assertEqual(libro['Hoja1']['D6'].value, 'Segunda falla')
        finally:
            libro.close()

    def test_rechaza_una_fila_con_columnas_incompletas(self):
        response = self.exportar([['fecha', 'equipo', 'descripcion']])
        self.assertEqual(response.status_code, 400)

    def test_rechaza_la_quinta_columna_retirada(self):
        response = self.exportar([['fecha', 'equipo', 'bien', 'descripcion', 'momento']])
        self.assertEqual(response.status_code, 400)

    def test_exportacion_requiere_una_cuenta_autorizada(self):
        request = RequestFactory().post(
            '/sala-computo/historial-incidencias/',
            data=json.dumps({'filas': []}), content_type='application/json',
        )
        request.user = UsuarioSistema(username='lector', rol='visualizador')
        self.assertEqual(historial_incidencias_sala_view(request).status_code, 403)
