from __future__ import annotations


def scored_rows(rows, label):
    from app.extract.human_eval_scoring import _score_value

    result = []
    for row in rows:
        score = _score_value(row.get(f"{label}_评分"))
        if score is not None:
            result.append(
                {
                    "case": row.get("序号"),
                    "text": row.get("原文"),
                    "model": row.get(f"{label}_模型"),
                    "score": score,
                    "confidence": row.get(f"{label}_置信度"),
                    "correct_label": row.get(f"{label}_正确标签"),
                    "note": row.get("备注"),
                }
            )
    return result


def confidence_distribution(scored):
    confidences = []
    bins = {}
    for item in scored:
        try:
            confidence = float(item["confidence"])
        except (TypeError, ValueError):
            continue
        confidences.append(confidence)
        bucket_start = min(0.8, int(confidence * 5) / 5)
        bucket = f"{bucket_start:.1f}-{bucket_start + 0.2:.1f}"
        entry = bins.setdefault(bucket, {"count": 0, "score": 0.0})
        entry["count"] += 1
        entry["score"] += item["score"]
    return confidences, bins
