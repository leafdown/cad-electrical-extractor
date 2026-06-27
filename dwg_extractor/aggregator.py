"""Aggregate DWG search results into structured component lists."""

from collections import Counter
from .keywords import CATEGORIES, CATEGORY_ORDER, classify


def aggregate(search_results: dict[str, list[dict]]) -> dict:
    """Combine per-keyword search results into categorized component lists.

    Args:
        search_results: {keyword: [{"type": "ATTRIB"|"TEXT", "value": str}, ...]}

    Returns:
        {
          "categories": {
            "开关类": {
              "instances": {"暗装单极开关": 15, ...},
              "annotations": ["紫外线灯开关", ...]
            }
          },
          "total_instances": N,
          "total_annotations": N,
        }
    """
    by_category: dict[str, dict] = {
        cat: {"instances": Counter(), "annotations": Counter()}
        for cat in list(CATEGORIES.keys()) + ["其他"]
    }

    for _cat_name, items in search_results.items():
        for item in items:
            cat = classify(item["value"])
            if cat not in by_category:
                cat = "其他"

            if item["type"] == "ATTRIB":
                by_category[cat]["instances"][item["value"]] += 1
            elif len(item["value"]) < 100:
                by_category[cat]["annotations"][item["value"]] += 1

    ordered: dict = {}
    for cat in CATEGORY_ORDER + ["其他"]:
        if cat not in by_category:
            continue
        if by_category[cat]["instances"] or by_category[cat]["annotations"]:
            ordered[cat] = {
                "instances": dict(by_category[cat]["instances"].most_common()),
                "annotations": dict(by_category[cat]["annotations"].most_common()),
            }

    total_inst = sum(
        sum(v["instances"].values()) for v in by_category.values()
    )
    total_ann = sum(
        sum(v["annotations"].values()) for v in by_category.values()
    )

    return {
        "categories": ordered,
        "total_instances": total_inst,
        "total_annotations": total_ann,
    }


def extract_models(raw_texts: dict[str, list[str]]) -> dict[str, list[str]]:
    """Organize model number search results."""
    result: dict[str, list[str]] = {}
    for pattern, lines in raw_texts.items():
        unique: list[str] = []
        seen: set[str] = set()
        for line in lines:
            if line not in seen:
                seen.add(line)
                unique.append(line)
        result[pattern] = unique
    return result
