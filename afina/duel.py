"""Duelo de som: escolhas de ouvido montam um modo, sem precisar entender de equalizador."""
import random

from .profiles import Profile, replace

# (o que muda, quanto) em cada disputa: primeiro o grosso, depois o ajuste fino.
ROUNDS = (("bass", 5.0), ("treble", 5.0), ("voice", 4.0),
          ("bass", 2.5), ("treble", 2.5), ("voice", 2.0))
NAME = "Meu som"


class Duel:
    def __init__(self, flip=lambda: random.random() < 0.5):
        self.flip, self.round, self.result = flip, 0, Profile()
        self._make_pair()

    @property
    def done(self) -> bool:
        return self.round >= len(ROUNDS)

    def _make_pair(self):
        if self.done:
            return
        field, step = ROUNDS[self.round]
        current = getattr(self.result, field)
        pair = [replace(self.result, **{field: current + delta}) for delta in (step, -step)]
        self.pair = pair[::-1] if self.flip() else pair  # sem pista de qual é qual

    def choose(self, index: int | None) -> None:
        """`index` é o lado preferido; None quando tanto faz."""
        if self.done:
            return
        if index is not None:
            self.result = self.pair[index]
        self.round += 1
        self._make_pair()
