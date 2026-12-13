#!/usr/bin/env python

"""
Generate Retool metadata files from a Redump SQLite database.

The database is the one published at https://redump.info/ (the
`redump-discs.sqlite` export). For each disc the script rebuilds the exact
DAT game name and the `languages` and `localName` values, so no DAT zip is
needed as an input: the DAT name is fully derivable from the database
columns plus the filename sanitizer conventions below.

Rules, all validated disc-id-by-disc-id against the current
`Sony - PlayStation - Datfile (10987)` DAT (10987/10987 names):

- Game name: the title, then `(region list)`, then the language parenthetical
  when the disc carries two or more languages, then `(Disc N)`, then the disc
  title, then the file name suffix.
- Regions are listed in `regions.sort_order`, the language parenthetical in
  `languages.sort_order`, with the codes Title-cased (`en` becomes `En`);
  the `languages` array is alphabetically sorted instead.
- Every name part goes through the filename sanitizer: spaces normalised,
  `: ` to ` - `, ` / ` to ` & `, a lone `/`, `:` or `*` to `-`, dropped
  characters that filenames cannot hold, Latin accents stripped via NFD,
  and a small table of non-Latin letters spelled out (`α` to `Alpha`).
- `languages` is always written, as an empty list when the disc has none;
  `localName` only exists when the disc has a foreign title. Foreign titles
  of discs released in the Japanese region are widened to full-width, the
  Redump display convention for Japanese names.

Usage:
    uv run scripts/get_redump_metadata.py --db redump-discs.sqlite --system PSX
    uv run scripts/get_redump_metadata.py --db redump-discs.sqlite --all
"""

import argparse
import difflib
import json
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
METADATA_DIR = ROOT / "metadata"

# Characters a sanitized DAT name never contains.
DROP_CHARS = frozenset('?"\u00bf<>|\u00a1')

# Characters a sanitized DAT name spells out or replaces.
SANITIZE_MAP: dict[str, str] = {
    "/": "-",
    "\u00b7": "-",  # middle dot
    "*": "-",
    "\u03b1": "Alpha",
    "\u03bc": "Mu",
    "\u00bd": "1-2",
    "\u00b3": "^3",
    "\u00b2": "^2",
    "\u00b9": "^1",
    "\u00b0": "",
    "\u00df": "ss",
    "\u00e6": "ae",
    "\u00c6": "Ae",
    "\u00f8": "o",
    "\u00d8": "O",
    "\u00e5": "a",
    "\u00c5": "A",
    "\u0153": "oe",
    "\u0152": "Oe",
    "\u2019": "'",
    "\u2018": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": "-",
    "\u2014": "-",
    "\u2026": "...",
    "\u2122": "",
    "\u00ae": "",
    "\u20ac": "EUR",
    "\u00a3": "GBP",
    "\u00b1": "+-",
}


def sanitize(part: str) -> str:
    """
    Turn one database name part into its DAT-name spelling.

    Args:
        part (str): A title, disc title, or file name suffix.

    Returns:
        str: The part as a DAT file name holds it.
    """
    text = part.replace("\xa0", " ").replace(": ", " - ").replace(" / ", " & ")
    text = text.replace("/", "-").replace(":", "-")
    out: list[str] = []
    for ch in text:
        if ch in DROP_CHARS:
            continue
        mapped = SANITIZE_MAP.get(ch)
        if mapped is not None:
            out.append(mapped)
            continue
        if ord(ch) >= 128:
            decomposed = unicodedata.normalize("NFD", ch)
            base = "".join(c for c in decomposed if not unicodedata.combining(c))
            if base and base.isascii():
                out.append(base)
                continue
        out.append(ch)
    text = re.sub(r"  +", " ", "".join(out))
    return text.strip()


