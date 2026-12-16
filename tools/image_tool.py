"""Cross-repository offline image crop, resize & format tool launcher (pure Python stdlib)."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

TOOLS_DIR = Path(__file__).resolve().parent
WF_ROOT = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import tool_runtime  # noqa: E402

HTML_PATH = TOOLS_DIR / "image_tool.html"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Offline Image Crop & Resize Tool")
    parser.add_argument("--port", type=int, default=8787, help="Port to bind in GUI mode")
    parser.add_argument("--no-open", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args(argv)
    return tool_runtime.serve_tool(
        HTML_PATH,
        root_dir=WF_ROOT,
        title="Image Crop & Resize Tool",
        default_port=args.port,
        include_base_css=False,
        argv=["--no-open"] if args.no_open else [],
        guide_path=TOOLS_DIR / "guides" / "image_tool.md",
        version_targets={"tool": ["tools/image_tool.py", "tools/image_tool.html", "tools/image_tool_assets"]},
    )


if __name__ == "__main__":
    raise SystemExit(main())
