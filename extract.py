#!/usr/bin/env python3
"""DWG Electrical Component Extractor — CLI Entry Point.

Usage:
    python3 extract.py /path/to/drawing.dwg [-o output.pdf] [--json] [--no-pdf]

Extracts electrical components from AutoCAD DWG files and generates
a formatted PDF procurement list with model numbers and specifications.
"""

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from dwg_extractor import (
    CATEGORIES, SEARCH_KEYWORDS, CATEGORY_ORDER, MODEL_PATTERNS,
    search_text, search_exact, get_layers, verify_dwg,
    aggregate, extract_models,
)


# ── Spec inference ──

SPEC_HINTS: dict[str, str] = {
    "暗装单极开关": "10A 250V，86型暗装",
    "暗装双极开关": "10A 250V，86型暗装",
    "暗装三极开关": "10A 250V，86型暗装",
    "吊扇调速开关": "电子调速型，86型暗装",
    "隔离开关": "20A 2P",
    "电话插座": "RJ11，86型",
    "插座箱": "多联组合插座箱",
    "应急照明配电箱": "A型 DC24V，带集中电源，≤8回路",
    "荧光灯": "T5/T8 节能型，自带电子镇流器",
    "应急疏散指示标识灯": "A型 DC24V，LED 4000K，独立地址",
    "熔断器": "按系统图配置",
    "避雷器": "T1/T2 级，按系统图配置",
    "电流互感器": "精度 0.5 级",
}

CATEGORY_TABLE_CONFIG: dict[str, dict] = {
    "开关类": {
        "columns": ["名称", "数量", "参考规格", "建议品牌"],
        "brand": "施耐德 绎尚/畅意、西门子 睿致、公牛 G1x",
    },
    "插座类": {
        "columns": ["名称", "数量", "参考规格", "建议品牌"],
        "brand": "施耐德、西门子、公牛、罗格朗",
    },
    "断路器类": {
        "columns": ["名称", "数量", "图纸型号（参考）", "建议替代品牌"],
        "brand": "ABB S200/SH200、西门子 5SY/5SU1、正泰 NXB-63",
    },
    "配电箱/柜": {
        "columns": ["名称", "数量", "说明"],
        "brand": "",
    },
    "照明灯具": {
        "columns": ["名称", "数量", "参考规格", "建议品牌"],
        "brand": "三雄极光、欧普、雷士（消防类需 3C+消防认证）",
    },
    "线缆/桥架": {
        "columns": ["名称", "数量", "参考规格"],
        "brand": "",
    },
    "消防/报警": {
        "columns": ["名称", "数量", "参考规格"],
        "brand": "崇正华盛、海清智元（需 3C+消防认证）",
    },
    "弱电/智能": {
        "columns": ["名称", "数量", "参考规格"],
        "brand": "安普、康普、一舟",
    },
    "保护/接地": {
        "columns": ["名称", "数量", "参考规格"],
        "brand": "",
    },
    "电机/设备": {
        "columns": ["名称", "数量", "参考规格"],
        "brand": "",
    },
}


def _guess_spec(name: str) -> str:
    """Return the best-guess specification for a component name."""
    for key, spec in SPEC_HINTS.items():
        if key in name:
            return spec
    return ""


def _guess_breaker_spec(name: str, models: dict) -> str:
    """Try to find a matching model from extracted model data."""
    if "漏电" in name:
        for line in models.get("iC65", []):
            if "vigi30mA" in line:
                return line.strip()
        return "iC65N-Cxx/2P vigi30mA（按系统图确定电流）"
    if "断路器" in name:
        for line in models.get("iC65", []):
            if "vigi" not in line and "1P" in line:
                return line.strip()
        return "iC65N/1P/C16A（按系统图确定电流）"
    return ""


