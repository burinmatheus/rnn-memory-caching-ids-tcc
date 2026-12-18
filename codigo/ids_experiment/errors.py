"""Stable public failures: no data or credentials in error payloads."""

from enum import IntEnum


class ExitCode(IntEnum):
    SUCCESS = 0
    CONFIGURATION = 2
    DATA = 3
    ARTIFACT = 4
    BACKEND = 5
    EXECUTION = 6
    TRACKING_PENDING = 7
    TRACKING_CONFLICT = 8


class ExperimentError(ValueError):
    def __init__(self, code: str, message: str, exit_code=ExitCode.EXECUTION):
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code

    def to_dict(self):
        return {"error": {"code": self.code, "message": str(self)}}

    def __reduce__(self):
        # Worker processes (the parallel preparation) send failures back pickled. The default
        # rebuilds a subclass from `args` alone: `MethodError(message)` would not even
        # construct, and `SourceError(message)` would lose its code.
        return _rebuild, (type(self), self.code, str(self), self.exit_code)


def _rebuild(cls, code, message, exit_code):
    error = cls.__new__(cls)
    ValueError.__init__(error, message)
    error.code = code
    error.exit_code = exit_code
    return error
