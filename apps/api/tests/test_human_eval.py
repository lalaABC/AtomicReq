from app.extract.human_eval_scoring import summarize_scores


def test_summarize_scores_excludes_unjudgeable_and_weights_partial():
    rows = [
        {
            "序号": 1,
            "是否需求_评分": "正确",
            "是否需求_模型": "是",
            "是否需求_置信度": 0.9,
        },
        {
            "序号": 2,
            "是否需求_评分": "部分正确",
            "是否需求_模型": "否",
            "是否需求_置信度": 0.6,
        },
        {
            "序号": 3,
            "是否需求_评分": "错误",
            "是否需求_模型": "否",
            "是否需求_置信度": 0.4,
        },
        {
            "序号": 4,
            "是否需求_评分": "无法判断",
            "是否需求_模型": "未知",
            "是否需求_置信度": 0.2,
        },
    ]
    summary = summarize_scores(rows)
    task = summary["tasks"]["is_requirement"]
    assert task["count"] == 3
    assert task["correct"] == 1
    assert task["partial"] == 1
    assert task["wrong"] == 1
    assert task["weighted_accuracy"] == 0.5
    assert task["exact_accuracy"] == 0.3333
    assert len(summary["errors"]) == 2
