from __future__ import annotations

from .unsupported import unsupported


class Vision:
    def __init__(self, robot) -> None:  # noqa: ANN001
        self._robot = robot

    def reset(self) -> None:
        return None

    def sub_detect_info(self, name, color=None, callback=None, *args, **kw) -> bool:  # noqa: ANN001
        unsupported("vision.sub_detect_info result forwarding")

    def unsub_detect_info(self, name) -> bool:
        unsupported("vision.unsub_detect_info result forwarding")
