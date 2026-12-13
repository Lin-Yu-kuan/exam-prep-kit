"""Convert Markdown (.md) files into standalone readable HTML using md-reader.html."""

import argparse
import json
from pathlib import Path
import sys

TEMPLATE_PATH = Path(__file__).resolve().parent / "md-reader.html"
EMBED_PLACEHOLDER = '<script id="embedded-data" type="application/json">null</script>'


def convert_markdown_to_html(md_path: Path, out_path: Path | None = None, template_path: Path = TEMPLATE_PATH) -> Path:
    """Embed a Markdown file into the offline reader template and write a standalone HTML file."""
    if not md_path.is_file():
        raise FileNotFoundError(f"找不到 Markdown 檔案：{md_path}")
    if not template_path.is_file():
        raise FileNotFoundError(f"找不到閱讀器模板：{template_path}")

    template = template_path.read_text(encoding="utf-8")
    if EMBED_PLACEHOLDER not in template:
        raise ValueError("模板缺少 embedded-data 嵌入點，無法打包。")

    md_content = md_path.read_text(encoding="utf-8")
    payload = json.dumps(
        {"filename": md_path.name, "content": md_content},
        ensure_ascii=False,
    ).replace("</", "<\\/")

    embedded_tag = f'<script id="embedded-data" type="application/json">{payload}</script>'
    result_html = template.replace(EMBED_PLACEHOLDER, embedded_tag, 1)

    target = out_path if out_path else md_path.with_suffix(".html")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(result_html, encoding="utf-8")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="將 .md 檔案轉換為可獨立開啟的高可讀性 HTML 閱讀器")
    parser.add_argument("input", help="來源 .md 檔案路徑")
    parser.add_argument("-o", "--output", help="輸出 .html 檔案路徑（預設與來源同目錄同名）")
    args = parser.parse_args(argv)

    md_path = Path(args.input).resolve()
    out_path = Path(args.output).resolve() if args.output else None
    result = convert_markdown_to_html(md_path, out_path)
    print(f"已產生：{result}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
