from __future__ import annotations

import re


def _collect_private_text(value: str, key: str, private: set[str]) -> None:
    if key in {"original_text", "raw_text", "customer_quote"}:
        private.add(value)
        for phrase in re.split(r"[，,；;。！？!?\n：:]", value):
            phrase = phrase.strip()
            if len(phrase) >= 4:
                private.add(phrase)
            width = 6 if re.search(r"[\u3400-\u9fff]", phrase) else 16
            private.update(
                phrase[start : start + width] for start in range(len(phrase) - width + 1)
            )
    elif key.endswith("_id") or key in {"id", "code", "atom_code"}:
        private.add(value)
