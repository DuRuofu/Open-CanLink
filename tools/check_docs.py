"""Check local Markdown links, HTML navigation, images and heading fragments."""
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r'\]\(([^ )]+)\)|(?:href|srcset|src)="([^"]+)"')


def headings(path):
    text = path.read_text(encoding="utf-8")
    return {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
            for h in re.findall(r"^#+ (.+)", text, re.M)}


def main():
    paths = subprocess.check_output(["git", "ls-files", "-z", "--", "*.md"], cwd=ROOT)
    count = 0
    errors = []
    for name in paths.decode().split("\0"):
        if not name:
            continue
        source = ROOT / name
        fenced = False
        for n, line in enumerate(source.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith(("```", "~~~")):
                fenced = not fenced
                continue
            if fenced:
                continue
            for a, b in LINK.findall(line):
                url = urlsplit(a or b)
                if url.scheme or url.netloc:
                    continue
                count += 1
                target = (source.parent / unquote(url.path)).resolve() if url.path else source
                if not target.is_relative_to(ROOT) or not target.exists():
                    errors.append(f"{name}:{n}: missing {a or b}")
                elif url.fragment and target.suffix == ".md" and unquote(url.fragment) not in headings(target):
                    errors.append(f"{name}:{n}: missing heading {a or b}")
        if fenced:
            errors.append(f"{name}: unclosed code block")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Checked {count} local links")


if __name__ == "__main__":
    main()
