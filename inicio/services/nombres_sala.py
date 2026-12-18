from unicodedata import category, normalize

from django.core.exceptions import ValidationError


def normalizar_nombre_sala(valor):
    descompuesto = ''.join(
        letra if letra in 'Ññ' else normalize('NFD', letra)
        for letra in normalize('NFC', valor)
    )
    sin_acentos = ''.join(letra for letra in descompuesto if not category(letra).startswith('M'))
    mayusculas = normalize('NFC', sin_acentos.upper())
    return ''.join(' ' if category(letra) == 'Zs' else letra for letra in mayusculas).strip()


def validar_nombre_sala(nombre, etiqueta):
    if not nombre:
        raise ValidationError(f'Captura {etiqueta}.')
    if not all(letra.isalpha() or letra == ' ' for letra in nombre):
        raise ValidationError(f'Usa únicamente letras y espacios en {etiqueta}.')
