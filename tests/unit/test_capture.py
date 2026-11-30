import base64
from io import BytesIO
import unittest

from PIL import Image

from secure_obs_mcp.capture import validate_png
from secure_obs_mcp.errors import ObsError


def png_uri(width=320, height=200, noise=False):
    buffer = BytesIO()
    image = Image.effect_noise((width, height), 100).convert("RGB") if noise else Image.new("RGB", (width, height))
    image.save(buffer, format="PNG", compress_level=0 if noise else 6)
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


class PngTests(unittest.TestCase):
    def test_valid_large_message_T07_T25(self):
        uri = png_uri(1024, 1024, noise=True)
        self.assertGreater(len(uri), 1024**2)
        data, width, height = validate_png(uri)
        self.assertGreater(len(data), 1024**2)
        self.assertEqual((width, height), (1024, 1024))

    def test_corrupt_oversized_and_trailing_T08_T25(self):
        good = png_uri()
        for uri in [None, "data:image/png;base64,?", "data:image/jpeg;base64,eA==",
                    good[:-10], good + "eA==", png_uri(4097, 1)]:
            with self.subTest(uri_type=type(uri)), self.assertRaises(ObsError):
                validate_png(uri)
