"""Native Android TV Remote v2 session (asyncio, no Qt dependency).

Only known local targets and pre-defined key events are accepted. Pairing credentials
are reused from the successful standalone Ribbon FastRemote pilot and stay outside
the repository. A send is a local transport request, not proof of display response.
"""
import asyncio
from ipaddress import IPv4Address, IPv4Network
import os
from pathlib import Path
import re

from core.remote import KEYS, validate_text

_NETWORKS = tuple(IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
CLIENT_NAME = "Ribbon FastRemote"


def native_host(serial):
    if not isinstance(serial, str):
        return None
    host, sep, port = serial.partition(":")
    if not sep or not port.isascii() or not port.isdigit() or len(port) > 5 or not 1 <= int(port) <= 65535:
        return None
    try:
        address = IPv4Address(host)
    except ValueError:
        return None
    return str(address) if any(address in net for net in _NETWORKS) else None


def credential_locations(host):
    if native_host(f"{host}:5555") != host:
        raise ValueError("Dirección local inválida.")
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / ".local" / "share"))
    directory = base / "RibbonTV" / "FastRemote-test" / host
    return directory / "client-cert.pem", directory / "client-key.pem"


def credential_paths(host):
    cert, key = credential_locations(host)
    cert.parent.mkdir(parents=True, exist_ok=True)
    return cert, key


def normalize_code(code):
    code = code.strip().upper()
    if not re.fullmatch(r"[0-9A-F]{6}", code):
        raise ValueError("El código debe contener 6 caracteres hexadecimales.")
    return code


def load_backend():
    from androidtvremote2 import AndroidTVRemote, InvalidAuth
    return AndroidTVRemote, InvalidAuth


class NativeSession:
    """Run all methods on one asyncio loop. No key retries after interruption."""

    def __init__(self, notify, feedback, backend=load_backend, credentials=credential_paths):
        self.notify, self.feedback = notify, feedback
        self.backend, self.credentials = backend, credentials
        self.generation = 0
        self.host = None
        self.state = "none"
        self.remote = None
        self.task = None
        self.pin = None

    def publish(self, state, text):
        self.state = state
        self.notify(state, text)

    @staticmethod
    def disconnect(remote):
        if remote is not None:
            try:
                remote.disconnect()
            except Exception:
                # Never keep an old target active because teardown failed.
                pass

    def cancel(self):
        self.generation += 1
        if self.task is not None:
            self.task.cancel()
            self.task = None
        self.pin = None
        remote, self.remote = self.remote, None
        self.disconnect(remote)

    def select(self, host, connect=True):
        if host == self.host:
            return
        self.cancel()
        self.host = host
        if self.host and connect:
            self.start()
        elif self.host:
            self.publish("paused", "FastRemote sin conectar")
        else:
            self.publish("none", "FastRemote requiere una TV por IP local.")

    def start(self, pair=False):
        if not self.host:
            return
        self.cancel()
        self.publish("connecting", "FastRemote · conectando…")
        token = self.generation
        self.task = asyncio.create_task(self.connect(token, self.host, pair))

    async def connect(self, token, host, pair):
        remote = None
        retained = False
        try:
            try:
                factory, invalid_auth = self.backend()
            except ImportError:
                self.publish("missing", "Instala androidtvremote2 para usar FastRemote.")
                return
            cert, key = self.credentials(host)
            remote = factory(CLIENT_NAME, str(cert), str(key), host)
            generated = await asyncio.wait_for(remote.async_generate_cert_if_missing(), 20)
            if token != self.generation:
                return
            if generated and not pair:
                self.publish("unpaired", "FastRemote · vincula esta TV una vez.")
                return
            if pair:
                await asyncio.wait_for(remote.async_start_pairing(), 20)
                if token != self.generation:
                    return
                self.pin = asyncio.get_running_loop().create_future()
                self.publish("pairing", "Escribe el código que aparece en la TV.")
                code = await asyncio.wait_for(self.pin, 90)
                self.pin = None
                self.publish("connecting", "Verificando código…")
                await asyncio.wait_for(remote.async_finish_pairing(code), 20)
            try:
                await asyncio.wait_for(remote.async_connect(), 20)
            except invalid_auth:
                if token == self.generation:
                    self.publish("unpaired", "La TV requiere vinculación. Solicita un nuevo código.")
                return
            if token != self.generation:
                return
            self.remote = remote
            remote.add_is_available_updated_callback(
                lambda available: self.availability(token, remote, available))
            # In androidtvremote2, subscribing alone does not start its
            # background connection supervisor. Start the documented monitor
            # after the authenticated handshake; disconnect() cancels it.
            monitor = getattr(remote, "keep_reconnecting", None)
            if callable(monitor):
                monitor()
            retained = True
            self.publish("ready", "FastRemote · conectado")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if token == self.generation:
                # Error content never includes the pairing PIN or credentials.
                self.publish("error", f"FastRemote no conectado ({type(exc).__name__}). Reconecta o vuelve a vincular.")
        finally:
            if not retained:
                if self.remote is remote:
                    self.remote = None
                self.disconnect(remote)
            if token == self.generation:
                self.pin = None
                self.task = None

    def submit_pin(self, code):
        try:
            code = normalize_code(code)
        except ValueError as exc:
            self.feedback(str(exc), False)
            return
        if self.state == "pairing" and self.pin is not None and not self.pin.done():
            self.pin.set_result(code)

    def availability(self, token, remote, available):
        if token != self.generation or remote is not self.remote:
            return
        if not available:
            if self.state == "ready":
                self.publish("error", "FastRemote · conexión perdida.")
        elif self.state == "error":
            # The backend may restore its own live session before the bridge
            # needs to reconnect. Accept new input only; never replay old keys.
            self.publish("ready", "FastRemote · conectado")

    def send(self, action, label):
        if action not in KEYS or self.state != "ready" or self.remote is None:
            return False
        try:
            self.remote.send_key_command(KEYS[action])
            self.feedback(f"{label} · FastRemote", True)
            return True
        except Exception:
            self.publish("error", "FastRemote · conexión perdida.")
            return False

    def send_text(self, text):
        """Single IME batch. Never retry automatically; no text in feedback."""
        try:
            text = validate_text(text)
        except ValueError as exc:
            return False, str(exc)
        if self.state != "ready" or self.remote is None:
            return False, "FastRemote no está conectado."
        try:
            send = getattr(self.remote, "send_text", None)
            if callable(send):
                send(text)
            else:
                # Older supported AndroidTVRemote releases expose the documented
                # text: form through send_key_command.
                self.remote.send_key_command("text:" + text)
            return True, "Texto enviado por FastRemote. Comprueba el campo de la TV."
        except (ValueError, AttributeError, NotImplementedError):
            return False, "Esta versión de FastRemote o este campo no admitió texto. Prueba ADB manualmente."
        except Exception:
            # Never replay text across a disconnect, even if the result is ambiguous.
            self.publish("error", "FastRemote · conexión perdida.")
            return False, "No se pudo confirmar el envío. Revisa la TV antes de reintentar."

    def close(self):
        self.cancel()
        self.host = None
        self.state = "none"
