import re

try:  # jieba is a hard dependency in pyproject, but keep a graceful fallback
    import jieba as _jieba

    _jieba.setLogLevel(20)
except Exception:  # pragma: no cover - only for constrained environments
    _jieba = None

CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")
ASCII_WORD = re.compile(r"[A-Za-z0-9_]+")


def _fallback_tokens(text: str) -> list[str]:
    tokens: list[str] = []
    for run in CJK_RUN.findall(text):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    tokens.extend(word.lower() for word in ASCII_WORD.findall(text))
    return tokens


def tokenize(text: str) -> list[str]:
    if not text:
        return []
    if _jieba is not None:
        raw = [token.strip().lower() for token in _jieba.cut_for_search(text)]
        tokens = [token for token in raw if token and not token.isspace()]
    else:
        tokens = _fallback_tokens(text)
    seen: set[str] = set()
    result: list[str] = []
    for token in tokens:
        if token not in seen:
            seen.add(token)
            result.append(token)
    return result


def token_string(text: str) -> str:
    return " ".join(tokenize(text))


def query_tokens(query: str) -> list[str]:
    return tokenize(query)
