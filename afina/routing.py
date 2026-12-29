"""Saída de áudio por programa, como em Configurações > Mixer de volume.

Usa a interface AudioPolicyConfig do Windows, que não é documentada (a mesma do EarTrumpet).
Quem guarda a escolha é o próprio Windows; ela continua valendo com o Afina fechado.
"""
import ctypes
import logging
import sys
from ctypes import wintypes

import comtypes

CLASS_NAME = "Windows.Media.Internal.AudioPolicyConfig"
# A identificação mudou no Windows 11; a segunda é a do Windows 10.
FACTORY_IDS = ("{ab3d4648-e242-459f-b02f-541c70306324}", "{2a59116d-6c4f-45e0-a74f-707e3fef9258}")
SET_SLOT, GET_SLOT = 25, 26  # posição na tabela: 3 IUnknown + 3 IInspectable + 19 sem uso
FLOWS = {"output": (0, "{e6327cad-dcec-4949-ae8a-991e976a79d2}"),
         "input": (1, "{2eef81be-33fa-4800-9670-1cd474972c3f}")}
ROLES = (0, 1)  # console e multimídia
PREFIX = "\\\\?\\SWD#MMDEVAPI#"
log = logging.getLogger("Afina")


def wrap_id(device_id: str, flow: str = "output") -> str:
    return f"{PREFIX}{device_id}#{FLOWS[flow][1]}" if device_id else ""


def unwrap_id(full: str) -> str:
    return full.removeprefix(PREFIX).split("#")[0]


def _combase():
    combase = ctypes.WinDLL("combase")
    combase.WindowsCreateString.argtypes = [wintypes.LPCWSTR, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p)]
    combase.WindowsDeleteString.argtypes = [ctypes.c_void_p]
    combase.WindowsGetStringRawBuffer.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    combase.WindowsGetStringRawBuffer.restype = ctypes.c_wchar_p
    combase.RoGetActivationFactory.argtypes = [ctypes.c_void_p, ctypes.POINTER(comtypes.GUID),
                                               ctypes.POINTER(ctypes.c_void_p)]
    return combase


def _string(combase, text: str) -> ctypes.c_void_p:
    handle = ctypes.c_void_p()
    if text:  # texto vazio é o ponteiro nulo
        if combase.WindowsCreateString(text, len(text), ctypes.byref(handle)):
            raise OSError("WindowsCreateString falhou")
    return handle


class Router:
    """`available` é False se este Windows não tiver a interface."""

    def __init__(self):
        self.factory, self.combase = ctypes.c_void_p(), None
        if sys.platform != "win32":
            return
        try:
            self.combase = _combase()
            name = _string(self.combase, CLASS_NAME)
            for iid in FACTORY_IDS:
                if self.combase.RoGetActivationFactory(name, ctypes.byref(comtypes.GUID(iid)),
                                                       ctypes.byref(self.factory)) == 0:
                    break
            self.combase.WindowsDeleteString(name)
        except OSError:
            log.warning("Saída por programa indisponível", exc_info=True)

    @property
    def available(self) -> bool:
        return bool(self.factory)

    def _method(self, slot, *argtypes):
        table = ctypes.cast(self.factory, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        prototype = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)
        return prototype(table[slot])

    def get(self, pid: int, flow: str = "output") -> str:
        """Aparelho escolhido para o programa; vazio = o padrão do Windows."""
        if not self.available:
            return ""
        handle = ctypes.c_void_p()
        method = self._method(GET_SLOT, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                              ctypes.POINTER(ctypes.c_void_p))
        if method(self.factory, pid, FLOWS[flow][0], ROLES[1], ctypes.byref(handle)) or not handle:
            return ""
        text = self.combase.WindowsGetStringRawBuffer(handle, None)
        self.combase.WindowsDeleteString(handle)
        return unwrap_id(text or "")

    def set(self, pid: int, device_id: str, flow: str = "output") -> bool:
        if not self.available:
            return False
        handle = _string(self.combase, wrap_id(device_id, flow))
        method = self._method(SET_SLOT, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_void_p)
        results = [method(self.factory, pid, FLOWS[flow][0], role, handle) for role in ROLES]
        if handle:
            self.combase.WindowsDeleteString(handle)
        if any(results):
            log.warning("Windows recusou a saída do programa %s: %s", pid, results)
        return not any(results)
