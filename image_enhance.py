"""Luz: aclara la imagen ANTES de buscar las manos, solo cuando está oscura.

MediaPipe pierde las manos con poca luz. Prueba con 3 videos reales (tools/lighting_check.py):
con la imagen al 18 % de brillo encontraba la mano en 16 % de los cuadros contra 52 % con
buena luz; aclarando con una curva gamma sube a 28 % (y con 35 % de brillo, de 48 % a 51 %).

Se probaron también CLAHE (contraste local), suavizado y oscurecer imágenes
sobreexpuestas: ninguna mejoró y oscurecer empeoró (37 % → 30 %), así que no se usan.
Con buena luz o con demasiada luz la imagen no se toca; para el contraluz la app avisa
«Hay demasiada luz…» (capture_quality.py).

Solo cambia lo que ve el detector; los avisos de luz al usuario siguen usando la
imagen original. Cuesta < 1 ms por cuadro de 640×480.
"""
import os

import cv2
import numpy as np

ENABLED = os.environ.get('SENA_LIGHT_FIX', '1') != '0'
DARK = 85            # brillo medio (0–255) por debajo del cual se aclara
TARGET = 120         # brillo medio buscado
_LUTS = {}


def _gamma_lut(gamma):
    key = round(gamma, 2)
    if key not in _LUTS:
        _LUTS[key] = np.clip(((np.arange(256) / 255.) ** key) * 255, 0, 255).astype(np.uint8)
    return _LUTS[key]


def measure(image):
    """Brillo medio y contraste (desviación) sobre una versión pequeña en grises."""
    small = cv2.resize(image, (80, 60), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    return float(gray.mean()), float(gray.std())


def enhance(image):
    """(imagen para el detector, 'aclarar' o None si no se tocó)."""
    if not ENABLED or image is None or image.size == 0:
        return image, None
    mean, _ = measure(image)
    if mean >= DARK:
        return image, None
    # gamma tal que el brillo medio quede cerca de TARGET: (m/255)^g = TARGET/255
    gamma = float(np.clip(np.log(TARGET / 255.) / np.log(np.clip(mean, 2, 253) / 255.), .3, 1.))
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    lab[..., 0] = cv2.LUT(lab[..., 0], _gamma_lut(gamma))
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR), 'aclarar'
