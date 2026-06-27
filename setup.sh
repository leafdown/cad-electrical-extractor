#!/usr/bin/env bash
# DWG Electrical Extractor — 一键安装依赖
set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo "======================================="
echo " DWG Electrical Extractor — 环境安装"
echo "======================================="
echo ""

# 1. Check/install Homebrew
if ! command -v brew &>/dev/null; then
    echo -e "${YELLOW}⚠${NC} Homebrew 未安装，正在安装..."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
else
    echo -e "${GREEN}✓${NC} Homebrew: $(brew --version | head -1)"
fi

# 2. Install LibreDWG
if ! command -v dwggrep &>/dev/null; then
    echo -e "${YELLOW}⚠${NC} LibreDWG 未安装，正在通过 brew 安装..."
    brew install libredwg
else
    echo -e "${GREEN}✓${NC} LibreDWG (dwggrep): $(dwggrep --version 2>&1 | head -1 || echo 'installed')"
fi

# 3. Install Python deps
echo ""
echo "--- Python 依赖 ---"
pip3 install -r requirements.txt 2>&1 | tail -3
echo -e "${GREEN}✓${NC} Python packages installed"

# 4. Check wkhtmltopdf
if ! command -v wkhtmltopdf &>/dev/null; then
    echo -e "${YELLOW}⚠${NC} wkhtmltopdf 未安装，正在通过 brew 安装..."
    brew install wkhtmltopdf
else
    echo -e "${GREEN}✓${NC} wkhtmltopdf: $(wkhtmltopdf --version 2>&1 | head -1)"
fi

echo ""
echo "======================================="
echo -e " ${GREEN}✅ 环境安装完成！${NC}"
echo ""
echo " 使用方式："
echo "   python3 extract.py /path/to/drawing.dwg"
echo "======================================="
