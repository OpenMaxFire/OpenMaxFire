"""Check wiki/*.md offline and optionally stage a standalone GitHub Wiki copy.

    python -m tools.check_wiki
    PYTHONPATH=src python -m tools.check_wiki --counts
    python -m tools.check_wiki --export /path/to/new-directory

The wiki uses ATX headings and inline Markdown links. No Git or network access.
"""

import argparse
from functools import cache
from html import unescape
from os.path import normpath
from pathlib import Path
import re
import sys
from urllib.parse import quote, unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
GITHUB = "https://github.com/OpenMaxFire/OpenMaxFire"
RAW = "https://raw.githubusercontent.com/OpenMaxFire/OpenMaxFire/main"
HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(\S.*?)\s*$")
LINK = re.compile(
    r"`+[^`\n]*`+|"  # Preserve inline code.
    r"(?P<label>!?\[[^\]\n]*\])\((?P<url><[^>]+>|(?:[^()\n]|\([^()\n]*\))*)\)"
)


def lines(text: str):
    """Keep fenced examples unchanged, including any sample links or titles."""
    fence = ""
    for line in text.splitlines(keepends=True):
        if fence:
            if re.fullmatch(rf" {{0,3}}{fence[0]}{{{len(fence)},}}\s*", line):
                fence = ""
            yield line, False
        elif opening := re.match(r"^ {0,3}(`{3,}|~{3,})", line):
            fence = opening[1]
            yield line, False
        else:
            yield line, True


def headings(text: str) -> tuple[int, set[str]]:
    """GitHub lowercases, drops punctuation and numbers colliding headings."""
    anchors = set()
    titles = 0
    for line, prose in lines(text):
        if not prose:
            continue
        anchors.update(re.findall(r'<a\s+(?:id|name)=["\']([^"\']+)["\']', line))
        heading = HEADING.match(line)
        if not heading:
            continue
        titles += heading[1] == "#"
        label = re.sub(r"\s+#+$", "", heading[2]).strip()
        label = re.sub(r"\[([^\]]+)\]\([^)]+\)|<[^>]+>", r"\1", label)
        base = re.sub(r"[^\w -]", "", unescape(label).lower()).replace(" ", "-")
        slug = base
        number = 0
        while slug in anchors:
            number += 1
            slug = f"{base}-{number}"
        anchors.add(slug)
    return titles, anchors


def check(root: Path) -> dict[str, str]:
    """Validate relative links and prepare rewritten copies without writing them."""
    root = root.resolve()
    wiki = root / "wiki"
    pages = {p.name: p.read_text(encoding="utf-8") for p in sorted(wiki.glob("*.md"))}
    if "Home.md" not in pages:
        raise ValueError("Missing wiki/Home.md")
    errors = []
    # GitHub displays these shared elements on every page.
    shared = {"_Sidebar.md", "_Footer.md"}
    indexed = {"Home.md", *shared}
    exported = {}

    @cache
    def names(directory: Path) -> set[str]:
        return {entry.name for entry in directory.iterdir()}

    @cache
    def anchors(path: Path) -> set[str]:
        if path.parent == wiki and path.name in pages:
            titles, slugs = headings(pages[path.name])
            if path.name not in shared and titles != 1:
                errors.append(f"{path.name}: expected one H1, found {titles}")
            return slugs
        return headings(path.read_text(encoding="utf-8"))[1]

    def rewrite(match: re.Match) -> str:
        if match["url"] is None:  # Inline code span
            return match[0]
        url = match["url"].removeprefix("<").removesuffix(">")
        parts = urlsplit(url)
        if parts.scheme or parts.netloc:
            return match[0]
        location = f"{page}:{number}"
        target = Path(normpath(wiki / unquote(parts.path or page)))
        if (not url or not target.is_relative_to(root) or not target.exists()
                or not target.resolve().is_relative_to(root)):
            errors.append(f"{location}: missing or invalid target {url!r}")
            return match[0]
        # Check each component even when the filesystem ignores case.
        relative = target.relative_to(root)
        directory = root
        for component in relative.parts:
            if component not in names(directory):
                errors.append(f"{location}: wrong case in {url!r}")
                return match[0]
            directory /= component
        if parts.fragment and target.suffix == ".md" and unquote(parts.fragment) not in anchors(target):
            errors.append(f"{location}: unknown heading in {url!r}")
        image = match["label"].startswith("!")
        if target.parent == wiki and target.name in pages and not image:
            if page == "Home.md":
                indexed.add(target.name)
            address = f"{GITHUB}/wiki/{quote(target.stem.replace(' ', '-'))}"
        else:
            if image and not target.is_file():
                errors.append(f"{location}: expected image file {url!r}")
            kind = "tree" if target.is_dir() else "blob"
            base = RAW if image else f"{GITHUB}/{kind}/main"
            address = f"{base}/{quote(relative.as_posix())}"
        if parts.query:
            address += "?" + parts.query
        if parts.fragment:
            address += "#" + parts.fragment
        return f"{match['label']}({address})"

    for page, text in pages.items():
        anchors(wiki / page)
        output = []
        for number, (line, prose) in enumerate(lines(text), 1):
            output.append(LINK.sub(rewrite, line) if prose else line)
        exported[page] = "".join(output)
    for missing in sorted(pages.keys() - indexed):
        errors.append(f"{missing}: orphan page, add a link from Home.md")
    if errors:
        raise ValueError("\n".join(errors))
    return exported


def report_counts() -> None:
    """Reproduce the firmware table and inherited words in skipped positions."""
    from openmaxfire.firmware import FirmwareVariant
    from openmaxfire.firmware_catalog import validate_firmware_corpus
    from tools.omf_images import factory_application, stock_application

    catalog = validate_firmware_corpus(ROOT)
    updates = {}
    print("Catalog file | Mapped program words")
    for result in catalog.results:
        if not result.valid or result.image is None:
            raise ValueError(f"{result.entry.filename}: {', '.join(result.errors)}")
        words = result.image.program_words
        print(f"{result.entry.filename} | {len(words):,}")
        if result.entry.variant != FirmwareVariant.PICKIT:
            updates[result.entry.firmware_version] = words
    print("Application | Starting image | Logical words | Non-erased | Skipped | Non-erased in gaps")
    for version in ("2.02", "2.06", "2.70", "2.71"):
        for base, load in (("2.02", stock_application), ("2.06", factory_application)):
            if version == "2.02" and base == "2.06":
                continue
            app = load(version)
            used = sum(word != 0x3FFF for word in app)
            gaps = "- | -"
            if version in updates:
                skipped = set(range(len(app))) - updates[version].keys()
                gaps = f"{len(skipped)} | {sum(app[i] != 0x3FFF for i in skipped)}"
            print(f"{version} | {base} | {len(app):,} | {used:,} | {gaps}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the Wiki locally without publishing.")
    parser.add_argument("--counts", action="store_true", help="Reproduce firmware counts (PYTHONPATH=src)")
    parser.add_argument("--export", type=Path, metavar="DIRECTORY", help="Stage a Wiki in a new directory")
    args = parser.parse_args(argv)
    try:
        pages = check(ROOT)
        print(f"Checked {len(pages)} Markdown files under wiki/.")
        if args.counts:
            report_counts()
        if args.export:
            args.export.mkdir(parents=True, exist_ok=False)
            for name, text in pages.items():
                (args.export / name).write_text(text, encoding="utf-8", newline="\n")
            print(f"Staged GitHub Wiki files in {args.export}")
    except (OSError, ValueError, ImportError) as exc:
        print(f"check_wiki: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
