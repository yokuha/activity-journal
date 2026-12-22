# activity journal

This is a simple no-guarantee tool to create a journal of the notes of your own
intervals.icu activities.


# Installation

1. Download or clone this package from github.
2. Get your athlete ID and API key from the Developer settings at
   https://intervals.icu/settings and either set the environment variables
   `INTERVALS_ICU_ATHLETE_ID` and `INTERVALS_ICU_API_KEY`, use a `.env` file,
   or add this entry to your encrypted `~/.authinfo.gpg` file:

   ```text
   machine intervals.icu login your-athlete-id password your-api-key
   ```

   Use an editor or password manager that decrypts and re-encrypts authinfo
   files without leaving a plaintext copy behind. Set `IICU_AUTHINFO_FILE` if
   your encrypted authinfo file is stored elsewhere.
3. Run `pip install .` and you are set.

## Prerequisites

You'll obviously need access to an account at https://intervals.icu – preferably
your own or one of your client.

In addition, you need a current Python installation with common packages, see
`pyproject.toml` for details, and, only if you use the authinfo file, GnuPG (`gpg`).


# Archive

`iicu-journal archive all` saves your intervals.icu data as reproducible,
gzip-compressed JSON files in the archive directory: `./archive` by default
(relative to the current directory), or whatever you give with `--archive-dir`
or the environment variable `IICU_ARCHIVE_DIR` (a full path is fine). Each run
adds one line to a logbook, by default `<archive dir>/logbook.md`; use
`--logbook` or `IICU_LOGBOOK` to write into another Markdown file, e.g. the
README of a private data repository. The command is read-only on the server
and incremental: existing per-activity files are kept, and files of the last 30
days are fetched again because notes are often edited afterwards.

It saves the athlete profile and sport settings, gear (including components),
activities with details and intervals, the notes/messages of every activity,
calendar events (notes, races, holidays, injuries, ...), and wellness data.
Single parts are available as `archive activities|messages|events|athlete|gear|wellness`.
FIT/GPX files and per-second streams are not included.

The activity list is stored per month (`activities/YYYY-MM.json.gz`), so that
a git repository of the archive only gets the current month as a new file
version when you archive daily. An archive with the former single file
`activities.json.gz` still works; `iicu-journal archive migrate` converts it
offline (and is harmless to repeat).

Credentials are looked up in the environment variables
`INTERVALS_ICU_ATHLETE_ID` and `INTERVALS_ICU_API_KEY`, then in a `.env` file
(`--env`, or `./.env`), then in the encrypted authinfo file described
above. Keep your archive directory outside this repository or in a private
repository; it contains personal data.


# Usage

1. Archive your data: `iicu-journal archive all` (see above).
2. Create the journal: `iicu-journal create`. It writes
   `journal-<athlete-id>.md` to `--output-dir` (default: current directory)
   and, via `pandoc` and LaTeX, a PDF of it (`--no-pandoc` for Markdown only).
   The LaTeX installation must include the `twemojis` package so Unicode emoji
   can be embedded as color vector artwork. All activities, calendar notes
   (notes, races, holidays, injuries, sickness) and the notes/messages of every
   activity are included; use `-c` to include commutes and `-b`/`-e` to limit
   the date range. `-t/--type WeightTraining` (repeatable) and `--tag Kraft`
   restrict the journal to activities of that type or with that tag; the result
   gets its own file name (`journal-<id>-weighttraining.md`), and calendar notes
   are left out unless you add `--with-events`.
   An athlete section comes first (disable it with `--no-athlete`): location
   and time zone, FTP, LTHR, max heart rate and the custom fields of your sport
   settings (for example the Tymewear thresholds), power, heart rate and custom
   zones, and a table with the maximum bike FTP and the weight range per year.
3. Optional: `iicu-journal duplicates` lists activities that start and end at
   about the same time, `iicu-journal create -i` lists restricted or incomplete
   activities (for example from Strava) that need to be fixed or imported at the
   source before they can appear in the journal.

