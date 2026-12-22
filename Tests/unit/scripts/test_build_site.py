"""The site builder copies the published pages and indexes them by category and platform."""

import datetime
import importlib.util
import pathlib

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[3] / "scripts" / "build_site.py"
SPEC = importlib.util.spec_from_file_location("build_site", SCRIPT)
build_site = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build_site)

BUILT_ON = datetime.date(2026, 12, 21)


def published_page(*rows):
    """A category page shaped like JoyBox's, with one table row per (platform, title)."""
    body = "".join(
        f"<tr>\n<td>{index}</td>\n<td>{platform}</td>\n<td>{title}</td>\n</tr>\n"
        for index, (platform, title) in enumerate(rows, start=1)
    )
    return (
        "<html><body><table class=\"sortable\">\n<thead>\n<tr>\n<th>ID</th>\n<th>Platform</th>\n"
        f"</tr>\n</thead>\n<tbody>\n{body}</tbody></table></body></html>"
    )


def test_platform_counts_counts_rows_by_platform():
    """Each body row counts once for its platform; the header row counts for nothing."""
    page = published_page(("Sony PSP", "A"), ("Sony PS3", "B"), ("Sony PSP", "C"))
    assert build_site.platform_counts(page) == {"Sony PSP": 2, "Sony PS3": 1}


def test_platform_counts_unescapes_platform_names():
    """Platform names are read as text, not markup."""
    assert build_site.platform_counts(published_page(("A &amp; B", "Game"))) == {"A & B": 1}


def test_index_page_links_each_category_with_totals():
    """The index links every category page and totals its games and platforms."""
    page = build_site.index_page(
        {"Nintendo": {"Nintendo DS": 2}, "Sony": {"Sony PSP": 1500, "Sony PS3": 1}}, BUILT_ON
    )
    assert "1,503 games across 3 platforms. Updated 2026-12-21." in page
    assert '<a href="Nintendo.html">Nintendo</a> (2 games)' in page
    assert '<tr><td>Sony PSP</td><td class="count">1,500</td></tr>' in page


def test_build_site_copies_pages_and_writes_index(tmp_path):
    """The site holds every published file plus an index built from the category pages."""
    published = tmp_path / "Published"
    (published / "lib").mkdir(parents=True)
    (published / "lib" / "sorttable.js").write_text("// sort", encoding="utf-8")
    (published / "Sony.html").write_text(published_page(("Sony PSP", "A")), encoding="utf-8")
    site = tmp_path / "_site"
    (site / "stale").mkdir(parents=True)
    assert build_site.build_site(published, site, BUILT_ON) == 1
    assert sorted(path.name for path in site.iterdir()) == ["Sony.html", "index.html", "lib"]
    assert (site / "lib" / "sorttable.js").read_text(encoding="utf-8") == "// sort"
    assert '<a href="Sony.html">Sony</a> (1 games)' in (site / "index.html").read_text(
        encoding="utf-8"
    )


def test_build_site_refuses_an_empty_published_dir(tmp_path):
    """With no category pages there is nothing to publish, so the build fails."""
    with pytest.raises(ValueError, match="no category pages"):
        build_site.build_site(tmp_path, tmp_path / "_site", BUILT_ON)


def test_main_builds_from_the_given_directories(tmp_path, capsys):
    """The command line names the published directory and the site directory."""
    published = tmp_path / "Published"
    published.mkdir()
    (published / "Other.html").write_text(published_page(("Arcade", "A")), encoding="utf-8")
    build_site.main(["build_site.py", str(published), str(tmp_path / "_site")])
    assert (tmp_path / "_site" / "index.html").is_file()
    assert "with 1 category pages" in capsys.readouterr().out
