#!/usr/bin/env python3
"""DWG Electrical Component Extractor — CLI Entry Point.

Usage:
    python3 extract.py /path/to/drawing.dwg [-o output.pdf] [--json] [--no-pdf]

Extracts electrical components from AutoCAD DWG files and generates
a formatted PDF procurement list.
"""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from dwg_extractor import (
    CATEGORIES, SEARCH_KEYWORDS, CATEGORY_ORDER, MODEL_PATTERNS,
    search_text, search_exact, get_layers, verify_dwg,
    aggregate, extract_models,
)


def build_html(categories: dict, models: dict, dwg_path: Path, dwg_version: str) -> str:
    """Build the full procurement list HTML from extracted data."""
    template_path = Path(__file__).parent / "dwg_extractor" / "templates" / "procurement.html"
    template = template_path.read_text(encoding="utf-8")

    # Build per-category sections
    sections: list[str] = []

    cat_labels = {
        "开关类": "一、开关类",
        "插座类": "二、插座类",
        "断路器类": "三、断路器类",
        "配电箱/柜": "四、配电箱/柜",
        "照明灯具": "五、照明灯具",
        "线缆/桥架": "六、线缆/桥架",
        "消防/报警": "七、消防/报警",
        "弱电/智能": "八、弱电/智能",
        "保护/接地": "九、保护/接地",
        "电机/设备": "十、电机/设备",
        "其他": "十一、其他",
    }

    for cat, label in cat_labels.items():
        if cat not in categories:
            continue
        data = categories[cat]
        if not data["instances"] and not data["annotations"]:
            continue

        sections.append(f'<h2>{label}</h2>')

        # Component instances table
        if data["instances"]:
            sections.append('<h3>元件实例</h3>')
            sections.append('<table><tr><th>名称</th><th>数量</th></tr>')
            for name, count in data["instances"].items():
                sections.append(f'<tr><td>{name}</td><td>{count} 个</td></tr>')
            sections.append('</table>')

        # Annotations
        if data["annotations"]:
            sections.append('<h3>标注/规格</h3>')
            sections.append('<ul>')
            for name, count in list(data["annotations"].items())[:30]:
                sections.append(f'<li>{name}{" (" + str(count) + " 处)" if count > 1 else ""}</li>')
            if len(data["annotations"]) > 30:
                sections.append(
                    f'<li>... 另有 {len(data["annotations"]) - 30} 条标注</li>'
                )
            sections.append('</ul>')

    # Model numbers section
    if models:
        sections.append('<div class="page-break"></div>')
        sections.append('<h2>十二、提取的型号/规格</h2>')
        for pattern, lines in models.items():
            if lines:
                sections.append(f'<h3>{pattern}</h3>')
                sections.append('<ul>')
                for line in lines[:20]:
                    sections.append(f'<li>{line}</li>')
                if len(lines) > 20:
                    sections.append(f'<li>... 另有 {len(lines) - 20} 条</li>')
                sections.append('</ul>')

    # Summary
    total_inst = sum(
        sum(data["instances"].values()) if data["instances"] else 0
        for data in categories.values()
    )
    total_ann = sum(len(data["annotations"]) for data in categories.values())
    sections.insert(0, f"""
<div class="note">
<b>统计：</b>共提取 {len(categories)} 个元件类别，{total_inst} 个元件实例，{total_ann} 条标注信息。
</div>
    """)

    return template.replace("${title}", f"{dwg_path.stem} — 电气采购清单") \
                   .replace("${filename}", dwg_path.name) \
                   .replace("${dwg_version}", dwg_version) \
                   .replace("${date}", datetime.now().strftime("%Y-%m-%d")) \
                   .replace("${sections}", "\n".join(sections))


