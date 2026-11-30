#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="${EXAM_PREP_KIT_INSTALL_DIR:-$HOME/.gemini/config/plugins/exam-prep-kit}"
TARBALL_URL="${EXAM_PREP_KIT_TARBALL_URL:-https://github.com/Lin-Yu-kuan/exam-prep-kit/archive/refs/heads/main.tar.gz}"
SKIP_PIP="${EXAM_PREP_KIT_SKIP_PIP:-0}"
PROFILE_PATH="$HOME/.gemini/exam-prep-profile.md"

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "[1/4] 正在下載最新版國考備考實戰套件 (exam-prep-kit)..."
ARCHIVE_FILE="$TMP_DIR/exam-prep-kit.tar.gz"
if [ -f "$TARBALL_URL" ]; then
  cp "$TARBALL_URL" "$ARCHIVE_FILE"
else
  curl -fsSL "$TARBALL_URL" -o "$ARCHIVE_FILE"
fi

echo "[2/4] 正在解壓並安裝至 Antigravity 插件目錄..."
EXTRACT_DIR="$TMP_DIR/extracted"
mkdir -p "$EXTRACT_DIR"
tar -xzf "$ARCHIVE_FILE" -C "$EXTRACT_DIR"

SOURCE_ROOT=""
if [ -f "$EXTRACT_DIR/plugin.json" ] && [ -d "$EXTRACT_DIR/skills" ]; then
  SOURCE_ROOT="$EXTRACT_DIR"
else
  for d in "$EXTRACT_DIR"/*; do
    if [ -d "$d" ] && [ -f "$d/plugin.json" ] && [ -d "$d/skills" ]; then
      SOURCE_ROOT="$d"
      break
    fi
  done
fi

if [ -z "$SOURCE_ROOT" ]; then
  echo "錯誤：下載的壓縮檔結構異常，找不到 plugin.json 或 skills 目錄，已保留原有設定未覆蓋。" >&2
  exit 1
fi

mkdir -p "$(dirname "$INSTALL_DIR")"
rm -rf "$INSTALL_DIR"
cp -R "$SOURCE_ROOT" "$INSTALL_DIR"

echo "[3/4] 正在檢查 Python 與 PDF 解析環境 (pypdf)..."
if [ "$SKIP_PIP" = "1" ]; then
  echo "      已略過 Python / pypdf 環境檢查 (EXAM_PREP_KIT_SKIP_PIP=1)。"
elif ! command -v python3 >/dev/null 2>&1; then
  echo "      提示：未偵測到 python3。知識地圖、申論解題與備考設定皆立即可用；若要使用選擇題 PDF 自動解析 (exam-forecast)，日後再安裝 Python 3 與 pypdf>=6,<7 即可。"
else
  if python3 -c "import pypdf" >/dev/null 2>&1; then
    echo "      已偵測到 pypdf，選擇題 PDF 解析環境就緒。"
  else
    echo "      未偵測到 pypdf，嘗試自動安裝 pypdf>=6,<7..."
    if python3 -m pip install --user "pypdf>=6,<7"; then
      echo "      pypdf 安裝完成！"
    else
      echo "      提示：自動安裝 pypdf 未成功（不影響套件主體安裝）。知識地圖、申論解題與備考設定皆立即可用；若需解析選擇題 PDF，請手動執行 pip3 install \"pypdf>=6,<7\"。"
    fi
  fi
fi

VERSION="unknown"
if command -v python3 >/dev/null 2>&1; then
  VERSION="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8")).get("version", "unknown"))' "$INSTALL_DIR/plugin.json" 2>/dev/null || echo "unknown")"
fi

echo "[4/4] 安裝完成！(exam-prep-kit v$VERSION)"
echo "      安裝路徑：$INSTALL_DIR"
echo "      個人設定檔保存於：$PROFILE_PATH（日後覆蓋更新不會洗掉）"
echo "      請打開 Antigravity（免重啟），直接輸入：「幫我設定我的個人備考檔案」即可開始使用！"
