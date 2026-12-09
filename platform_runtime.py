"""Límites de CPU del servidor local, sin cambiar modelos ni sus decisiones."""
import os
import sys


def configure_cpu_runtime(environ=None, platform=None, cpu_count=None):
    """Evita que varias bibliotecas compitan por todos los núcleos en Windows.

    Debe llamarse antes de importar NumPy/TensorFlow. Respeta ajustes explícitos.
    """
    environ = os.environ if environ is None else environ
    platform = sys.platform if platform is None else platform
    if platform != 'win32':
        return {}
    workers = str(max(1, min(4, cpu_count or os.cpu_count() or 1)))
    defaults = {'TF_NUM_INTRAOP_THREADS': workers, 'TF_NUM_INTEROP_THREADS': '1',
                'OMP_NUM_THREADS': workers, 'OPENBLAS_NUM_THREADS': workers,
                'MKL_NUM_THREADS': workers}
    for name, value in defaults.items():
        environ.setdefault(name, value)
    return {name: environ[name] for name in defaults}
