"""Chinese electrical component keyword taxonomy for DWG extraction."""

# Classification keywords: used by classify() to assign text to a category.
# Multiple keywords per category for broad matching.
CATEGORIES: dict[str, list[str]] = {
    "开关类": ["开关", "调速"],
    "插座类": ["插座", "插孔"],
    "断路器类": ["断路器", "漏电"],
    "配电箱/柜": ["配电箱", "配电柜"],
    "照明灯具": [
        "灯", "荧光", "LED", "吸顶", "筒灯", "平板灯",
        "紫外线", "灭蝇", "安全出口", "疏散指示", "标志灯",
    ],
    "线缆/桥架": ["电缆", "导线", "电线", "桥架", "线槽"],
    "消防/报警": ["消防", "报警", "探测", "感烟", "感温", "应急照明"],
    "弱电/智能": ["弱电", "监控", "门禁", "广播", "网络", "信息", "电话"],
    "保护/接地": ["避雷", "浪涌", "SPD", "接地", "等电位", "熔断器", "互感器"],
    "电机/设备": [
        "电机", "水泵", "风机", "排风", "送风", "吊扇",
        "空调", "冰箱", "热水器",
    ],
}

# Search keywords: per category, non-overlapping terms to avoid double-counting.
# Within each category, keywords are chosen so they don't match the same entity text.
SEARCH_KEYWORDS: dict[str, list[str]] = {
    "开关类": ["开关"],           # "调速" overlaps (吊扇调速开关)
    "插座类": ["插座"],           # "插孔" overlaps
    "断路器类": ["断路器"],        # "漏电" overlaps (带漏电保护的断路器)
    "配电箱/柜": ["配电箱", "配电柜"],
    "照明灯具": ["灯"],           # single encompassing keyword
    "线缆/桥架": ["桥架", "线槽", "导线", "电线"],
    "消防/报警": ["报警", "感烟", "感温", "探测"],
    "弱电/智能": ["监控", "门禁", "广播", "网络"],
    "保护/接地": ["熔断器", "避雷器", "接地", "互感器", "SPD", "浪涌", "等电位"],
    "电机/设备": ["电机", "水泵", "风机", "吊扇"],
}

ALL_KEYWORDS: list[str] = sorted(set(
    kw for keywords in CATEGORIES.values() for kw in keywords
))

MODEL_PATTERNS: list[str] = [
    "iC65", "NSX", "NSC", "EZD", "CVS", "Compact",
    "OT", "iSW",
    "PRD", "iPRD", "STP",
    "YJV", "WDZ", "BTLY", "BV", "BYJ", "RYJS",
    "ATS",
    "30mA", "380V", "220V", "24V",
]

CATEGORY_ORDER: list[str] = [
    "开关类", "插座类", "断路器类", "配电箱/柜",
    "照明灯具", "线缆/桥架", "消防/报警",
    "弱电/智能", "保护/接地", "电机/设备",
]

def classify(text: str) -> str:
    """Return the category name for a given text, or '其他' if unmatched."""
    for cat, keywords in CATEGORIES.items():
        for kw in keywords:
            if kw in text:
                return cat
    return "其他"
