"""A second launch must explain a busy port and preserve its current owner."""
import contextlib
import errno
import io
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

import web_app


class StartupPortTests(unittest.TestCase):
    def test_real_busy_port_has_actionable_message_without_stopping_owner(self):
        with socket.socket() as owner, tempfile.TemporaryDirectory() as folder:
            owner.bind(('127.0.0.1', 0))
            owner.listen()
            port = owner.getsockname()[1]
            stderr = io.StringIO()
            with patch.object(sys, 'argv', ['web_app.py', '--port', str(port), '--no-open']), \
                 patch.object(web_app, 'WEB_DATA', Path(folder)), \
                 patch.object(web_app, 'prepare_startup_models') as startup, \
                 contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as stopped:
                web_app.main()
            self.assertEqual(stopped.exception.code, 2)
            self.assertIn(f'El puerto {port} ya está ocupado', stderr.getvalue())
            self.assertIn(f'http://127.0.0.1:{port}', stderr.getvalue())
            self.assertIn('--port 8766', stderr.getvalue())
            self.assertNotIn('Traceback', stderr.getvalue())
            startup.assert_not_called()
            with socket.create_connection(('127.0.0.1', port), timeout=1):
                pass

    def test_other_socket_errors_are_not_hidden(self):
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(sys, 'argv', ['web_app.py', '--no-open']), \
             patch.object(web_app, 'WEB_DATA', Path(folder)), \
             patch.object(web_app, 'ThreadingHTTPServer', side_effect=OSError(errno.EACCES, 'denied')):
            with self.assertRaises(OSError) as failed:
                web_app.main()
            self.assertEqual(failed.exception.errno, errno.EACCES)

    def test_windows_busy_port_is_explained(self):
        error = OSError('address in use')
        error.winerror = 10048
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(sys, 'argv', ['web_app.py', '--no-open']), \
             patch.object(web_app, 'WEB_DATA', Path(folder)), \
             patch.object(web_app, 'ThreadingHTTPServer', side_effect=error), \
             contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stopped:
            web_app.main()
        self.assertEqual(stopped.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
