import datetime
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from main import LRUCache, PhotoRenamer


def atom(kind, payload):
    return (len(payload) + 8).to_bytes(4, 'big') + kind + payload


def capture_metadata(date, *, full_box):
    key = b'com.apple.quicktime.creationdate'
    keys = atom(b'keys', bytes(4) + (2).to_bytes(4, 'big')
                + atom(b'mdta', b'com.apple.quicktime.make')
                + atom(b'mdta', key))
    data = atom(b'data', (1).to_bytes(4, 'big') + bytes(4) + date.encode('utf-8'))
    items = atom(b'ilst', atom((2).to_bytes(4, 'big'), data))
    handler = atom(b'hdlr', bytes(8) + b'mdta' + bytes(13))
    return atom(b'meta', (bytes(4) if full_box else b'') + handler + keys + items)


class VideoDateTests(unittest.TestCase):
    def setUp(self):
        self.app = PhotoRenamer.__new__(PhotoRenamer)
        self.app.exif_cache = LRUCache(8)

    def generated_filename(self, metadata=b'', *, header_version=0):
        epoch = datetime.datetime(1904, 1, 1)
        stored = datetime.datetime(2025, 9, 18, 9, 35)
        seconds = int((stored - epoch).total_seconds())
        header = atom(b'mvhd', bytes([header_version, 0, 0, 0])
                      + seconds.to_bytes(8 if header_version else 4, 'big') + bytes(88))
        contents = atom(b'ftyp', b'qt  ' + bytes(4) + b'qt  ')
        contents += atom(b'moov', header + metadata)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'capture.mov'
            path.write_bytes(contents)
            with patch.object(subprocess, 'run', side_effect=FileNotFoundError('ffprobe')):
                media = self.app.get_media_data(str(path), path.suffix)
            return self.app.generate_new_name(str(path), media, config={
                'template': '{date}-{time}',
                'date_basis': '拍摄日期',
            })

    def test_explicit_offset_without_ffprobe(self):
        meta = capture_metadata('2025-09-18T17:35:00+08:00', full_box=True)
        self.assertEqual(self.generated_filename(atom(b'udta', meta)), '20250918-173500.mov')

    def test_naive_date_in_quicktime_metadata(self):
        meta = capture_metadata('2025-09-18 17:35:00', full_box=False)
        self.assertEqual(self.generated_filename(meta), '20250918-173500.mov')

    def test_no_capture_tag_uses_movie_header(self):
        self.assertEqual(self.generated_filename(), '20250918-093500.mov')

    def test_invalid_capture_tag_uses_movie_header(self):
        meta = capture_metadata('invalid date', full_box=False)
        self.assertEqual(self.generated_filename(meta), '20250918-093500.mov')

    def test_metadata_atom_outside_its_parent_uses_movie_header(self):
        meta = capture_metadata('2025-09-18T17:35:00+08:00', full_box=False)
        self.assertEqual(self.generated_filename(atom(b'udta', meta[:-1])), '20250918-093500.mov')

    def test_64_bit_movie_header_without_capture_tag(self):
        self.assertEqual(self.generated_filename(header_version=1), '20250918-093500.mov')


if __name__ == '__main__':
    unittest.main()
