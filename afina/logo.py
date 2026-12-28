"""Logo do Afina: três controles deslizantes sobre um quadrado azul."""
import ctypes
from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 1024
ICON_SIZES = [(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)]
TOP, BOTTOM = (76, 201, 255), (38, 92, 214)


def draw_logo(size: int = 256) -> Image.Image:
    ramp = Image.linear_gradient("L").resize((SIZE, SIZE))
    background = Image.composite(Image.new("RGB", (SIZE, SIZE), BOTTOM),
                                 Image.new("RGB", (SIZE, SIZE), TOP), ramp)
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle((32, 32, SIZE - 32, SIZE - 32), radius=230, fill=255)
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    image.paste(background, mask=mask)
    draw = ImageDraw.Draw(image)
    for x, knob in ((272, 620), (512, 330), (752, 500)):
        draw.rounded_rectangle((x - 34, 190, x + 34, 834), radius=34, fill=(255, 255, 255, 255))
        draw.ellipse((x - 104, knob - 104, x + 104, knob + 104), fill=(255, 255, 255, 255))
    return image.resize((size, size), Image.LANCZOS)


def set_app_id() -> None:
    """Sem isto a barra de tarefas agrupa a janela sob o ícone do Python."""
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Afina.Equalizador")


def save_icon(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    draw_logo().save(path, sizes=ICON_SIZES)
    return path
