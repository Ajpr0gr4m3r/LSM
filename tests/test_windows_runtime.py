import http.client
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import iniciar
import web_app
from platform_runtime import configure_cpu_runtime


class PlatformTests(unittest.TestCase):
    def test_windows_cpu_limits_respect_explicit_settings(self):
        env = {'TF_NUM_INTRAOP_THREADS': '2'}
        settings = configure_cpu_runtime(env, 'win32', 32)
        self.assertEqual(settings['TF_NUM_INTRAOP_THREADS'], '2')
        self.assertEqual(settings['TF_NUM_INTEROP_THREADS'], '1')
        self.assertEqual(settings['OPENBLAS_NUM_THREADS'], '4')
        untouched = {}
        self.assertEqual(configure_cpu_runtime(untouched, 'darwin', 8), {})
        self.assertEqual(untouched, {})

    def test_copied_environment_is_preserved_and_rebuilt(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); env = root / '.venv'; env.mkdir()
            (env / 'original.txt').write_text('conservar')
            with patch.object(iniciar, 'ROOT', root), patch.object(iniciar, 'ENV', env), \
                 patch.object(iniciar, 'ENV_PYTHON', env / 'Scripts/python.exe'), \
                 patch.object(iniciar, 'passes', side_effect=[False, True]), \
                 patch.object(iniciar, 'find_python', return_value=['py', '-3.11']), \
                 patch.object(iniciar.subprocess, 'run') as run:
                iniciar.ensure_environment()
                self.assertEqual(run.call_args.args[0], ['py', '-3.11', '-m', 'venv', str(env)])
            backups = list(root.glob('.venv.incompatible-*'))
            self.assertEqual(len(backups), 1)
            self.assertEqual((backups[0] / 'original.txt').read_text(), 'conservar')

    def test_missing_python_does_not_move_existing_environment(self):
        with tempfile.TemporaryDirectory() as folder:
            env = Path(folder) / '.venv'; env.mkdir()
            with patch.object(iniciar, 'ENV', env), patch.object(iniciar, 'passes', return_value=False), \
                 patch.object(iniciar, 'find_python', side_effect=RuntimeError('Falta Python')):
                with self.assertRaises(RuntimeError): iniciar.ensure_environment()
            self.assertTrue(env.exists())


class HttpResponsivenessTests(unittest.TestCase):
    def setUp(self):
        class Handler(web_app.Handler):
            def setup(self):
                super().setup(); self.connection.settimeout(.2)
            def log_message(self, *args): pass
        self.handler = Handler
        self.server = web_app.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.local_mode = True; self.server.local_csrf = 'token'; self.server.public_origin = None
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True); self.thread.start()

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()

    def test_preopened_idle_connection_does_not_log_or_block_page(self):
        with patch('http.server.BaseHTTPRequestHandler.log_error') as log:
            idle = socket.create_connection(self.server.server_address, timeout=2)
            try:
                self.assertEqual(idle.recv(1), b'')
                log.assert_not_called()
                client = http.client.HTTPConnection(*self.server.server_address, timeout=2)
                try:
                    client.request('GET', '/static/phone.js')
                    response = client.getresponse(); response.read()
                    self.assertEqual(response.status, 200)
                finally: client.close()
            finally: idle.close()

    def test_incomplete_body_returns_explicit_timeout(self):
        client = socket.create_connection(self.server.server_address, timeout=3)
        try:
            port = self.server.server_port
            client.sendall((f'POST /api/session HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n'
                            'X-LSM-Token: token\r\nContent-Length: 20\r\n\r\n{').encode())
            data = b''
            while True:
                chunk = client.recv(4096)
                if not chunk: break
                data += chunk
            self.assertIn(b'408 Request Timeout', data)
            self.assertIn(b'request_timeout', data)
        finally: client.close()

    def test_busy_engine_is_bounded_and_does_not_start_operation(self):
        class BusyLock:
            def acquire(self, *, timeout):
                self.wait = timeout; return False
            def release(self): raise AssertionError('No se adquirió el bloqueo')
        lock = BusyLock()
        with patch.object(web_app.RUNTIME, 'lock', lock), patch.object(web_app.RUNTIME, 'frame') as frame:
            client = http.client.HTTPConnection(*self.server.server_address, timeout=3)
            try:
                client.request('POST', '/api/frame', '{}', {'X-LSM-Token':'token'})
                response = client.getresponse(); data = response.read()
                self.assertEqual(response.status, 503)
                self.assertIn(b'server_busy', data)
                self.assertEqual(lock.wait, 2)
                frame.assert_not_called()
            finally: client.close()


if __name__ == '__main__': unittest.main()


class PerformanceWarningTests(unittest.TestCase):
    def test_power_saving_battery_and_onedrive_are_reported(self):
        from platform_runtime import performance_warnings
        saver_mode = '961cc777-2547-4f9d-8174-7d86181b8a7a'
        warnings = performance_warnings(r'C:\Users\centr\OneDrive\Documents\LSM', 'win32', (True, True, saver_mode))
        text = ' '.join(warnings)
        for expected in ('OneDrive', 'ahorro de batería', 'cargador', 'Mejor eficiencia'):
            self.assertIn(expected, text)

    def test_plugged_in_windows_and_mac_have_no_warnings(self):
        from platform_runtime import performance_warnings
        self.assertEqual(performance_warnings(r'C:\LSM', 'win32', (False, False, None)), [])
        self.assertEqual(performance_warnings('/Users/equipo/LSM', 'darwin'), [])

    def test_unreadable_power_status_never_breaks_startup(self):
        from platform_runtime import performance_warnings
        with patch('platform_runtime._windows_power_status', side_effect=OSError('sin powrprof')):
            self.assertEqual(performance_warnings(r'C:\LSM', 'win32'), [])
