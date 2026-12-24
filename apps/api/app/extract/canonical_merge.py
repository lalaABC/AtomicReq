from __future__ import annotations

from collections import defaultdict
from typing import Any


def merge_group_clusters(groups: list[Any], token_sets, signatures, buckets):
    from app.extract.canonical_similarity import UnionFind, _jaccard

    uf = UnionFind(len(groups))
    for indices in buckets.values():
        if len(indices) < 2:
            continue
        for position, left in enumerate(indices[:400]):
            for right in indices[position + 1 : 400]:
                if (
                    groups[left].action != groups[right].action
                    or groups[left].role != groups[right].role
                ):
                    continue
                if groups[left].terminal != groups[right].terminal:
                    continue
                if (signatures[left] ^ signatures[right]).bit_count() <= 10 and _jaccard(
                    token_sets[left], token_sets[right]
                ) >= 0.55:
                    uf.union(left, right)
    clusters = defaultdict(list)
    for index in range(len(groups)):
        clusters[uf.find(index)].append(index)
    return [_merge_cluster(groups, indices) for indices in clusters.values()]


def _merge_cluster(groups, indices):
    chosen = max(indices, key=lambda index: (groups[index].quality, groups[index].evidence_count))
    atom = groups[chosen]
    for index in indices:
        if index == chosen:
            continue
        other = groups[index]
        atom.evidence_count += other.evidence_count
        atom.sources.update(other.sources)
        atom.child_ids.extend(other.child_ids[:10])
        atom.variants.extend(other.variants)
        for reason in other.reasons:
            if reason not in atom.reasons:
                atom.reasons.append(reason)
    atom.child_ids = atom.child_ids[:20]
    atom.variants = list(dict.fromkeys(atom.variants))[:12]
    return atom
