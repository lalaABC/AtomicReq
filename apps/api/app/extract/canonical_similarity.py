"""近似重复原子的聚类合并。"""

from __future__ import annotations

import hashlib
from collections import defaultdict

import jieba

from app.extract.canonical_atom import Atom
from app.extract.canonical_lexicon import _STOPWORDS


def _tokens(text: str) -> set[str]:
    words = [word.strip() for word in jieba.cut(text) if word.strip()]
    words = [word for word in words if word not in _STOPWORDS and len(word) > 1]
    tokens = set(words)
    for word in words:
        if len(word) >= 2:
            tokens.update(word[i : i + 2] for i in range(len(word) - 1))
    return tokens


def _simhash(tokens: set[str]) -> int:
    if not tokens:
        return 0
    vector = [0] * 64
    for token in tokens:
        hashed = int(hashlib.blake2b(token.encode("utf-8"), digest_size=8).hexdigest(), 16)
        for bit in range(64):
            vector[bit] += 1 if hashed & (1 << bit) else -1
    result = 0
    for bit in range(64):
        if vector[bit] > 0:
            result |= 1 << bit
    return result


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


class UnionFind:
    def __init__(self, size: int) -> None:
        self.parent = list(range(size))
        self.rank = [0] * size

    def find(self, value: int) -> int:
        while self.parent[value] != value:
            self.parent[value] = self.parent[self.parent[value]]
            value = self.parent[value]
        return value

    def union(self, left: int, right: int) -> None:
        root_left, root_right = self.find(left), self.find(right)
        if root_left == root_right:
            return
        if self.rank[root_left] < self.rank[root_right]:
            root_left, root_right = root_right, root_left
        self.parent[root_right] = root_left
        if self.rank[root_left] == self.rank[root_right]:
            self.rank[root_left] += 1


def merge_groups(groups: list[Atom]) -> list[Atom]:
    if len(groups) <= 1:
        return groups
    token_sets = [_tokens(group.statement) for group in groups]
    signatures = [_simhash(tokens) for tokens in token_sets]
    buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
    for index, signature in enumerate(signatures):
        for band in range(4):
            buckets[(band, (signature >> (band * 16)) & 0xFFFF)].append(index)
    from app.extract.canonical_merge import merge_group_clusters

    return merge_group_clusters(groups, token_sets, signatures, buckets)
