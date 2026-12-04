"""Decide qué audio transcribir primero cuando llega más del que se alcanza a atender."""

from __future__ import annotations

from dataclasses import dataclass

# Prioridad: lo dirigido al bot primero; la charla, solo si no hay nada más.
CALLED, UNKNOWN, CHATTER = 0, 1, 2
MAX_WAIT = {CALLED: 15.0, UNKNOWN: 6.0, CHATTER: 5.0}  # segundos antes de tirarlo
OPENING_WAIT = 4.0


@dataclass(frozen=True)
class Job:
    guild_id: int
    uid: int
    number: int  # frase a la que pertenece
    pcm: bytes
    created: float
    opening: bool = False  # solo el principio, para saber si empieza con "DJ"


class Turns:
    def __init__(self) -> None:
        self._jobs: list[Job] = []
        self._verdicts: dict[int, bool] = {}  # frase -> ¿su inicio decía "DJ"?
        self._expected: dict[tuple[int, int], tuple[int, float]] = {}
        self._dropped = 0

    def __len__(self) -> int:
        return len(self._jobs)

    def add(self, job: Job) -> None:
        if not job.opening:
            # Con la frase entera disponible, revisar solo su inicio ya no aporta.
            self._jobs = [j for j in self._jobs if j.number != job.number]
            rank = self._rank(job)
            if rank != CALLED:
                # De cada persona solo se guarda su frase más reciente.
                for old in [j for j in self._jobs if self._same_speaker(j, job) and not j.opening]:
                    if self._rank(old) >= rank:
                        self._drop(old)
        self._jobs.append(job)

    def verdict(self, job: Job, called: bool) -> None:
        self._verdicts[job.number] = called

    def expect(self, job: Job, until: float) -> None:
        """La orden quedó a medias: lo siguiente de esa persona va dirigido al bot."""
        self._expected[job.guild_id, job.uid] = (job.number, until)

    def pop(self, now: float) -> Job | None:
        for job in list(self._jobs):
            limit = OPENING_WAIT if job.opening else MAX_WAIT[self._rank(job)]
            if now - job.created > limit:
                self._drop(job)
        if not self._jobs:
            return None
        job = min(self._jobs, key=lambda j: (self._rank(j), j.created))
        self._jobs.remove(job)
        if not job.opening:
            self._verdicts.pop(job.number, None)
        return job

    def take_dropped(self) -> int:
        """Frases tiradas sin transcribir desde la última llamada."""
        dropped, self._dropped = self._dropped, 0
        return dropped

    def _rank(self, job: Job) -> int:
        expected = self._expected.get((job.guild_id, job.uid))
        follows = expected is not None and job.number > expected[0] and job.created <= expected[1]
        if follows or self._verdicts.get(job.number):
            return CALLED
        if not job.opening and self._verdicts.get(job.number) is False:
            return CHATTER
        return UNKNOWN

    def _drop(self, job: Job) -> None:
        self._jobs.remove(job)
        if not job.opening:
            self._verdicts.pop(job.number, None)
            self._dropped += 1

    @staticmethod
    def _same_speaker(a: Job, b: Job) -> bool:
        return (a.guild_id, a.uid) == (b.guild_id, b.uid)