def _build_breaker_detailed_table(models: dict) -> str:
    """Build a detailed breaker specification table from parsed model data."""
    if "iC65" not in models and "NSX" not in models:
        return ""

    rows: list[str] = []
    rows.append('<div class="page-break"></div>')
    rows.append('<h2>断路器详细型号清单</h2>')
    rows.append('<div class="section-desc">以下型号提取自图纸文本标注</div>')

    mcb_items = models.get("iC65", [])
    if mcb_items:
        rows.append('<h3>微型断路器 MCB / 漏电断路器 RCBO</h3>')
        rows.append('<table><tr><th>图纸标注型号</th><th>脱扣</th><th>极数</th><th>漏电</th></tr>')
        seen: set[str] = set()
        for line in mcb_items:
            line = line.strip()
            if line in seen:
                continue
            seen.add(line)
            curve = "C" if "-C" in line else ("D" if "-D" in line else "—")
            if "/2P" in line:
                poles = "2P"
            elif "/3P" in line:
                poles = "3P"
            elif "/4P" in line:
                poles = "4P"
            elif "/1P" in line:
                poles = "1P"
            else:
                poles = "—"
            leakage = "✅ 30mA" if "vigi" in line.lower() or "30mA" in line else "❌"
            rows.append(f'<tr><td>{line}</td><td>{curve}</td><td>{poles}</td><td>{leakage}</td></tr>')
        rows.append('</table>')
        rows.append('<div class="alt-brand">替代品牌：ABB S200/SH200、西门子 5SY/5SU1、正泰 NXB-63</div>')

    mccb_items = models.get("NSX", [])
    if mccb_items:
        rows.append('<h3>塑壳断路器 MCCB</h3>')
        rows.append('<table><tr><th>图纸标注型号</th><th>壳架</th><th>额定电流</th><th>极数</th></tr>')
        seen = set()
        for line in mccb_items:
            line = line.strip()
            if line in seen:
                continue
            seen.add(line)
            frame = "100A" if "100" in line else ("400A" if "400" in line else "—")
            current_match = re.search(r'(\d+)\s*A', line)
            if not current_match:
                current_match = re.search(r'/\s*(\d+)\s*$', line)
                if not current_match:
                    current_match = re.search(r'3P\s+(\d+)', line)
            current = current_match.group(1) + "A" if current_match else "—"
            poles = "3P" if "3P" in line else ("4P" if "4P" in line else "—")
            rows.append(f'<tr><td>{line}</td><td>{frame}</td><td>{current}</td><td>{poles}</td></tr>')
        rows.append('</table>')
        rows.append('<div class="alt-brand">替代品牌：ABB Tmax XT、西门子 3VA、正泰 NM1</div>')

    if "OT" in models and models["OT"]:
        rows.append('<h3>隔离开关</h3><ul>')
        for line in models["OT"]:
            rows.append(f'<li>{line}（替代：ABB OT、西门子 5TL1）</li>')
        rows.append('</ul>')

    if "ATS" in models and models["ATS"]:
        rows.append('<h3>双电源转换开关 ATS</h3><ul>')
        for line in models["ATS"]:
            rows.append(f'<li>{line}</li>')
        rows.append('</ul>')

    return "\n".join(rows)


