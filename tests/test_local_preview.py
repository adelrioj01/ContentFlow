import io
import tempfile
import unittest
from pathlib import Path

try:
    from PIL import Image
except ImportError as exc:
    raise unittest.SkipTest('Optional local preview dependency Pillow is unavailable') from exc

from contentflow.local_preview import MjpegAvi, cue_frame, frames, validate_avi, word_index


class LocalPreviewTests(unittest.TestCase):
    def test_rounding_and_proportional_cues(self):
        self.assertEqual(frames(2.95), 89)
        scene = {'caption': 'one two three'}
        self.assertEqual(cue_frame(scene, 2, 10), 4)
        self.assertEqual(word_index(scene, 3, 10), 0)
        self.assertEqual(word_index(scene, 4, 10), 1)

    def test_avi_frame_decode_and_index(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'preview.avi'
            with path.open('wb') as f:
                writer = MjpegAvi(f, 3, 64, 96, 30)
                for color in ('red', 'green', 'blue'):
                    buf = io.BytesIO()
                    Image.new('RGB', (64, 96), color).save(buf, format='JPEG')
                    writer.add(buf.getvalue())
                writer.finish()
            result = validate_avi(path, 3, 64, 96, 30)
            self.assertEqual(result['frames_decoded'], 3)
            self.assertEqual(result['audio_streams'], 0)
            self.assertEqual(result['seconds'], .1)
            with self.assertRaises(ValueError):
                validate_avi(path, 4, 64, 96, 30)
            with path.open('r+b') as f:
                f.seek(-1, 2)
                f.write(b'\xff')
            with self.assertRaises(ValueError):
                validate_avi(path, 3, 64, 96, 30)

    def test_incomplete_stream_rejected(self):
        buffer = io.BytesIO()
        writer = MjpegAvi(buffer, 2, 64, 96)
        with self.assertRaises(ValueError):
            writer.finish()


if __name__ == '__main__':
    unittest.main()
