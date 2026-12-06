"""Check the static demo site before deploying: every local link and asset exists, the data parses.

    python scripts/check_site.py web

Links are resolved relative to each page, the same way the browser does under the
GitHub Pages base path (/rang-ai/), so an absolute link outside /rang-ai/ is reported as an error.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REF = re.compile(r"""(?:src|href)=["']([^"'#]+)""")
BASE = "/rang-ai/"
DATA_REF = re.compile(r"""["'](data/[\w./-]+\.json)["']""")


def main(root: Path) -> int:
    errors: list[str] = []
    pages = sorted(root.glob("*.html"))
    if not pages:
        errors.append(f"no HTML pages in {root}")
    for page in pages:
        text = page.read_text(encoding="utf-8")
        for ref in REF.findall(text):
            if re.match(r"^(https?:|mailto:|data:)", ref):
                continue
            if ref.startswith(BASE):  # absolute, but under the Pages base path (used by 404.html)
                target = (root / ref[len(BASE):].split("?")[0]).resolve()
            elif ref.startswith("/"):
                errors.append(f"{page.name}: absolute path {ref!r} breaks under the {BASE} base path")
                continue
            else:
                target = (page.parent / ref.split("?")[0]).resolve()
            if target.is_dir():
                target = target / "index.html"
            if not target.exists():
                errors.append(f"{page.name}: missing {ref}")
    for js in root.glob("assets/*.js"):
        for ref in DATA_REF.findall(js.read_text(encoding="utf-8")):
            path = root / ref
            if not path.exists():
                errors.append(f"{js.name}: missing {ref}")
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            n = len(data.get("answers", []))
            if n != data["meta"]["answers"]:
                errors.append(f"{ref}: {n} answers, meta says {data['meta']['answers']}")
            print(f"{ref}: {n} answers, {len(data['questions'])} questions")
    for e in errors:
        print("ERROR", e)
    print(f"checked {len(pages)} pages: {'OK' if not errors else f'{len(errors)} problem(s)'}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "web")))
