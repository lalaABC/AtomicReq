"""项目文档模板目录。"""

DEFAULT_TEMPLATES = [
    {
        "key": "requirement_spec",
        "name": "标准需求规格说明书",
        "kind": "requirement_spec",
        "sections": [
            "引言",
            "总体描述",
            "角色与对象",
            "功能需求",
            "非功能需求",
            "数据与接口",
            "验收标准",
            "需求追踪",
            "分期实施",
            "附录",
        ],
    },
    {
        "key": "test_matrix",
        "name": "测试用例矩阵",
        "kind": "test_matrix",
        "sections": ["覆盖概览", "测试用例明细"],
    },
    {
        "key": "quote_confirmation",
        "name": "方案报价确认书",
        "kind": "quote_confirmation",
        "sections": ["项目信息", "报价范围", "工时与金额", "商务条件", "排除项"],
    },
]
