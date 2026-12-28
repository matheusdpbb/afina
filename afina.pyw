import logging
import sys

from afina import system
from afina.app import DATA, App


def main():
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
