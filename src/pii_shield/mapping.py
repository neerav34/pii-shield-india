import re
from collections import Counter
from collections.abc import Collection

DEFAULT_TOKEN_FORMAT = "[{TYPE}_{N}]"
_WORD = r"A-Za-z0-9_"


def validate_token_format(fmt: str) -> None:
    if fmt.count("{TYPE}") != 1 or fmt.count("{N}") != 1:
        raise ValueError("token_format must contain {TYPE} and {N} exactly once each")


def build_token_regex(fmt: str) -> re.Pattern[str]:
    """Regex matching any token of this format (known or not)."""
    validate_token_format(fmt)
    body = re.escape(fmt).replace(re.escape("{TYPE}"), "[A-Z]+").replace(re.escape("{N}"), "[0-9]+")
    # Delimiter-less formats (`PAN_1`) must not match inside longer words.
    if fmt.startswith("{TYPE}"):
        body = rf"(?<![{_WORD}])" + body
    if fmt.endswith("{N}"):
        body += rf"(?![{_WORD}])"
    return re.compile(body)


class Mapping:
    """token <-> original value. In memory only; repr shows counts, never values."""

    def __init__(self, token_format: str = DEFAULT_TOKEN_FORMAT) -> None:
        validate_token_format(token_format)
        self.token_format = token_format
        self.token_regex = build_token_regex(token_format)
        self._tok2val: dict[str, str] = {}
        self._key2tok: dict[tuple[str, str], str] = {}
        self._by_type: Counter[str] = Counter()
        self._next: dict[str, int] = {}

    def token_for(self, type_: str, raw: str, reserved: Collection[str] = ()) -> str:
        """Same exact value, same token. New numbers skip tokens already literal in the input."""
        key = (type_, raw)
        tok = self._key2tok.get(key)
        if tok is not None:
            return tok
        n = self._next.get(type_, 1)
        while True:
            tok = self.token_format.replace("{TYPE}", type_).replace("{N}", str(n))
            n += 1
            if tok not in reserved:
                break
        self._next[type_] = n
        self._key2tok[key] = tok
        self._tok2val[tok] = raw
        self._by_type[type_] += 1
        return tok

    def lookup(self, token: str) -> str | None:
        return self._tok2val.get(token)

    def tokens(self) -> list[str]:
        return list(self._tok2val)

    def clear(self) -> None:
        self._tok2val.clear()
        self._key2tok.clear()
        self._by_type.clear()
        self._next.clear()

    def __len__(self) -> int:
        return len(self._tok2val)

    def __repr__(self) -> str:
        return f"Mapping(tokens={len(self)}, by_type={dict(self._by_type)})"
