"""HTTPS en la red local (--lan): certificado para la IP de la PC y servidor TLS real."""
import http.server
import shutil
import ssl
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

import web_app


class Hello(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'hola'
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class LanHttpsTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def serve_and_fetch(self, cert, key):
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Hello)
        web_app.enable_lan_https(server, cert, key)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            # El certificado se emite para la IP: un cliente que confía en él la verifica.
            context = ssl.create_default_context(cafile=str(cert))
            with urllib.request.urlopen(f'https://127.0.0.1:{server.server_port}/', context=context, timeout=10) as answer:
                return answer.read()
        finally:
            server.shutdown()
            server.server_close()

    def test_certificado_para_la_ip_y_servidor_tls(self):
        cert, key = web_app.lan_certificate('127.0.0.1', self.folder)
        self.assertEqual(self.serve_and_fetch(cert, key), b'hola')

    def test_reutiliza_el_certificado_y_lo_renueva_si_cambia_la_ip(self):
        cert, _ = web_app.lan_certificate('127.0.0.1', self.folder)
        first = cert.read_bytes()
        self.assertEqual(web_app.lan_certificate('127.0.0.1', self.folder)[0].read_bytes(), first)
        self.assertNotEqual(web_app.lan_certificate('127.0.0.2', self.folder)[0].read_bytes(), first)

    @unittest.skipUnless(shutil.which('openssl'), 'openssl no está instalado')
    def test_sin_cryptography_usa_openssl(self):
        real_import = __import__

        def no_cryptography(name, *args, **kwargs):
            if name.startswith('cryptography'):
                raise ImportError(name)
            return real_import(name, *args, **kwargs)

        with mock.patch('builtins.__import__', no_cryptography):
            cert, key = web_app.lan_certificate('127.0.0.1', self.folder)
        self.assertEqual(self.serve_and_fetch(cert, key), b'hola')


if __name__ == '__main__':
    unittest.main()