def fullwidth(text: str) -> str:
    """
    Widen ASCII letters, digits, punctuation, and spaces to full-width.

    Args:
        text (str): The foreign title.

    Returns:
        str: The title with ASCII widened; non-ASCII left alone.
    """
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if ch == " ":
            out.append("\u3000")
        elif 0x21 <= code <= 0x7E:
            out.append(chr(code + 0xFEE0))
        else:
            out.append(ch)
    return "".join(out)


def local_name(title_foreign: str, widen: bool) -> str:
    """
    Turn a database foreign title into the metadata localName.

    Args:
        title_foreign (str): The disc's foreign title.
        widen (bool): Whether the disc is a Japanese release, whose
            foreign titles Redump displays in full-width.

    Returns:
        str: The localName, full-width for Japanese releases.
    """
    text = title_foreign.replace(": ", " - ")
    text = re.sub(r"  +", " ", text)
    if widen:
        return fullwidth(text)
    return text


def ordered_map(db: sqlite3.Connection, sql: str) -> dict[int, list[str]]:
    """
    Run a (disc_id, value) query ordered by disc and sort order.

    Args:
        db (sqlite3.Connection): The Redump database.
        sql (str): A query yielding disc_id then value, in output order.

    Returns:
        dict[int, list[str]]: The values per disc, order preserved.
    """
    result: dict[int, list[str]] = {}
    for row in db.execute(sql):
        result.setdefault(int(row[0]), []).append(str(row[1]))
    return result


def build_name(
    title: str,
    regions: list[str],
    langs: list[str],
    disc_number: str | None,
    disc_title: str | None,
    suffix: str | None,
) -> str:
    """
    Assemble the DAT game name from the disc's database columns.

    Args:
        title (str): The disc title.
        regions (list[str]): Region names in regions.sort_order.
        langs (list[str]): Language codes in languages.sort_order.
        disc_number (str | None): The disc number, when multi-disc.
        disc_title (str | None): The disc title, when named.
        suffix (str | None): The file name suffix, when tagged.

    Returns:
        str: The DAT game name.
    """
    name = sanitize(title)
    if regions:
        name += " (" + ", ".join(regions) + ")"
    if len(langs) >= 2:
        name += " (" + ",".join(code.title() for code in langs) + ")"
    if disc_number:
        name += f" (Disc {disc_number})"
    if disc_title:
        name += " (" + sanitize(disc_title) + ")"
    if suffix:
        name += " (" + sanitize(suffix) + ")"
    return name


def metadata_filename(system_type: str, manufacturer: str, name: str) -> str:
    """
    Derive the metadata file name of a system.

    Args:
        system_type (str): The system type, non-empty for arcade boards.
        manufacturer (str): The system manufacturer.
        name (str): The system name.

    Returns:
        str: The metadata file name.
    """
    parts = [system_type, manufacturer, name]
    return " - ".join(p for p in parts if p) + " (Redump).json"


def generate_system(db: sqlite3.Connection, code: str) -> dict[str, dict[str, Any]]:
    """
    Build the metadata entries of one system.

    Args:
        db (sqlite3.Connection): The Redump database.
        code (str): The system code, such as `PSX`.

    Returns:
        dict[str, dict[str, Any]]: The entries keyed by DAT name, sorted.
    """
    langs = ordered_map(
        db,
        "SELECT dl.disc_id, dl.language_code FROM disc_languages dl "
        "JOIN languages l ON l.code = dl.language_code "
        "ORDER BY dl.disc_id, l.sort_order",
    )
    regions = ordered_map(
        db,
        "SELECT dr.disc_id, r.name FROM disc_regions dr "
        "JOIN regions r ON r.code = dr.region_code "
        "ORDER BY dr.disc_id, r.sort_order",
    )
    japanese = {
        int(row[0])
        for row in db.execute("SELECT disc_id FROM disc_regions WHERE region_code = 'jp'")
    }
    entries: dict[str, dict[str, Any]] = {}
    rows = db.execute(
        "SELECT id, title, title_foreign, disc_number, disc_title, filename_suffix "
        "FROM discs WHERE system_code = ?",
        (code,),
    )
    for row in rows:
        did = int(row[0])
        name = build_name(
            str(row[1]),
            regions.get(did, []),
            langs.get(did, []),
            None if row[3] is None else str(row[3]),
            None if row[4] is None else str(row[4]),
            None if row[5] is None else str(row[5]),
        )
        value: dict[str, Any] = {
            "languages": sorted(c.title() for c in langs.get(did, []))
        }
        if row[2]:
            value["localName"] = local_name(str(row[2]), did in japanese)
        entries[name] = value
    return dict(sorted(entries.items()))