def _build_cable_spec_table(models: dict) -> str:
    """Build a cable specification table from model data."""
    cable_keys = ["WDZ", "BTLY", "BV", "BYJ", "RYJS"]
    has_cable = any(models.get(k) for k in cable_keys)
    if not has_cable:
        return ""

    rows: list[str] = []
    rows.append('<div class="page-break"></div>')
    rows.append('<h2>线缆规格清单</h2>')
    rows.append('<div class="section-desc">以下规格提取自图纸标注</div>')

    all_cables: list[str] = []
    for key in cable_keys:
        for line in models.get(key, []):
            line = line.strip()
            if len(line) > 100:
                continue
            if line not in all_cables:
                all_cables.append(line)

    if all_cables:
        rows.append('<h3>电力电缆 / 电线</h3>')
        rows.append('<table><tr><th>型号规格</th><th>类型</th></tr>')
        for line in all_cables[:40]:
            if "WDZ" in line and "YJ" in line:
                ctype = "电力电缆"
            elif "BYJ" in line:
                ctype = "绝缘电线"
            elif "RYJS" in line:
                ctype = "耐火通讯线"
            elif "BTLY" in line:
                ctype = "矿物绝缘电缆"
            elif "BV" in line:
                ctype = "绝缘电线"
            else:
                ctype = "—"
            rows.append(f'<tr><td>{line}</td><td>{ctype}</td></tr>')
        rows.append('</table>')

    power_lines = models.get("380V", []) + models.get("220V", [])
    equipment_lines = [l for l in power_lines if any(
        kw in l for kw in ["KW", "kW", "烤箱", "风机", "冰箱", "灭蝇"]
    )]
    if equipment_lines:
        rows.append('<h3>设备功率要求</h3><ul>')
        for line in equipment_lines[:20]:
            clean = re.sub(r'\\[fF][^;]*;', '', line)
            clean = re.sub(r'\{|\}|\\P', ' ', clean)
            rows.append(f'<li>{clean.strip()}</li>')
        rows.append('</ul>')

    return "\n".join(rows)


def build_html(categories: dict, models: dict, dwg_path: Path, dwg_version: str) -> str:
    """Build the full procurement list HTML from extracted data."""
    template_path = Path(__file__).parent / "dwg_extractor" / "templates" / "procurement.html"
    template = template_path.read_text(encoding="utf-8")

    total_inst = sum(
        sum(data.get("instances", {}).values()) if data.get("instances") else 0
        for data in categories.values()
    )
    total_ann = sum(len(data.get("annotations", {})) for data in categories.values())
    summary_box = f"""
<div class="note">
<b>统计：</b>共提取 {len(categories)} 个元件类别，{total_inst} 个元件实例，{total_ann} 条标注信息。
</div>"""

    cat_labels = {
        "开关类": "一、开关面板",
        "插座类": "二、插座 / 信息点",
        "断路器类": "三、断路器",
        "配电箱/柜": "四、配电箱 / 柜",
        "照明灯具": "五、照明灯具",
        "线缆/桥架": "六、线缆 / 桥架",
        "消防/报警": "七、消防 / 报警",
        "弱电/智能": "八、弱电 / 智能化",
        "保护/接地": "九、保护 / 接地",
        "电机/设备": "十、电机 / 设备",
        "其他": "十一、其他",
    }

    sections: list[str] = []
    for cat, label in cat_labels.items():
        if cat not in categories:
            continue
        data = categories[cat]
        inst = data.get("instances", {})
        ann = data.get("annotations", {})
        if not inst and not ann:
            continue

        sections.append(f'<h2>{label}</h2>')
        cfg = CATEGORY_TABLE_CONFIG.get(cat, {"columns": ["名称", "数量"], "brand": ""})

        if inst:
            cols = cfg["columns"]
            sections.append(f'<table><tr>{"".join(f"<th>{c}</th>" for c in cols)}</tr>')

            for name, count in inst.items():
                spec = _guess_spec(name)
                if cat == "断路器类":
                    spec = _guess_breaker_spec(name, models) or spec
                brand = cfg.get("brand", "")
                if len(cols) == 4:
                    sections.append(
                        f'<tr><td>{name}</td><td>{count} 个</td>'
                        f'<td>{spec}</td><td>{brand if brand else "—"}</td></tr>'
                    )
                elif len(cols) == 3:
                    sections.append(
                        f'<tr><td>{name}</td><td>{count} 个</td><td>{spec}</td></tr>'
                    )
                else:
                    sections.append(f'<tr><td>{name}</td><td>{count} 个</td></tr>')

            total_cat = sum(inst.values())
            sections.append(
                f'<tr class="summary-row"><td><b>小计</b></td>'
                f'<td><b>{total_cat} 个</b></td>'
                f'{"<td></td>" * (len(cols) - 2)}</tr>'
            )
            sections.append('</table>')

        if ann:
            short_anns = {k: v for k, v in ann.items() if len(k) < 80}
            if short_anns:
                sections.append('<h3>相关标注</h3><ul>')
                for name, count in list(short_anns.items())[:15]:
                    sections.append(
                        f'<li>{name}{f" ({count} 处)" if count > 1 else ""}</li>'
                    )
                if len(short_anns) > 15:
                    sections.append(f'<li>... 另有 {len(short_anns) - 15} 条标注</li>')
                sections.append('</ul>')

    models_section = _build_breaker_detailed_table(models) + "\n" + _build_cable_spec_table(models)

    return template.replace("${title}", f"{dwg_path.stem} — 电气采购清单") \
                   .replace("${filename}", dwg_path.name) \
                   .replace("${dwg_version}", dwg_version) \
                   .replace("${date}", datetime.now().strftime("%Y-%m-%d")) \
                   .replace("${summary_box}", summary_box) \
                   .replace("${sections}", "\n".join(sections)) \
                   .replace("${models_section}", models_section)


