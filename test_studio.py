import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from studio import Package, apply_plan, ask_model, kind, open_image, safe_name

try:
    from PIL import Image
except ImportError:
    Image = None


class PackageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / 'game.apk'
        with zipfile.ZipFile(self.path, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('game/', b'')
            z.writestr('game/main.lua', 'print("Halo!")')
            z.writestr('GAME/main.LUA', 'duplicate')
            z.writestr('music/lagu.ogg', bytes(range(256)) * 4)
            z.writestr('../outside', b'bad')
            link = zipfile.ZipInfo('tautan')
            link.external_attr = 0o120777 << 16
            z.writestr(link, '../private')
        self.pkg = Package(self.path)
        self.addCleanup(self.pkg.close)

    def test_inventory_and_selection(self):
        self.assertEqual(self.pkg.skipped, 3)
        self.assertEqual(list(self.pkg.entries), ['game/main.lua', 'music/lagu.ogg'])
        self.assertEqual(kind('game/main.lua'), 'Teks/kode')
        self.assertEqual(kind('music/lagu.ogg'), 'Audio')
        self.assertEqual(self.pkg.read('music/lagu.ogg', 8, prefix=True), bytes(range(8)))
        with self.assertRaises(ValueError):
            self.pkg.read('music/lagu.ogg', 8)

    def test_separate_assets(self):
        before = self.path.read_bytes()
        dest = self.root / 'selection.zip'
        names = list(self.pkg.entries)
        self.pkg.export(names, dest)
        with zipfile.ZipFile(dest) as z:
            self.assertEqual(z.namelist(), names)
            self.assertEqual(z.read(names[0]), b'print("Halo!")')
            self.assertEqual(z.read(names[1]), bytes(range(256)) * 4)
        self.assertEqual(self.path.read_bytes(), before)

    def test_atomic_and_no_source_overwrite(self):
        with self.assertRaises(ValueError):
            self.pkg.export(list(self.pkg.entries), self.path)
        dest = self.root / 'result.zip'
        dest.write_bytes(b'keep me')
        with patch('studio.MAX_EXPORT', 10), self.assertRaises(ValueError):
            self.pkg.export(list(self.pkg.entries), dest)
        with patch.object(self.pkg, 'read', side_effect=OSError), self.assertRaises(OSError):
            self.pkg.export(list(self.pkg.entries), dest)
        self.assertEqual(dest.read_bytes(), b'keep me')
        self.assertEqual(set(self.root.iterdir()), {dest, self.path})

    def test_paths(self):
        for bad in ('../x', 'a/./b', '/x', 'C:/x', 'a\\b', 'a//b', 'aux.txt', 'x\x00.txt', 'file.'):
            with self.subTest(bad=bad):
                self.assertFalse(safe_name(bad))
        self.assertTrue(safe_name('asét/Latar 1.png'))


class OllamaTests(unittest.TestCase):
    @patch('studio.http.client.HTTPConnection')
    def test_generate(self, connection):
        conn = connection.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"response":"x = 1"}'
        for mode in ['edit', 'code', 'image']:
            self.assertEqual(ask_model('contoh', 'ubah', mode, 'x=0'), 'x = 1')
            method, endpoint, body, _ = conn.request.call_args.args
            self.assertEqual((method, endpoint), ('POST', '/api/generate'))
            payload = json.loads(body)
            self.assertEqual(payload['model'], 'contoh')
            self.assertEqual(json.loads(payload['prompt'])['aset'], 'x=0')
            self.assertFalse(payload['stream'])
        connection.assert_called_with('127.0.0.1', 11434, timeout=120)
        self.assertEqual(conn.close.call_count, 3)

    @patch('studio.http.client.HTTPConnection')
    def test_failure(self, connection):
        with self.assertRaises(ValueError):
            ask_model('contoh', 'ubah', 'edit', 'x' * 32001)
        connection.assert_not_called()
        response = connection.return_value.getresponse.return_value
        response.status = 404
        response.read.return_value = b'{}'
        with self.assertRaisesRegex(ValueError, '404'):
            ask_model('missing', 'buat', 'code')
        connection.return_value.close.assert_called_once()


class ImageTests(unittest.TestCase):
    @unittest.skipUnless(Image, 'Pillow belum terpasang')
    def test_transform_copy(self):
        original = Image.new('RGBA', (2, 1), (255, 0, 0, 42))
        buffer = io.BytesIO()
        original.save(buffer, format='PNG')
        image = open_image(buffer.getvalue())
        result = apply_plan(image, '["mirror", "rotate90", "grayscale"]')
        self.assertEqual(result.size, (1, 2))
        r, g, b, a = result.getpixel((0, 0))
        self.assertEqual((r, r, r, 42), (r, g, b, a))
        self.assertEqual(image.getpixel((0, 0)), (255, 0, 0, 42))

    def test_refuse_unknown_plan(self):
        for plan in ('["run"]', '[]', '{}', 'python()'):
            with self.assertRaises(ValueError):
                apply_plan(None, plan)


if __name__ == '__main__':
    unittest.main()
