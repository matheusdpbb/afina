import logging
import sys

from afina import system
from afina.app import DATA, App


def check():
    """Confere, no .exe, as partes carregadas só na hora do uso."""
    import pyaudiowpatch  # noqa: F401
    from afina import ambience, headphones, rooms, spectrum
    assert headphones.filters("Apple AirPods Pro")
    import psutil  # noqa: F401
    from pycaw.pycaw import AudioUtilities
    AudioUtilities.GetSpeakers()
    rooms.tour(rooms.numpy.ones((4, 7)))
    ambience.generate("Chuva", seconds=1)
    spectrum.levels(spectrum.numpy.zeros(2048), 48000)


def main():
    if "--verificar" in sys.argv:
        check()
        return
    DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=DATA / "afina.log", level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    if system.already_running():
        system.request_show()
        return
    try:
        App(hidden="--oculto" in sys.argv).run()
    except Exception:
        logging.exception("Afina encerrou com erro")
        raise


if __name__ == "__main__":
    main()
