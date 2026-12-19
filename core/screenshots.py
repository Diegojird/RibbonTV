"""Read-only ADB screenshot command and basic PNG envelope validation."""
import struct

# Filter on the TV. A secure display alone is not evidence of a secure layer.
SECURE_LAYER_READ = (
    "dumpsys SurfaceFlinger | grep -Eo "
    "'^[[:space:]]*isSecure=true[[:space:]]+geomUsesSourceCrop=(true|false)' | head -n 1"
)


def has_secure_layer(output: str) -> bool:
    return output.split() in (['isSecure=true', 'geomUsesSourceCrop=true'],
                               ['isSecure=true', 'geomUsesSourceCrop=false'])



PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
MAX_PNG_BYTES = 64 * 1024 * 1024
MAX_PIXELS = 33_554_432


def capture_args(serial):
    if not isinstance(serial, str) or not serial.strip() or any(c.isspace() for c in serial):
        raise ValueError('Selecciona un dispositivo ADB válido.')
    return ['-s', serial, 'exec-out', 'screencap', '-p']


def png_dimensions(data):
    if (len(data) < 45 or len(data) > MAX_PNG_BYTES or
            data[:8] != PNG_SIGNATURE or data[8:16] != b'\x00\x00\x00\rIHDR' or
            data[-12:] != b'\x00\x00\x00\x00IEND\xaeB`\x82'):
        raise ValueError('ADB no devolvió un PNG completo y válido.')
    width, height = struct.unpack('>II', data[16:24])
    if not width or not height or width * height > MAX_PIXELS:
        raise ValueError('La resolución de la captura no es compatible.')
    return width, height
