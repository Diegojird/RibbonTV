"""Fixed Android key events for the selected, authorized ADB device."""
KEYS = {
    'up': 'KEYCODE_DPAD_UP', 'down': 'KEYCODE_DPAD_DOWN',
    'left': 'KEYCODE_DPAD_LEFT', 'right': 'KEYCODE_DPAD_RIGHT',
    'ok': 'KEYCODE_DPAD_CENTER', 'home': 'KEYCODE_HOME',
    'back': 'KEYCODE_BACK', 'input': 'KEYCODE_TV_INPUT',
    'vol_up': 'KEYCODE_VOLUME_UP', 'vol_down': 'KEYCODE_VOLUME_DOWN',
    'mute': 'KEYCODE_VOLUME_MUTE', 'play_pause': 'KEYCODE_MEDIA_PLAY_PAUSE',
    'rewind': 'KEYCODE_MEDIA_REWIND', 'forward': 'KEYCODE_MEDIA_FAST_FORWARD',
}


def key_args(serial: str, action: str) -> list[str]:
    if not serial or any(c.isspace() for c in serial):
        raise ValueError('Dispositivo no válido')
    if action not in KEYS:
        raise ValueError('Acción no admitida')
    return ['-s', serial, 'shell', 'input', 'keyevent', KEYS[action]]
