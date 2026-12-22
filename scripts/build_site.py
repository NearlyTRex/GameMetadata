"""Build the collection's website: the pages JoyBox publishes, plus an index that links them.

JoyBox's publish_game_metadata_files writes one Published/<Category>.html table per category.
This copies Published/ into the site directory and adds index.html, which lists each category
with its game count per platform, counted from the published tables themselves.

Usage: python3 scripts/build_site.py [published_dir] [site_dir]
"""

import collections
import datetime
import html
import pathlib
import re
import shutil
import sys

# The second cell of each published table row holds the game's platform
ROW_PATTERN = re.compile(r"<tr>\s*<td>[^<]*</td>\s*<td>([^<]*)</td>", re.IGNORECASE)

# The palette the published pages use, so the index matches them
STYLE = """
body { background-color: #fdf6e3; color: #002b36; font-family: Arial, sans-serif; font-size: 14px;
       margin: 2em auto; max-width: 60em; padding: 0 1em; }
h1 { font-weight: normal; margin-bottom: 0.2em; }
h2 { font-weight: normal; margin-top: 1.6em; }
a { color: #268bd2; }
p.summary { color: #586e75; }
table { border-collapse: collapse; border-spacing: 0; }
th, td { border: 1px solid #93a1a1; padding: 2px 11px; text-align: left; }
th { background-color: #657b83; color: #fdf6e3; font-weight: normal; }
td.count, th.count { text-align: right; }
tr:nth-child(even) { background-color: #eee8d5; }
"""


def platform_counts(page_text):
    """How many games each platform has in one published category page."""
    return collections.Counter(html.unescape(match).strip() for match in ROW_PATTERN.findall(page_text))


def category_pages(published_dir):
    """The published category pages, by category name, in name order."""
    return {path.stem: path for path in sorted(published_dir.glob("*.html")) if path.stem != "index"}


def category_section(category, counts):
    """The index section for one category: a link to its page and a table of its platforms."""
    rows = "".join(
        f"<tr><td>{html.escape(platform)}</td><td class=\"count\">{count:,}</td></tr>\n"
        for platform, count in sorted(counts.items())
    )
    link = html.escape(f"{category}.html", quote=True)
    return (
        f"<h2><a href=\"{link}\">{html.escape(category)}</a> ({sum(counts.values()):,} games)</h2>\n"
        "<table>\n<thead><tr><th>Platform</th><th class=\"count\">Games</th></tr></thead>\n"
        f"<tbody>\n{rows}</tbody>\n</table>\n"
    )


def index_page(categories, built_on):
    """index.html for {category: platform counts}, dated built_on."""
    total = sum(sum(counts.values()) for counts in categories.values())
    platforms = sum(len(counts) for counts in categories.values())
    sections = "".join(category_section(name, counts) for name, counts in categories.items())
    return (
        "<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"<title>Game Collection</title>\n<style>{STYLE}</style>\n</head>\n<body>\n"
        "<h1>Game Collection</h1>\n"
        f"<p class=\"summary\">{total:,} games across {platforms} platforms. "
        f"Updated {built_on.isoformat()}.</p>\n"
        f"{sections}</body>\n</html>\n"
    )


def build_site(published_dir, site_dir, built_on):
    """Copy published_dir to site_dir and write its index.html; returns the category count."""
    pages = category_pages(published_dir)
    if not pages:
        raise ValueError(f"no category pages in {published_dir}")
    if site_dir.exists():
        shutil.rmtree(site_dir)
    shutil.copytree(published_dir, site_dir)
    categories = {
        name: platform_counts(path.read_text(encoding="utf-8")) for name, path in pages.items()
    }
    (site_dir / "index.html").write_text(index_page(categories, built_on), encoding="utf-8")
    return len(categories)


def main(argv):
    """Build the site from the arguments: the published directory, then the site directory."""
    published_dir = pathlib.Path(argv[1] if len(argv) > 1 else "Published")
    site_dir = pathlib.Path(argv[2] if len(argv) > 2 else "_site")
    count = build_site(published_dir, site_dir, datetime.date.today())
    print(f"Built {site_dir} with {count} category pages")


if __name__ == "__main__":
    main(sys.argv)
