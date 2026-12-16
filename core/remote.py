"""Fixed Android key events for the selected, authorized ADB device."""
KEYS = {
    'up': 'KEYCODE_DPAD_UP', 'down': 'KEYCODE_DPAD_DOWN',
    'left': 'KEYCODE_DPAD_LEFT', 'right': 'KEYCODE_DPAD_RIGHT',
    'ok': 'KEYCODE_DPAD_CENTER', 'home': 'KEYCODE_HOME',
    'back': 'KEYCODE_BACK', 'input': 'KEYCODE_TV_INPUT',
    'vol_up': 'KEYCODE_VOLUME_UP', 'vol_down': 'KEYCODE_VOLUME_DOWN',
    'mute': 'KEYCODE_VOLUME_MUTE', 'play_pause': 'KEYCODE_MEDIA_PLAY_PAUSE',
    'rewind': 'KEYCODE_MEDIA_REWIND', 'forward': 'KEYCODE_MEDIA_FAST_FORWARD',
    'enter': 'KEYCODE_ENTER', 'delete': 'KEYCODE_DEL',
    **{f'digit_{n}': f'KEYCODE_{n}' for n in range(10)},
}


def key_args(serial: str, action: str) -> list[str]:
    if not serial or any(c.isspace() for c in serial):
        raise ValueError('Dispositivo no válido')
    if action not in KEYS:
        raise ValueError('Acción no admitida')
    return ['-s', serial, 'shell', 'input', 'keyevent', KEYS[action]]

# Three editable slots; package names, never arbitrary shell commands.
import re
from core.apps import PACKAGE

DEFAULT_SHORTCUTS = (
    ('Netflix', 'com.netflix.ninja'),
    ('YouTube', 'com.google.android.youtube.tv'),
    ('Prime Video', 'com.amazon.amazonvideo.livingroom'),
)
CATEGORIES = ('android.intent.category.LEANBACK_LAUNCHER', 'android.intent.category.LAUNCHER')


def validate_shortcut(label, package):
    if not isinstance(label, str) or not isinstance(package, str):
        raise ValueError('Nombre o paquete inválido.')
    label, package = label.strip(), package.strip()
    if not label or len(label) > 24 or not label.isprintable() or not PACKAGE.fullmatch(package):
        raise ValueError('Usa un nombre de 1–24 caracteres y un paquete Android válido.')
    return label, package


def resolve_app_args(serial, package, category):
    validate_shortcut('App', package)
    if category not in CATEGORIES:
        raise ValueError('Categoría de aplicación inválida.')
    return key_args(serial, 'home')[:3] + ['cmd', 'package', 'resolve-activity', '--brief', '--user', '0',
        '-a', 'android.intent.action.MAIN', '-c', category, '-p', package]


def app_component(output, package):
    validate_shortcut('App', package)
    pattern = re.compile(re.escape(package) + r'/\.?[A-Za-z_$][A-Za-z0-9_.$]*\Z')
    for line in reversed(output.splitlines()):
        if pattern.fullmatch(line.strip()):
            return line.strip()
    return None


def launch_app_args(serial, package, component, category=CATEGORIES[0]):
    if not component or app_component(component, package) != component:
        raise ValueError('No se pudo verificar una actividad de inicio de la aplicación.')
    if category not in CATEGORIES:
        raise ValueError('Categoría de aplicación inválida.')
    # ADB shell joins its arguments; quote inner-class dollar signs for the Android shell.
    target = f"'{component}'" if '$' in component else component
    return key_args(serial, 'home')[:3] + ['am', 'start', '-W', '--user', '0',
        '-a', 'android.intent.action.MAIN', '-c', category, '-n', target]


# Explicitly bounded keyboard input. Never interpolated as an unrestricted shell command.
MAX_TEXT = 256

def validate_text(text):
    if not isinstance(text, str) or not text or len(text) > MAX_TEXT or not text.isprintable():
        raise ValueError('Escribe entre 1 y 256 caracteres visibles, sin saltos de línea.')
    return text


def text_args(serial, text):
    """ASCII-compatible Android input text; no command metacharacters or % escapes."""
    text = validate_text(text)
    # The Android shell sees one fixed command and a strictly whitelisted argument.
    # Spaces require Android input's %s encoding. A literal % is intentionally rejected.
    if not re.fullmatch(r"[A-Za-z0-9 .,!?@:_/+\-]+", text):
        raise ValueError('ADB solo admite letras sin acento, números, espacios y . , ! ? @ : _ / + -. Para otros caracteres usa FastRemote.')
    import shlex
    encoded = text.replace(' ', '%s')
    return key_args(serial, 'home')[:3] + ['input text ' + shlex.quote(encoded)]
