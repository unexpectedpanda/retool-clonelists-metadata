> [!IMPORTANT]
> Retool is no longer maintained.
> [Read the thread](https://github.com/unexpectedpanda/retool/issues/337) for more
> information on what this means.

This repository is forked from
[retool-clonelists-metadata](https://github.com/unexpectedpanda/retool-clonelists-metadata)
and holds the data [oxyromon](https://github.com/alucryd/oxyromon) consumes: Retool's clone
lists, which `import-clone-lists` reads, and per-release annotations keyed by ROM SHA1,
which `import-metadata` reads. It also carries Retool's `metadata`, `mias` and
`retroachievements` files, and `config/internal-config.json`.

## Contributions

Contributions are accepted under the repository's [BSD 3-Clause License](LICENSE).

### Release annotations

Annotation files hold the per-release facts a DAT name doesn't carry: the languages a
release ships, verified in the game, and its refresh rate on systems with a video
standard. Contributions are welcome: read
[annotations/README.md](annotations/README.md) for the format and the rules, and open a
pull request, which CI validates against
[schema/annotations.schema.json](schema/annotations.schema.json).

### Clone lists

Contributions are welcome. Before submitting a pull request, make sure to read
[how clone lists work and should be structured](https://unexpectedpanda.github.io/retool/contribute-clone-lists/).
[Guidelines for pull requests](https://unexpectedpanda.github.io/retool/contribute-clone-lists-pull-request/)
can be found in the same section.

### MIA and RetroAchievements files

MIA and RetroAchievements files are pulled from external servers on a weekly basis, and
should not be manually updated. If the sources stop updating, then so will these files.

### Metadata files

Metadata files are auto-generated from the Redump and No-Intro databases, and shouldn't be
manually updated. The metadata is regenerated whenever I have time to refresh it.

The Redump files come from the [SQLite database export](https://redump.info/) with
[scripts/get_redump_metadata.py](scripts/get_redump_metadata.py). No DAT zips are needed:
the DAT game names are rebuilt from the database columns, including the filename sanitizer
rules and the language parenthetical, validated disc-id-by-disc-id against the current
Sony - PlayStation DAT.

```sh
uv run scripts/get_redump_metadata.py --db redump-discs.sqlite --system PSX
uv run scripts/get_redump_metadata.py --db redump-discs.sqlite --all
```

If there's an error in the metadata and you're sure that the metadata in this repository
isn't just out of date, don't submit a PR. Instead, report the issue upstream to the
relevant group:

#### No-Intro

1. Go to [Dat-o-matic](https://datomatic.no-intro.org/).

1. Select the system the title is on.

1. Do a search for the archive name of the title with the issue.

1. Click on the title's name to open its page.

1. Click **New ticket**, fill out the form, and then submit it.

#### Redump

Go to Redump's
[**General discussion** forum](https://forum.redump.info/viewforum.php?f=10), and request
the issue be fixed.