def main():
    parser = argparse.ArgumentParser(
        description="DWG Electrical Component Extractor — 从 AutoCAD DWG 图纸提取电器元件并生成采购清单 PDF",
    )
    parser.add_argument("dwg_file", type=str, help="DWG 文件路径")
    parser.add_argument(
        "-o", "--output", type=str, default=None,
        help="PDF 输出路径，默认 output/<图纸名>-采购清单.pdf",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="同时输出 JSON 中间结果到 output/ 目录",
    )
    parser.add_argument(
        "--no-pdf", action="store_true",
        help="仅输出终端表格，不生成 PDF",
    )
    args = parser.parse_args()

    dwg_path = Path(args.dwg_file).resolve()
    if not dwg_path.exists():
        print(f"❌ 文件不存在: {dwg_path}", file=sys.stderr)
        sys.exit(1)

    output_dir = Path(__file__).parent / "output"
    output_dir.mkdir(exist_ok=True)

    if args.output:
        pdf_path = Path(args.output).resolve()
    else:
        pdf_path = output_dir / f"{dwg_path.stem}-采购清单.pdf"

    # Step 1: Verify DWG
    print(f"📂 验证 DWG 文件: {dwg_path}")
    if not verify_dwg(dwg_path):
        print(f"❌ 不是有效的 AutoCAD DWG 文件", file=sys.stderr)
        sys.exit(1)

    # Get DWG version
    result = subprocess.run(["file", str(dwg_path)], capture_output=True, text=True)
    dwg_version = result.stdout.split(":")[-1].strip() if ":" in result.stdout else "Unknown"
    print(f"   版本: {dwg_version}")

    # Step 2: Get layers
    print("📋 读取图层...")
    layers = get_layers(dwg_path)
    print(f"   共 {len(layers)} 个图层")

    # Step 3: Search using non-overlapping keywords per category
    print("🔍 搜索电器元件...")
    all_results: dict[str, list[dict]] = {}
    total_cat = len(SEARCH_KEYWORDS)
    for i, (cat, keywords) in enumerate(SEARCH_KEYWORDS.items(), 1):
        cat_items: list[dict] = []
        for kw in keywords:
            items = search_text(dwg_path, kw)
            cat_items.extend(items)
        all_results[cat] = cat_items
        print(f"   [{i}/{total_cat}] {cat}: {len(keywords)} 关键词 → {len(cat_items)} 条")

    # Step 4: Aggregate
    print("📊 聚合统计...")
    structured = aggregate(all_results)

    # Step 5: Extract model numbers
    print("🏷️  提取型号...")
    model_results: dict[str, list[str]] = {}
    for pattern in MODEL_PATTERNS:
        lines = search_exact(dwg_path, pattern)
        if lines:
            model_results[pattern] = lines
    models = extract_models(model_results)

    # Step 6: Print summary to terminal
    print("\n" + "=" * 65)
    print("  📋 电器元件汇总")
    print("=" * 65)
    for cat in CATEGORY_ORDER:
        if cat not in structured["categories"]:
            continue
        data = structured["categories"][cat]
        inst_count = sum(data["instances"].values()) if data["instances"] else 0
        ann_count = len(data["annotations"])
        if inst_count or ann_count:
            print(f"\n  ◉ {cat}")
            for name, count in list(data["instances"].items())[:10]:
                print(f"      {name}: {count} 个")
            if len(data["instances"]) > 10:
                print(f"      ... 共 {len(data['instances'])} 种")
    print(f"\n  总计: {structured['total_instances']} 个元件实例")

    # Step 7: Generate PDF
    if not args.no_pdf:
        print(f"\n📄 生成 PDF: {pdf_path}")
        html = build_html(structured["categories"], models, dwg_path, dwg_version)

        html_path = Path("/tmp") / f"dwg_procurement_{dwg_path.stem}.html"
        html_path.write_text(html, encoding="utf-8")

        subprocess.run(
            [
                "wkhtmltopdf", "--encoding", "UTF-8",
                "--page-size", "A4",
                "--margin-top", "15mm", "--margin-bottom", "15mm",
                "--margin-left", "15mm", "--margin-right", "15mm",
                "--no-outline",
                "--title", f"{dwg_path.stem} 电气采购清单",
                str(html_path), str(pdf_path),
            ],
            capture_output=True,
        )
        html_path.unlink()  # Clean up temp file
        print(f"   ✅ PDF 已生成: {pdf_path}")

    # Step 8: JSON output
    if args.json:
        json_path = output_dir / f"{dwg_path.stem}-data.json"
        output_data = {
            "file": str(dwg_path),
            "dwg_version": dwg_version,
            "layers": layers,
            "categories": structured["categories"],
            "models": models,
            "total_instances": structured["total_instances"],
            "total_annotations": structured["total_annotations"],
        }
        json_path.write_text(
            json.dumps(output_data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"   📋 JSON 已保存: {json_path}")


if __name__ == "__main__":
    main()
