# DWG Electrical Component Extractor

从 AutoCAD DWG 电气图纸中提取电器元件，生成格式化的采购清单 PDF。

## 依赖

| 工具 | 用途 |
|------|------|
| [LibreDWG](https://www.gnu.org/software/libredwg/) | DWG 文件解析（dwggrep, dwgread, dwglayers） |
| Python 3.11+ | 数据聚合和 PDF 模板填充 |
| wkhtmltopdf | HTML → PDF 转换 |

## 安装

```bash
# 一键安装
bash setup.sh

# 或手动安装
brew install libredwg wkhtmltopdf
pip3 install -r requirements.txt
```

## 使用

```bash
# 基本用法：提取元件，生成 PDF
python3 extract.py /path/to/drawing.dwg

# 指定输出路径
python3 extract.py drawing.dwg -o /path/to/output.pdf

# 仅终端输出，不生成 PDF
python3 extract.py drawing.dwg --no-pdf

# 同时输出 JSON 数据
python3 extract.py drawing.dwg --json
```

## 输出示例

```
📂 验证 DWG 文件: /path/to/drawing.dwg
   版本: DWG AutoDesk AutoCAD 2010/2011/2012
📋 读取图层...
   共 80 个图层
🔍 搜索电器元件...
   [1/10] 开关类: 2 个关键词
   [2/10] 插座类: 2 个关键词
   ...
📊 聚合统计...
🏷️  提取型号...

=================================================================
  📋 电器元件汇总
=================================================================
  ◉ 开关类
      暗装单极开关: 15 个
      暗装双极开关: 6 个
      ...
  总计: 197 个元件实例

📄 生成 PDF: output/drawing-采购清单.pdf
   ✅ PDF 已生成
```

## 提取内容

- **开关类** — 单极/双极/三极开关、调速开关等
- **插座类** — 二三孔插座、专用插座、信息插座
- **断路器类** — MCB (iC65N)、MCCB (NSX)、漏电保护器
- **配电箱/柜** — 应急照明箱 ALE、动力柜
- **照明灯具** — LED、荧光灯、应急照明、疏散指示
- **线缆/桥架** — WDZ/BTLY 电缆、BYJ 电线
- **消防/报警** — 消防应急照明、火灾报警
- **弱电/智能** — 电话、网络、监控
- **保护/接地** — SPD、熔断器、互感器、等电位
- **电机/设备** — 风机、水泵、空调
- **型号提取** — 施耐德 iC65/NSX、电缆规格等

## 原理

1. `dwggrep -t -i` 搜索 DWG 中的 TEXT/MTEXT/ATTRIB 实体
2. 区分 ATTRIB（元件实例）和 TEXT（标注文本）
3. 按中文关键词分类聚合
4. `dwggrep` 精确搜索提取型号规格
5. 填充 HTML 模板 → wkhtmltopdf → PDF

## 注意事项

- ⚠️ 型号仅供参考，图纸说明"招标确定的设备规格不应低于设计图纸要求"
- 系统图与平面图分开，配电箱内部配置需查看系统图
- 建议采购前交设计院确认

## 许可

MIT
