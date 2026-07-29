from __future__ import annotations

from .unsupported import unsupported


class DistanceSensor:
    def __init__(self, robot) -> None:  # noqa: ANN001
        self._robot = robot

    def sub_distance(self, freq: int = 5, callback=None, *args, **kw) -> bool:  # noqa: ANN001
        unsupported("sensor.sub_distance result forwarding")

    def unsub_distance(self) -> bool:
        unsupported("sensor.unsub_distance result forwarding")


class Sensor(DistanceSensor):
    pass
