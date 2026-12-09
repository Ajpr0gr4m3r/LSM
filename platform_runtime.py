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


# Modos de energía de Windows 10/11 (PowerGetEffectiveOverlayScheme).
# Los dos primeros limitan la CPU; «Equilibrado» es 0000… y «Mejor rendimiento», ded574b5….
_SAVING_POWER_MODES = {
    '961cc777-2547-4f9d-8174-7d86181b8a7a': 'Mejor eficiencia energética',
    '3af9b8d9-7c97-431d-ad78-34a8bfea439f': 'Mejor batería',
}


def _windows_power_status():
    """(en batería, ahorro de batería activo, modo de energía) o None si no se puede leer."""
    import ctypes
    from ctypes import wintypes

    class Status(ctypes.Structure):
        _fields_ = [('ACLineStatus', ctypes.c_ubyte), ('BatteryFlag', ctypes.c_ubyte),
                    ('BatteryLifePercent', ctypes.c_ubyte), ('SystemStatusFlag', ctypes.c_ubyte),
                    ('BatteryLifeTime', wintypes.DWORD), ('BatteryFullLifeTime', wintypes.DWORD)]

    status = Status()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        return None
    mode = None
    try:
        class Guid(ctypes.Structure):
            _fields_ = [('Data1', wintypes.DWORD), ('Data2', wintypes.WORD), ('Data3', wintypes.WORD),
                        ('Data4', ctypes.c_ubyte * 8)]
        guid = Guid()
        if ctypes.windll.powrprof.PowerGetEffectiveOverlayScheme(ctypes.byref(guid)) == 0:
            tail = bytes(guid.Data4).hex()
            mode = f'{guid.Data1:08x}-{guid.Data2:04x}-{guid.Data3:04x}-{tail[:4]}-{tail[4:]}'
    except (AttributeError, OSError):
        pass
    return status.ACLineStatus == 0, status.SystemStatusFlag == 1, mode


def performance_warnings(root, platform=None, power=None):
    """Avisos de configuración que hacen lenta la detección en una PC, sin cambiar nada.

    En Mac la detección suele ir fluida porque el procesador es rápido y el equipo
    no limita la CPU; en laptops con Windows lo más común es el ahorro de energía,
    trabajar con batería o tener el proyecto dentro de OneDrive.
    """
    platform = sys.platform if platform is None else platform
    warnings = []
    if 'onedrive' in str(root).lower():
        warnings.append('El proyecto está dentro de OneDrive: la sincronización compite con Seña. '
                        'Muévelo a una carpeta como C:\\LSM o pausa OneDrive mientras presentas.')
    if platform != 'win32':
        return warnings
    try:
        power = _windows_power_status() if power is None else power
    except (AttributeError, OSError, ValueError):
        power = None
    if power:
        on_battery, saver, mode = power
        if saver:
            warnings.append('El ahorro de batería está activo y limita la CPU: desactívalo para presentar.')
        if on_battery:
            warnings.append('La laptop está usando la batería: conecta el cargador (Windows baja la velocidad del procesador).')
        if mode in _SAVING_POWER_MODES:
            warnings.append(f'Modo de energía «{_SAVING_POWER_MODES[mode]}»: cámbialo a «Mejor rendimiento» '
                            'en Configuración → Sistema → Energía y batería.')
    return warnings
