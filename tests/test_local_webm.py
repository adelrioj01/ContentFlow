import io
import tempfile
import unittest
from pathlib import Path

try:
    from PIL import Image, features
except ImportError as exc:
    raise unittest.SkipTest('Optional Pillow preview not installed') from exc

from contentflow.local_webm import timestamp, validate_webm, write_webm
from contentflow.local_preview import encode_preview


@unittest.skipUnless(features.check('webp'), 'Pillow WebP support required')
class LocalWebmTests(unittest.TestCase):
    def test_seekable_multicluster_webm(self):
        frames=[]
        for color in ('red','green','blue'):
            data=io.BytesIO(); Image.new('RGB',(64,96),color).save(data,'JPEG'); frames.append(data.getvalue())
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'preview.webm'
            write_webm(path,frames*11,33,(64,96),30)
            result=validate_webm(path,33,(64,96),30)
            self.assertEqual(result['frames_verified'],33)
            self.assertEqual(result['cues'],2)
            self.assertEqual(result['seconds'],1.1)
            self.assertEqual(result['audio_streams'],0)
            with self.assertRaises(ValueError):
                validate_webm(path,32,(64,96),30)

    def test_timestamp_accuracy(self):
        self.assertEqual([timestamp(i,30) for i in range(4)],[0,33,67,100])
        self.assertEqual(timestamp(1926,30),64200)

    def test_default_preview_has_no_avi_intermediate(self):
        data=io.BytesIO(); Image.new('RGB',(64,96),'orange').save(data,'JPEG')
        with tempfile.TemporaryDirectory() as folder:
            path,renderer,result=encode_preview(Path(folder),iter([data.getvalue()]*3),3)
            self.assertEqual(path.name,'silent-preview.webm')
            self.assertEqual(renderer,'pillow-vp8-webm-v1')
            self.assertEqual(result['resolution'],[720,1280])
            self.assertEqual(result['frames_verified'],3)
            self.assertEqual([p.name for p in Path(folder).iterdir()],[path.name])


if __name__=='__main__': unittest.main()
