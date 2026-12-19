import struct
import unittest
import zlib
from core.screenshots import has_secure_layer, capture_args, png_dimensions, PNG_SIGNATURE


def chunk(tag, payload):
    return struct.pack('>I', len(payload)) + tag + payload + struct.pack('>I', zlib.crc32(tag + payload) & 0xffffffff)


def sample_png(width=1, height=1):
    header = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    return PNG_SIGNATURE + chunk(b'IHDR', header) + chunk(b'IDAT', zlib.compress(b'\x00\xff\x00\x00')) + chunk(b'IEND', b'')


class ScreenshotTests(unittest.TestCase):
    def test_secure_layer_marker(self):
        self.assertTrue(has_secure_layer('  isSecure=true geomUsesSourceCrop=false\r\n'))
        for output in ('', 'isEnabled=true isSecure=true usesClientComposition=true',
                       'isSecure=false geomUsesSourceCrop=true', 'Permission denied',
                       'Error: isSecure=true geomUsesSourceCrop=true'):
            self.assertFalse(has_secure_layer(output))

    def test_target_is_explicit(self):
        self.assertEqual(capture_args('tv.example:5555'), ['-s', 'tv.example:5555', 'exec-out', 'screencap', '-p'])

    def test_invalid_target(self):
        for target in ('', None, 'two devices'):
            with self.subTest(target=target), self.assertRaises(ValueError):
                capture_args(target)

    def test_png_dimensions(self):
        self.assertEqual(png_dimensions(sample_png()), (1, 1))

    def test_invalid_output(self):
        for data in (b'error: device offline', b'', sample_png()[:-1], sample_png() + b'extra'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                png_dimensions(data)

    def test_invalid_dimensions(self):
        for width, height in ((0, 1), (1, 0), (100000, 100000)):
            with self.subTest(width=width, height=height), self.assertRaises(ValueError):
                png_dimensions(sample_png(width, height))


if __name__ == '__main__':
    unittest.main()
