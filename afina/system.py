"""Integração com o Windows: dispositivo, programa em foco, atalhos, inicialização."""
import ctypes
import logging
import os
import sys
import threading
import winreg
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Afina"
log = logging.getLogger(NAME)


def already_running() -> bool:
    kernel32.CreateMutexW(None, False, "Local\\AfinaEqualizador")
    return ctypes.get_last_error() == 183


SHOW_EVENT = "Local\\AfinaMostrar"
kernel32.CreateEventW.restype = wintypes.HANDLE
kernel32.SetEvent.argtypes = [wintypes.HANDLE]
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]


def request_show() -> None:
    """Uma segunda abertura pede à primeira que mostre a janela."""
    kernel32.SetEvent(kernel32.CreateEventW(None, False, False, SHOW_EVENT))


def listen_show_requests(action) -> None:
    handle = kernel32.CreateEventW(None, False, False, SHOW_EVENT)

    def loop():
        while kernel32.WaitForSingleObject(handle, 0xFFFFFFFF) == 0:
            action()

    threading.Thread(target=loop, daemon=True).start()


def output_volume() -> float:
    """Volume da saída padrão, de 0 a 1; 0 se mudo ou ilegível."""
    try:
        from pycaw.pycaw import AudioUtilities
        endpoint = AudioUtilities.GetSpeakers().EndpointVolume
        return 0.0 if endpoint.GetMute() else float(endpoint.GetMasterVolumeLevelScalar())
    except Exception:
        return 0.0


def output_endpoint():
    """Controle de volume da saída atual; None se não houver."""
    try:
        from pycaw.pycaw import AudioUtilities
        return AudioUtilities.GetSpeakers().EndpointVolume
    except Exception:
        log.warning("Não foi possível controlar o volume", exc_info=True)
        return None


def stop_media() -> None:
    """Tecla "parar" de mídia: pausa o tocador, e não liga o que já estava parado."""
    for flags in (0, 2):
        user32.keybd_event(0xB2, 0, flags, 0)


def open_mixer() -> None:
    """Envia Alt+V, o atalho do mixer do PrintAltS."""
    for key, flags in ((0x12, 0), (0x56, 0), (0x56, 2), (0x12, 2)):
        user32.keybd_event(key, 0, flags, 0)


def default_device() -> str:
    try:
        from pycaw.pycaw import AudioUtilities
        return AudioUtilities.GetSpeakers().FriendlyName or ""
    except Exception:  # COM falha quando não há saída de áudio
        log.warning("Não foi possível ler o dispositivo de áudio", exc_info=True)
        return ""


def _exe_name(pid: int) -> str | None:
    handle = kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buffer))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return Path(buffer.value).name.lower()
        return None
    finally:
        kernel32.CloseHandle(handle)


def _window_pid(window) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    return pid.value


def foreground_app() -> str | None:
    """Nome do .exe em foco; None se for o próprio Afina ou não der para ler."""
    pid = _window_pid(user32.GetForegroundWindow())
    return None if pid == os.getpid() else _exe_name(pid)


HIDDEN_HOSTS = {"applicationframehost.exe", "textinputhost.exe", "explorer.exe"}
# Janelas do próprio Windows: passar por elas não conta como trocar de programa.
SHELL = HIDDEN_HOSTS | {"shellexperiencehost.exe", "searchhost.exe", "shellhost.exe",
                        "startmenuexperiencehost.exe"}
ENUM_PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def open_programs() -> list[tuple[str, str]]:
    """(exe, título) dos programas com janela na barra de tarefas, sem repetir."""
    found = {}
    dwmapi = ctypes.windll.dwmapi

    def visit(window, _):
        length = user32.GetWindowTextLengthW(wintypes.HWND(window))
        cloaked = ctypes.c_int()
        dwmapi.DwmGetWindowAttribute(wintypes.HWND(window), 14, ctypes.byref(cloaked), 4)
        tool = user32.GetWindowLongW(wintypes.HWND(window), -20) & 0x80
        if length and not cloaked.value and not tool and user32.IsWindowVisible(wintypes.HWND(window)):
            pid = _window_pid(wintypes.HWND(window))
            exe = _exe_name(pid) if pid != os.getpid() else None
            if exe and exe not in HIDDEN_HOSTS and exe not in found:
                title = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(wintypes.HWND(window), title, length + 1)
                if (exe, title.value) != ("pythonw.exe", NAME):  # o próprio Afina
                    found[exe] = title.value
        return True

    user32.EnumWindows(ENUM_PROC(visit), 0)
    return sorted(found.items())


def autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, NAME)
        return True
    except FileNotFoundError:
        return False


def launch_command() -> str:
    """Como reabrir o Afina: o .exe instalado ou o pythonw com o afina.pyw."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pythonw}" "{Path(__file__).resolve().parent.parent / 'afina.pyw'}"'


def set_autostart(enabled: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, f"{launch_command()} --oculto")
        elif autostart_enabled():
            winreg.DeleteValue(key, NAME)
