import tempfile
import time
from pathlib import Path
import unittest
from unittest.mock import patch
import sign_media


class SignMediaTests(unittest.TestCase):
    def test_only_registered_public_media_can_be_opened(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            public = root/'source_collection'/'video.mp4'
            public.parent.mkdir(); public.write_bytes(b'public video')
            private = root/'admin'/'secret.mp4'
            private.parent.mkdir(); private.write_bytes(b'private video')
            identifier = 'a'*24
            cache = {'entries': [{'id':identifier, 'text':'Hola','url':'/api/translator/media/'+identifier}],
                     'paths':{identifier:public, 'b'*24:private}}
            with patch.object(sign_media, 'WEB_DATA', root), patch.object(sign_media, '_cache', cache), patch.object(sign_media, '_updated', time.monotonic()):
                self.assertEqual(sign_media.resolve_media(identifier), public.resolve())
                for value in ('../admin/secret.mp4', 'b'*24, 'c'*24):
                    with self.assertRaises(ValueError): sign_media.resolve_media(value)
                self.assertNotIn('paths', sign_media.public_catalog())
                self.assertNotIn(str(private), str(sign_media.public_catalog()))
