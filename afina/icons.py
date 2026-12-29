"""Ícone de um programa, tirado do próprio .exe."""
import ctypes
from ctypes import wintypes

from PIL import Image

shell32 = ctypes.WinDLL("shell32")
user32 = ctypes.WinDLL("user32")
gdi32 = ctypes.WinDLL("gdi32")
SIDE = 32


class _Header(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG),
                ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("compression", wintypes.DWORD),
                ("image", wintypes.DWORD), ("x", wintypes.LONG), ("y", wintypes.LONG),
                ("used", wintypes.DWORD), ("important", wintypes.DWORD)]


shell32.ExtractIconExW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.HICON),
                                   ctypes.POINTER(wintypes.HICON), wintypes.UINT]
user32.DrawIconEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.HICON, ctypes.c_int,
                              ctypes.c_int, wintypes.UINT, wintypes.HBRUSH, wintypes.UINT]
user32.DestroyIcon.argtypes = [wintypes.HICON]
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.POINTER(_Header), wintypes.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]


def of_program(path: str) -> Image.Image | None:
    if not path:
        return None
    icon = wintypes.HICON()
    if shell32.ExtractIconExW(path, 0, ctypes.byref(icon), None, 1) < 1 or not icon:
        return None
    context = gdi32.CreateCompatibleDC(None)
    header = _Header(size=ctypes.sizeof(_Header), width=SIDE, height=-SIDE, planes=1, bits=32)
    pixels = ctypes.c_void_p()
    bitmap = gdi32.CreateDIBSection(context, ctypes.byref(header), 0, ctypes.byref(pixels), None, 0)
    try:
        if not bitmap:
            return None
        previous = gdi32.SelectObject(context, bitmap)
        user32.DrawIconEx(context, 0, 0, icon, SIDE, SIDE, 0, None, 3)
        data = ctypes.string_at(pixels, SIDE * SIDE * 4)
        gdi32.SelectObject(context, previous)
        image = Image.frombuffer("RGBA", (SIDE, SIDE), data, "raw", "BGRA", 0, 1)
        if not image.getchannel("A").getextrema()[1]:  # ícone antigo, sem transparência
            image.putalpha(255)
        return image
    finally:
        if bitmap:
            gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(context)
        user32.DestroyIcon(icon)