Personal settings live in an optional TOML file (`--config`, `IICU_JOURNAL_CONFIG`
or `<archive dir>/journal.toml`):

```toml
author = "Your Name"        # shown in the document
show_email = false          # print your profile e-mail address in the journal
athlete_sports = ["Ride", "Run"]   # sports shown in the athlete section
[name_aliases]              # display names of note authors
your-intervals-username = "JK"
```

Run any command with `-h` for all options.


# Strength sessions

Activities with structured exercises (the `strength` field in intervals.icu, e.g.
imported from Hevy or entered in intervals.icu) get a head with a muscle figure to
the right of title, date and link, a line with total weight (`kg_lifted`), effort
sets, number of exercises and sets, duration, RPE and calories, and a table of the sets of each
exercise (`kg × reps`, reps or seconds; warmup sets in italics; RPE, set types and
superset group). The description and notes follow below. `iicu-journal create -t
WeightTraining` gives a journal of these sessions only.

The figure colors each muscle group by its effort sets on a fixed scale from 0 to 4+
(same for all sessions): a normal, failure or drop set counts 1, a warmup set 0.1,
times 1 for the primary and 0.5 for the secondary muscles. Exercises whose name ends
in " links" or " rechts" count for that body side only; the front view shows the
right body side on the left, the back view the left side on the left. Values below
0.15 stay grey; hip flexors are counted in the total but not drawn. The figures are
written as SVG (used by the Markdown) and PDF (used by the PDF journal) to
`journal-<id>-figures/` next to the journal. They need the `strength` extra:
`pip install "iicu_activity_journal[strength]"` (matplotlib, cairosvg; without
cairosvg `rsvg-convert` is used). Without the extra, the journal has the numbers and
tables but no figures.

The `strength` field is part of the archived activity list and details. Sessions whose
exercises were added later in intervals.icu are only updated in the archive within
`--refresh-days` (30 by default); after adding older sessions, run e.g.
`iicu-journal archive all --refresh-days 90` (or `--force` for everything).

The muscle figure is based on the male figure of
[vue-human-muscle-anatomy](https://github.com/LucaWahlen/vue-human-muscle-anatomy)
1.1.0, Copyright (c) 2025 Luca Wahlen, MIT License (compatible with this program's
GPL-3.0-or-later; see `src/iicu_activity_journal/muscles/LICENSE-muscles.txt`). It
was converted once into the static template `muscles/muscles-male.svg` by
`tools/extract_muscle_svg.py` (needs `svgelements`).


# Gear evaluation

`iicu-journal gear` evaluates equipment from the archive:

* **Bikes**: kilometers and hours per bike as set on the activities in intervals.icu
  (`-b` limits the totals to a period).
* **Wheelsets and tyres**: from the `IICU-LRS` notes (one line per wheel:
  `VR|HR <wheelset> <tyre> <width>-<bead> <pressure> bar`). An `IICU-STAND` note
  (`Laufradsatz <name>: <km> km, <h> h`, `Reifen VR|HR <tyre> <size>: <km> km`)
  sets the state at the beginning of that day; later rides are added to it.
* **Chains**: waxing and changes found in `IICU-EQUIP` notes (`IICU-EQUIPMENT`, `IICU-BIKE`).
* **Hints**: soft plausibility rules and wheelset/bike combinations that differ from
  the usual one. They are hints only, wheelsets get swapped.

Wheelset names, tyre aliases and rules are personal and live in a `gear.toml` in the
archive directory (or `--gear-config`); see the docstring of `gearconfig.py` for the format.

# Further comments

If you have any ideas on how to improve `activity journal` please let me know
or, preferably, create a pull request for improvements.


## Requirements

Plotting L/R balance has further requirements, e.g., `matplotlib` and `scipy`.
However, as this functionality is now routinely available in intervals.icu I do
not want to impose these requirements on the general use of the activity
journal. If you want to use the `balance` command, install them with
`pip install "iicu_activity_journal[balance]"` and run
`iicu-journal balance -a <activity-id>`. For standard use, they are not needed.
