"""Operasi paket dan AI lokal. Tidak mengeksekusi isi paket atau keluaran model."""
import http.client
import io
import json
import os
import re
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

MAX_FILE = 32 * 1024**2
MAX_EXPORT = 256 * 1024**2
MAX_TEXT = 256 * 1024
IMAGE_FORMATS = ('PNG', 'JPEG', 'WEBP', 'GIF', 'BMP')


def safe_name(name):
    # Gunakan aturan portabel juga bila ZIP hasil ekspor dibuka di Windows.
    parts = name.split('/')
    return (not re.search(r'[<>:"\\|?*\x00-\x1f\x7f]', name)
            and all(p and p not in ('.', '..') and not p.endswith((' ', '.'))
                    and not re.fullmatch(r'(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?', p, re.I)
                    for p in parts))


def kind(name):
    ext = PurePosixPath(name).suffix.lower()
    if ext in ('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif'):
        return 'Gambar'
    if ext in ('.wav', '.mp3', '.ogg', '.flac', '.m4a'):
        return 'Audio'
    if ext in ('.ttf', '.otf', '.woff', '.woff2'):
        return 'Font'
    if ext in ('.txt', '.md', '.xml', '.json', '.js', '.ts', '.lua', '.gd', '.py', '.css', '.html', '.ini', '.csv', '.yaml', '.yml', '.svg', '.java', '.cs', '.kt', '.glsl'):
        return 'Teks/kode'
    return 'Lainnya'


@contextmanager
def output_file(destination, *protected):
    dest = Path(destination)
    if dest.exists() and any(p and Path(p).exists() and dest.samefile(p) for p in protected):
        raise ValueError('Pilih tujuan selain paket asli.')
    # Kegagalan baca/CRC tidak boleh meninggalkan hasil ekspor parsial.
    temp = tempfile.NamedTemporaryFile(dir=dest.parent, delete=False)
    try:
        with temp:
            yield temp
        os.replace(temp.name, dest)
    finally:
        Path(temp.name).unlink(missing_ok=True)


class Package:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.zip = zipfile.ZipFile(path)
        self.entries = {}
        self.skipped = 0
        try:
            if len(self.zip.infolist()) > 50000:
                raise ValueError('Paket melebihi 50.000 entri.')
            seen = set()
            for info in self.zip.infolist():
                if info.is_dir():
                    continue
                name = info.filename
                if (not safe_name(info.orig_filename) or name.casefold() in seen
                        or (info.external_attr >> 16) & 0o170000 == 0o120000):
                    self.skipped += 1
                    continue
                seen.add(name.casefold())
                self.entries[name] = info
        except Exception:
            self.close()
            raise

    def close(self):
        self.zip.close()

    def read(self, name, limit=MAX_FILE, *, prefix=False):
        entry = self.entries[name]
        if entry.flag_bits & 1:
            raise ValueError('Entri terenkripsi tidak didukung.')
        if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ValueError('Metode kompresi ini tidak didukung.')
        if not prefix and entry.file_size > limit:
            raise ValueError('Ukuran entri melebihi batas operasi ini.')
        with self.zip.open(entry) as stream:
            return stream.read(limit)

    def export(self, names, dest):
        if not names or sum(self.entries[n].file_size for n in names) > MAX_EXPORT:
            raise ValueError('Pilih minimal satu berkas, maksimum total 256 MiB.')
        with output_file(dest, self.path) as out:
            with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as bundle:
                for name in names:
                    bundle.writestr(name, self.read(name))


def open_image(data):
    from PIL import Image
    with Image.open(io.BytesIO(data), formats=IMAGE_FORMATS) as image:
        if image.width * image.height > 12000000:
            raise ValueError('Gambar melebihi 12 megapiksel.')
        return image.convert('RGBA')  # Bingkai pertama saja.


OPERATIONS = ('grayscale', 'mirror', 'flip', 'rotate90', 'rotate180', 'rotate270')


def apply_plan(image, answer):
    plan = json.loads(answer)
    if not isinstance(plan, list) or not 1 <= len(plan) <= 8 or any(op not in OPERATIONS for op in plan):
        raise ValueError('Rencana AI tidak valid; tidak ada perubahan yang diterapkan.')
    from PIL import Image, ImageOps
    for op in plan:
        if op == 'grayscale':
            gray = ImageOps.grayscale(image).convert('RGBA')
            gray.putalpha(image.getchannel('A'))
            image = gray
        else:
            transform = {'mirror': 'FLIP_LEFT_RIGHT', 'flip': 'FLIP_TOP_BOTTOM',
                         'rotate90': 'ROTATE_90', 'rotate180': 'ROTATE_180', 'rotate270': 'ROTATE_270'}
            image = image.transpose(Image.Transpose[transform[op]])
    return image


def ask_model(model, instruction, mode, content=''):
    if not model.strip() or not instruction.strip():
        raise ValueError('Model dan instruksi wajib diisi.')
    if len(content) > 32000 or len(instruction) > 4000:
        raise ValueError('Batas masukan AI: 32.000 karakter aset dan 4.000 karakter instruksi.')
    system = {'image': 'Balas hanya array JSON berisi 1-8 operasi berurutan dari: ' + ', '.join(OPERATIONS) + '. rotate berlawanan arah jarum jam.',
              'edit': 'Sunting aset teks sesuai instruksi. Balas hanya isi lengkap hasil revisi tanpa pagar Markdown.',
              'code': 'Buat kode baru sesuai instruksi. Balas hanya kode tanpa pagar Markdown.'}[mode]
    body = json.dumps({'model': model.strip(), 'stream': False, 'system': system,
                       'prompt': json.dumps({'instruksi': instruction, 'aset': content}, ensure_ascii=False),
                       'options': {'num_predict': 4096}})
    conn = http.client.HTTPConnection('127.0.0.1', 11434, timeout=120)
    try:
        conn.request('POST', '/api/generate', body, {'Content-Type': 'application/json'})
        response = conn.getresponse()
        raw = response.read(1024**2 + 1)
        if response.status != 200:
            raise ValueError(f'Ollama HTTP {response.status}. Periksa nama model dan layanan lokal.')
        if len(raw) > 1024**2:
            raise ValueError('Respons AI terlalu besar.')
        result = json.loads(raw).get('response')
        if not isinstance(result, str) or not result.strip():
            raise ValueError('Respons AI kosong atau tidak dikenal.')
        return result
    finally:
        conn.close()