def dump_entries(entries: dict[str, dict[str, Any]]) -> str:
    """
    Serialize entries the way the metadata files are stored.

    The files are tab-indented with the `languages` array kept inline,
    which `json.dumps` with an indent never does; expanding the arrays
    would rewrite every entry and hide the real differences in noise.

    Args:
        entries (dict[str, dict[str, Any]]): The entries keyed by DAT name.

    Returns:
        str: The file text, without a trailing newline.
    """
    if not entries:
        return "{}"
    names = list(entries)
    blocks: list[str] = []
    for name in names:
        value = entries[name]
        langs = f'\t\t"languages": {json.dumps(value["languages"])}'
        props: list[str] = []
        if "localName" in value:
            langs += ","
            local = json.dumps(str(value["localName"]), ensure_ascii=False)
            props.append(f"\t\t\"localName\": {local}")
        props.insert(0, langs)
        comma = "" if name == names[-1] else ","
        key = json.dumps(name, ensure_ascii=False)
        blocks.append(f"\t{key}: {{\n" + "\n".join(props) + f"\n\t}}{comma}")
    return "{\n" + "\n".join(blocks) + "\n}"


def resolve_target(system_type: str, manufacturer: str, name: str) -> Path:
    """
    Pick the metadata file to write, tracking an existing file's name.

    Args:
        system_type (str): The system type.
        manufacturer (str): The system manufacturer.
        name (str): The system name.

    Returns:
        Path: The file to write, in METADATA_DIR.
    """
    derived = metadata_filename(system_type, manufacturer, name)
    existing = sorted(p.name for p in METADATA_DIR.glob("* (Redump).json"))
    if derived in existing:
        return METADATA_DIR / derived
    near = difflib.get_close_matches(derived, existing, n=1, cutoff=0.6)
    if near:
        print(f"note: no file {derived!r}, closest is {near[0]!r}", file=sys.stderr)
    return METADATA_DIR / derived


def main() -> int:
    """
    Generate every requested system's metadata file.

    Returns:
        int: The process exit code.
    """
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[1] if __doc__ else None
    )
    parser.add_argument(
        "--db", required=True, type=Path, help="the Redump SQLite database"
    )
    parser.add_argument(
        "--system", action="append", default=[], help="system code, repeatable"
    )
    parser.add_argument("--all", action="store_true", help="every system in the database")
    parser.add_argument("--dry-run", action="store_true", help="report, write nothing")
    args = parser.parse_args()

    db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    if args.all:
        codes = [str(r[0]) for r in db.execute("SELECT code FROM systems ORDER BY code")]
    else:
        codes = args.system
    if not codes:
        print("give --system CODE (repeatable) or --all", file=sys.stderr)
        return 2

    for code in codes:
        row = db.execute(
            "SELECT type, manufacturer, name FROM systems WHERE code = ?", (code,)
        ).fetchone()
        if row is None:
            print(f"unknown system {code!r}", file=sys.stderr)
            return 2
        entries = generate_system(db, code)
        target = resolve_target(str(row[0]), str(row[1]), str(row[2]))
        with_lang = sum(1 for v in entries.values() if v["languages"])
        print(
            f"{code}: {len(entries)} entries, {with_lang} with languages -> {target.name}"
        )
        if not args.dry_run:
            target.write_text(dump_entries(entries) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
