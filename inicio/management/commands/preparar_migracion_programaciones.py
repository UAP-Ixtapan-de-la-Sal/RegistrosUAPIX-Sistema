"""Preserve legacy integer programaciones before applying migration 0013."""

from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, connections
from django.db.migrations.recorder import MigrationRecorder


TABLA = 'inicio_programacionclase'
TABLA_LEGADA = 'inicio_programacionclase_legacy'
TABLA_CLASE = 'inicio_clase'
COLUMNA = 'programacion_id'
COLUMNA_LEGADA = 'programacion_legacy_id'
INDICE = 'inicio_programacion_fecha_unica'
INDICE_LEGADO = 'inicio_programacion_legacy_fecha_unica'
FK_LEGADA = 'inicio_clase_prog_legacy_fk'
MIGRACION_OBJETIVO = ('inicio', '0013_programacionclase_and_more')


class Command(BaseCommand):
    help = 'Resguarda la programación entera existente antes de migrar al identificador UUID.'
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument(
            '--apply', action='store_true',
            help='Aplica la preparación después de validar el esquema y los vínculos.',
        )

    def handle(self, *args, **options):
        self.alias = DEFAULT_DB_ALIAS
        self.connection = connections[self.alias]
        self.validar_base()
        if MIGRACION_OBJETIVO in MigrationRecorder(self.connection).applied_migrations():
            raise CommandError('0013 ya está aplicada; esta preparación debe ejecutarse antes de ella.')

        estado = self.inspeccionar()
        if estado['modo'] == 'sin_legacy':
            self.stdout.write('No existe esquema de programación antiguo; no se requiere preparación.')
            return
        self.mostrar_resumen(estado)

        if not options['apply']:
            self.stdout.write(self.style.WARNING(
                'Simulación: no se modificó la base. Revisa los conteos y vuelve a ejecutar con --apply.'
            ))
            return

        self.preparar(estado)
        final = self.inspeccionar()
        if final['modo'] != 'preparada':
            raise CommandError('La verificación posterior no detectó el esquema heredado resguardado.')
        if final['programaciones'] != estado['programaciones'] or final['sesiones'] != estado['sesiones']:
            raise CommandError('Cambió el número de programaciones o sesiones durante la preparación.')
        self.stdout.write(self.style.SUCCESS(
            'Esquema antiguo resguardado sin borrar filas. Ahora puedes ejecutar manage.py migrate.'
        ))

    def validar_base(self):
        config = self.connection.settings_dict
        if config['ENGINE'] != 'django.db.backends.mysql' or str(config.get('NAME')) != 'sistema_universidad':
            raise CommandError('Bloqueado: esta preparación solo opera en MariaDB sistema_universidad.')
        if config.get('HOST') not in ('', 'localhost', '127.0.0.1', '::1'):
            raise CommandError('Bloqueado: el servidor de base de datos no es local.')

    def tablas(self):
        with self.connection.cursor() as cursor:
            return set(self.connection.introspection.table_names(cursor))

    def columnas(self, tabla):
        with self.connection.cursor() as cursor:
            return {
                columna.name for columna in self.connection.introspection.get_table_description(cursor, tabla)
            }

    def indice_nombres(self):
        with self.connection.cursor() as cursor:
            cursor.execute(
                'SELECT INDEX_NAME, NON_UNIQUE, COLUMN_NAME, SEQ_IN_INDEX '
                'FROM information_schema.STATISTICS '
                'WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s '
                'ORDER BY INDEX_NAME, SEQ_IN_INDEX', [TABLA_CLASE],
            )
            filas = cursor.fetchall()
        indices = {}
        for nombre, no_unico, columna, _ in filas:
            if nombre not in indices:
                indices[nombre] = {'unico': not bool(no_unico), 'columnas': []}
            indices[nombre]['columnas'].append(columna)
        return {
            nombre: (datos['unico'], tuple(datos['columnas']))
            for nombre, datos in indices.items()
        }

    def claves(self):
        with self.connection.cursor() as cursor:
            cursor.execute(
                'SELECT CONSTRAINT_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME '
                'FROM information_schema.KEY_COLUMN_USAGE '
                'WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s '
                'AND COLUMN_NAME IN (%s, %s) AND REFERENCED_TABLE_NAME IS NOT NULL',
                [TABLA_CLASE, COLUMNA, COLUMNA_LEGADA],
            )
            return cursor.fetchall()

    def contar(self, tabla, where='', params=()):
        q = self.connection.ops.quote_name
        sql = f'SELECT COUNT(*) FROM {q(tabla)}' + (f' WHERE {where}' if where else '')
        with self.connection.cursor() as cursor:
            cursor.execute(sql, params)
            return cursor.fetchone()[0]

    def inspeccionar(self):
        tablas = self.tablas()
        clase_existe = TABLA_CLASE in tablas
        original = TABLA in tablas
        legada = TABLA_LEGADA in tablas
        if not clase_existe:
            raise CommandError(f'Falta la tabla esperada {TABLA_CLASE}.')

        columnas_clase = self.columnas(TABLA_CLASE)
        if not original and not legada and COLUMNA not in columnas_clase and COLUMNA_LEGADA not in columnas_clase:
            return {'modo': 'sin_legacy', 'programaciones': 0, 'sesiones': 0}
        if original and legada:
            raise CommandError(f'Existen simultáneamente {TABLA} y {TABLA_LEGADA}; requiere revisión manual.')

        tabla_programacion = TABLA if original else TABLA_LEGADA if legada else None
        columna_clase = COLUMNA if COLUMNA in columnas_clase else COLUMNA_LEGADA if COLUMNA_LEGADA in columnas_clase else None
        if not tabla_programacion or not columna_clase:
            raise CommandError('El esquema de programación está incompleto o no coincide con un estado conocido.')

        columnas_programacion = self.columnas(tabla_programacion)
        if columnas_programacion != {'id', 'creada_en'}:
            raise CommandError(
                f'{tabla_programacion} tiene columnas no contempladas: {sorted(columnas_programacion)}.'
            )
        if 'id_clase' not in columnas_clase or 'fecha' not in columnas_clase:
            raise CommandError('La tabla de clases no coincide con el esquema esperado.')

        q = self.connection.ops.quote_name
        with self.connection.cursor() as cursor:
            cursor.execute(
                f'SELECT COUNT(*), COUNT(DISTINCT {q("id")}) FROM {q(tabla_programacion)}'
            )
            programaciones, distintas = cursor.fetchone()
            if programaciones != distintas:
                raise CommandError('La tabla antigua contiene identificadores duplicados.')
            cursor.execute(
                f'SELECT COUNT(*), COUNT(DISTINCT {q(columna_clase)}) FROM {q(TABLA_CLASE)} '
                f'WHERE {q(columna_clase)} IS NOT NULL'
            )
            sesiones, series_usadas = cursor.fetchone()
            cursor.execute(
                f'SELECT COUNT(*) FROM {q(TABLA_CLASE)} c LEFT JOIN {q(tabla_programacion)} p '
                f'ON c.{q(columna_clase)} = p.{q("id")} '
                f'WHERE c.{q(columna_clase)} IS NOT NULL AND p.{q("id")} IS NULL'
            )
            huerfanas = cursor.fetchone()[0]
            cursor.execute(
                'SELECT ENGINE FROM information_schema.TABLES '
                'WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s', [tabla_programacion],
            )
            motor = cursor.fetchone()
        if huerfanas:
            raise CommandError(f'Hay {huerfanas} sesiones sin programación de origen; no se modificó nada.')
        if motor is None or motor[0] != 'InnoDB':
            raise CommandError('La tabla de programación debe usar InnoDB para conservar su integridad.')

        indices = self.indice_nombres()
        claves = self.claves()
        indice_original = indices.get(INDICE)
        indice_legacy = indices.get(INDICE_LEGADO)
        if indice_original and indice_legacy:
            raise CommandError('Existen los dos índices de programación; requiere revisión manual.')
        indice_actual = indice_original or indice_legacy
        if not indice_actual:
            raise CommandError('Falta el índice único esperado de programación y fecha.')
        columnas_indice = (columna_clase, 'fecha')
        if indice_actual != (True, columnas_indice):
            raise CommandError('El índice de programación no coincide con sus columnas y unicidad esperadas.')

        claves_relevantes = [fila for fila in claves if fila[1] in (COLUMNA, COLUMNA_LEGADA)]
        for nombre, columna, tabla_ref, columna_ref in claves_relevantes:
            if tabla_ref not in (TABLA, TABLA_LEGADA) or columna_ref != 'id':
                raise CommandError(f'La clave foránea {nombre} no coincide con la relación heredada esperada.')
        if any(nombre == FK_LEGADA for nombre, *_ in claves) and not any(
            nombre == FK_LEGADA and columna == COLUMNA_LEGADA
            and tabla_ref == TABLA_LEGADA and columna_ref == 'id'
            for nombre, columna, tabla_ref, columna_ref in claves
        ):
            raise CommandError(f'La clave {FK_LEGADA} existe con una relación inesperada.')

        tiene_fk_original = any(
            columna == COLUMNA and tabla_ref == TABLA and columna_ref == 'id'
            for _, columna, tabla_ref, columna_ref in claves_relevantes
        )
        tiene_fk_legacy = any(
            columna == COLUMNA_LEGADA and tabla_ref == TABLA_LEGADA and columna_ref == 'id'
            for _, columna, tabla_ref, columna_ref in claves_relevantes
        )
        if len(claves_relevantes) > 1:
            raise CommandError('Hay varias claves foráneas sobre la relación heredada; requiere revisión manual.')
        preparado = (
            legada and columna_clase == COLUMNA_LEGADA
            and INDICE_LEGADO in indices and tiene_fk_legacy
        )

        return {
            'modo': 'preparada' if preparado else 'legacy',
            'programaciones': programaciones,
            'sesiones': sesiones,
            'series_usadas': series_usadas,
            'tabla': tabla_programacion,
            'columna': columna_clase,
            'indices': indices,
            'claves': claves,
            'tiene_fk_original': tiene_fk_original,
            'tiene_fk_legacy': tiene_fk_legacy,
        }

    def mostrar_resumen(self, estado):
        self.stdout.write(f'Base: {self.connection.settings_dict["NAME"]}')
        self.stdout.write(f'Programaciones heredadas: {estado["programaciones"]}')
        self.stdout.write(f'Sesiones vinculadas explícitamente: {estado["sesiones"]}')
        self.stdout.write(f'Series referenciadas: {estado.get("series_usadas", 0)}')
        if estado['modo'] == 'preparada':
            self.stdout.write('El esquema ya está resguardado; no se alterará de nuevo.')
        else:
            self.stdout.write('Se conservarán la tabla, sus fechas, el índice y el vínculo original.')

    def preparar(self, estado):
        q = self.connection.ops.quote_name
        with self.connection.cursor() as cursor:
            conservar_fk_legacy = (
                estado['tabla'] == TABLA_LEGADA
                and estado['columna'] == COLUMNA_LEGADA
                and estado['tiene_fk_legacy']
            )
            for nombre, columna, tabla_ref, columna_ref in estado['claves']:
                if columna not in (COLUMNA, COLUMNA_LEGADA):
                    continue
                if conservar_fk_legacy and (
                    columna == COLUMNA_LEGADA
                    and tabla_ref == TABLA_LEGADA and columna_ref == 'id'
                ):
                    continue
                cursor.execute(
                    f'ALTER TABLE {q(TABLA_CLASE)} DROP FOREIGN KEY {q(nombre)}'
                )

            if estado['columna'] == COLUMNA:
                acciones = [
                    f'CHANGE COLUMN {q(COLUMNA)} {q(COLUMNA_LEGADA)} BIGINT(20) NULL'
                ]
                if INDICE in estado['indices']:
                    acciones.append(
                        f'RENAME INDEX {q(INDICE)} TO {q(INDICE_LEGADO)}'
                    )
                cursor.execute(f'ALTER TABLE {q(TABLA_CLASE)} ' + ', '.join(acciones))
            elif INDICE in estado['indices']:
                cursor.execute(
                    f'ALTER TABLE {q(TABLA_CLASE)} '
                    f'RENAME INDEX {q(INDICE)} TO {q(INDICE_LEGADO)}'
                )

            if estado['tabla'] == TABLA:
                cursor.execute(f'RENAME TABLE {q(TABLA)} TO {q(TABLA_LEGADA)}')

            if not conservar_fk_legacy:
                cursor.execute(
                    f'ALTER TABLE {q(TABLA_CLASE)} ADD CONSTRAINT {q(FK_LEGADA)} '
                    f'FOREIGN KEY ({q(COLUMNA_LEGADA)}) '
                    f'REFERENCES {q(TABLA_LEGADA)} ({q("id")})'
                )
