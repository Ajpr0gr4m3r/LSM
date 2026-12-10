"""Prepara el entorno de esta copia de Seña y abre la aplicación local."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from platform_runtime import configure_cpu_runtime
configure_cpu_runtime()


ROOT = Path(__file__).resolve().parent
ENV = ROOT / '.venv'
ENV_PYTHON = ENV / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
PYTHON_CHECK = '''
import struct
import sys
if sys.version_info[:2] != (3, 11) or struct.calcsize('P') != 8:
    raise SystemExit(1)
'''
DEPENDENCY_CHECK = '''
from importlib.metadata import version
from importlib.util import find_spec
if (version('tensorflow') != '2.15.1' or version('keras') != '2.15.0'
        or version('mediapipe') != '0.10.21'
        or any(find_spec(module) is None for module in
               ('numpy', 'cv2', 'sklearn', 'matplotlib', 'seaborn'))):
    raise SystemExit(1)
'''


def passes(command, check):
    try:
        return subprocess.run([*command, '-c', check], cwd=ROOT, timeout=15,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def find_python():
    candidates = [[sys.executable]]
    if os.name == 'nt' and shutil.which('py'):
        candidates.append(['py', '-3.11'])
    if shutil.which('python3.11'):
        candidates.append(['python3.11'])
    for command in candidates:
        if passes(command, PYTHON_CHECK):
            return command
    raise RuntimeError('Instala Python 3.11 de 64 bits y vuelve a ejecutar iniciar.py.')


def ensure_environment():
    """Reconstruye entornos copiados o de otro Python conservando una copia."""
    if ENV.exists() and passes([str(ENV_PYTHON)], PYTHON_CHECK):
        return
    command = find_python()  # Comprueba el reemplazo antes de mover nada.
    if ENV.exists():
        backup = ENV.with_name(f'.venv.incompatible-{time.time_ns()}')
        ENV.rename(backup)
        print(f'El entorno anterior se conservó en {backup.name}.', flush=True)
    print('Creando el entorno de Seña para esta computadora…', flush=True)
    subprocess.run([*command, '-m', 'venv', str(ENV)], cwd=ROOT, check=True)
    if not passes([str(ENV_PYTHON)], PYTHON_CHECK):
        raise RuntimeError('No se pudo crear un entorno de Python 3.11 de 64 bits.')


def diagnose():
    """Comprueba dependencias nativas en un proceso separado, sin abrir modelos."""
    from platform_runtime import performance_warnings
    warnings = performance_warnings(ROOT)
    for warning in warnings:
        print(f'Aviso de velocidad: {warning}', flush=True)
    if not warnings:
        print('Energía y carpeta: sin avisos de velocidad.', flush=True)
    code = """
import platform, sys, time
print('Sistema:', platform.platform(), flush=True)
print('Python:', sys.version, flush=True)
for name in ('numpy', 'cv2', 'mediapipe', 'tensorflow', 'keras'):
    started = time.monotonic()
    module = __import__(name)
    print(name, getattr(module, '__version__', '?'), round(time.monotonic()-started, 2), 's', flush=True)
    if name == 'mediapipe' and not callable(getattr(getattr(getattr(module, 'solutions', None), 'holistic', None), 'Holistic', None)):
        raise RuntimeError('MediaPipe no incluye solutions.holistic.Holistic. Reinstala con iniciar.py --instalar.')
"""
    try:
        result = subprocess.run([str(ENV_PYTHON), '-u', '-c', code], cwd=ROOT, timeout=120)
    except subprocess.TimeoutExpired:
        print('Una dependencia nativa no respondió en 120 s. No se inició el servidor.', file=sys.stderr)
        return 1
    if result.returncode:
        print('Comprueba Python 3.11 x64 y Microsoft Visual C++ Redistributable x64 en Windows. '
              'El error anterior identifica la biblioteca que no pudo cargar.', file=sys.stderr)
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--instalar', action='store_true',
                        help='Vuelve a resolver las dependencias de requirements.txt.')
    parser.add_argument('--diagnostico', action='store_true',
                        help='Comprueba dependencias nativas sin abrir cámara ni servidor.')
    args, web_args = parser.parse_known_args()
    try:
        ensure_environment()
        if args.instalar or not passes([str(ENV_PYTHON)], DEPENDENCY_CHECK):
            print('Instalando las dependencias de Seña…', flush=True)
            subprocess.run([str(ENV_PYTHON), '-m', 'pip', 'install', '-r', 'requirements.txt'],
                           cwd=ROOT, check=True)
            if not passes([str(ENV_PYTHON)], DEPENDENCY_CHECK):
                raise RuntimeError('Las dependencias instaladas no coinciden con requirements.txt. '
                                   'Revisa los errores de instalación antes de iniciar el servidor.')
        # Python en Windows escribe archivos y registros en cp1252 salvo que se pida UTF-8.
        os.environ.setdefault('PYTHONUTF8', '1')
        if args.diagnostico:
            return diagnose()
        return subprocess.call([str(ENV_PYTHON), '-u', 'web_app.py', *web_args], cwd=ROOT)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f'Seña no pudo iniciar. {error}', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
