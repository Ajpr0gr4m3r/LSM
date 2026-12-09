"""Evita versiones incompatibles o una reinstalación en cada arranque."""
import unittest
from pathlib import Path
from unittest.mock import patch

from packaging.requirements import Requirement
import iniciar


class DependencyTests(unittest.TestCase):
    def check(self, mediapipe):
        versions = {'tensorflow': '2.15.1', 'keras': '2.15.0', 'mediapipe': mediapipe}
        with patch('importlib.metadata.version', side_effect=versions.__getitem__), \
                patch('importlib.util.find_spec', return_value=object()):
            exec(iniciar.DEPENDENCY_CHECK, {})

    def test_installer_and_launcher_agree_on_exact_versions(self):
        dependencies = {}
        for line in (Path(iniciar.ROOT) / 'requirements.txt').read_text().splitlines():
            line = line.partition('#')[0].strip()
            if line:
                requirement = Requirement(line)
                dependencies[requirement.name] = requirement
        self.check('0.10.21')
        for name, expected in [('tensorflow', '2.15.1'), ('keras', '2.15.0'), ('mediapipe', '0.10.21')]:
            self.assertEqual(str(dependencies[name].specifier), '==' + expected)
        with self.assertRaises(SystemExit):
            self.check('0.10.14')

    def test_correct_environment_starts_without_pip(self):
        with patch('sys.argv', ['iniciar.py', '--no-open']), \
                patch.object(iniciar, 'ensure_environment'), patch.object(iniciar, 'passes', return_value=True), \
                patch.object(iniciar.subprocess, 'run') as install, \
                patch.object(iniciar.subprocess, 'call', return_value=0) as launch:
            self.assertEqual(iniciar.main(), 0)
            install.assert_not_called()
            self.assertIn('--no-open', launch.call_args.args[0])

    def test_unsuccessful_install_does_not_start_server(self):
        with patch('sys.argv', ['iniciar.py', '--instalar']), \
                patch.object(iniciar, 'ensure_environment'), patch.object(iniciar, 'passes', return_value=False), \
                patch.object(iniciar.subprocess, 'run') as install, \
                patch.object(iniciar.subprocess, 'call') as launch:
            self.assertEqual(iniciar.main(), 1)
            install.assert_called_once()
            launch.assert_not_called()


if __name__ == '__main__':
    unittest.main()
