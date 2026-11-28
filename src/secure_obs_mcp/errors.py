"""Public errors contain fixed codes, never exception or OBS text."""


class ObsError(Exception):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)

    def result(self) -> dict:
        return {"ok": False, "code": self.code}


def success(code: str = "OK", **fields) -> dict:
    return {"ok": True, "code": code, **fields}