def main():
    parser = argparse.ArgumentParser(
        description="DWG Electrical Component Extractor — DWG 电器元件提取 + 采购清单 PDF",
    )
    parser.add_argument("dwg_file", type=str, help="DWG 文件路径")
    parser.add_argument("-o", "--output", type=str, default=None, help="PDF 输出路径")
    parser.add_argument("--json", action="store_true", help="同时输出 JSON 数据")
    parser.add_argument("--no-pdf", action="store_true", help="仅终端输出，不生成 PDF")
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

    print(f"📂 验证 DWG 文件: {dwg_path}")
    if not verify_dwg(dwg_path):
        print(f"❌ 不是有效的 AutoCAD DWG 文件", file=sys.stderr)
        sys.exit(1)

    result = subprocess.run(["file", str(dwg_path)], capture_output=True, text=True)
    dwg_version = result.stdout.split(":")[-1].strip() if ":" in result.stdout else "Unknown"
    print(f"   版本: {dwg_version}")

    print("📋 读取图层...")
    layers = get_layers(dwg_path)
    print(f"   共 {len(layers)} 个图层")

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

    print("📊 聚合统计...")
    structured = aggregate(all_results)

    print("🏷️  提取型号...")
    model_results: dict[str, list[str]] = {}
    for pattern in MODEL_PATTERNS:
        lines = search_exact(dwg_path, pattern)
        if lines:
            model_results[pattern] = lines
    models = extract_models(model_results)

    print("\n" + "=" * 65)
    print("  📋 电器元件汇总")
    print("=" * 65)
    for cat in CATEGORY_ORDER:
        if cat not in structured["categories"]:
            continue
        data = structured["categories"][cat]
        inst = data.get("instances", {})
        inst_count = sum(inst.values()) if inst else 0
        if inst_count:
            print(f"\n  ◉ {cat}")
            for name, count in list(inst.items())[:10]:
                print(f"      {name}: {count} 个")
            if len(inst) > 10:
                print(f"      ... 共 {len(inst)} 种")
    total_inst = sum(
        sum(d.get("instances", {}).values()) for d in structured["categories"].values()
    )
    print(f"\n  总计: {total_inst} 个元件实例")

    if not args.no_pdf:
        print(f"\n📄 生成 PDF: {pdf_path}")
        html = build_html(structured["categories"], models, dwg_path, dwg_version)
        html_path = Path("/tmp") / f"dwg_procurement_{dwg_path.stem}.html"
        html_path.write_text(html, encoding="utf-8")
        subprocess.run(
            [
                "wkhtmltopdf", "--encoding", "UTF-8",
                "--page-size", "A4",
                "--margin-top", "12mm", "--margin-bottom", "12mm",
                "--margin-left", "12mm", "--margin-right", "12mm",
                "--no-outline",
                "--title", f"{dwg_path.stem} 电气采购清单",
                str(html_path), str(pdf_path),
            ],
            capture_output=True,
        )
        html_path.unlink()
        print(f"   ✅ PDF 已生成: {pdf_path}")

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
