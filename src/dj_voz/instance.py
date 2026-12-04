"""Señales de Windows entre la aplicación y el bot.

Un mutex dice "ya está encendido" (desaparece con el proceso) y un evento pide apagarse.
"""

from __future__ import annotations

import ctypes
import sys

BOT = "Local\\dj-voz-bot"
APP = "Local\\dj-voz-app"
_STOP = "-stop"
_SYNCHRONIZE = 0x00100000
_EVENT_MODIFY_STATE = 0x0002
_ALREADY_EXISTS = 183
_INFINITE = 0xFFFFFFFF


def _kernel():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = ctypes.c_void_p
    for function in (kernel.CreateMutexW, kernel.OpenMutexW, kernel.CreateEventW, kernel.OpenEventW):
        function.restype = handle
    kernel.OpenProcess.restype = handle
    kernel.CloseHandle.argtypes = [handle]
    kernel.SetEvent.argtypes = [handle]
    kernel.WaitForMultipleObjects.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
    kernel.WaitForMultipleObjects.restype = ctypes.c_uint32
    return kernel


def acquire(name: str = BOT) -> bool:
    """False si otro proceso ya tiene la marca. Dura lo que dure este proceso."""
    if sys.platform != "win32":
        return True
    kernel = _kernel()
    handle = kernel.CreateMutexW(None, False, name)
    if ctypes.get_last_error() == _ALREADY_EXISTS:
        kernel.CloseHandle(handle)
        return False
    return True


def running(name: str = BOT) -> bool:
    if sys.platform != "win32":
        return False
    kernel = _kernel()
    handle = kernel.OpenMutexW(_SYNCHRONIZE, False, name)
    if handle:
        kernel.CloseHandle(handle)
    return bool(handle)


def stop_event(name: str = BOT) -> int | None:
    """Crea el evento que el bot espera para apagarse."""
    if sys.platform != "win32":
        return None
    return _kernel().CreateEventW(None, True, False, name + _STOP)


def request_stop(name: str = BOT) -> bool:
    if sys.platform != "win32":
        return False
    kernel = _kernel()
    handle = kernel.OpenEventW(_EVENT_MODIFY_STATE, False, name + _STOP)
    if not handle:
        return False
    kernel.SetEvent(handle)
    kernel.CloseHandle(handle)
    return True


def wait_stop(event: int, parent: int | None = None) -> None:
    """Bloquea hasta que pidan apagar o termine el proceso padre."""
    kernel = _kernel()
    handles = [event]
    if parent:
        process = kernel.OpenProcess(_SYNCHRONIZE, False, parent)
        if not process:  # el padre ya no existe
            return
        handles.append(process)
    array = (ctypes.c_void_p * len(handles))(*handles)
    kernel.WaitForMultipleObjects(len(handles), array, False, _INFINITE)
