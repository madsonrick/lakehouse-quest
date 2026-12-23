"""Builds the .ipynb files. Edit the text here, then run: python tools/build_notebooks.py"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LOADER = '''# Run this cell first, and again whenever your session restarts.
import types
from pathlib import Path

_here = Path.cwd()
_file = next((p / "engine" / "quest.py" for p in [_here, *_here.parents] if (p / "engine" / "quest.py").exists()), None)
if _file is None:
    raise FileNotFoundError("I can't find engine/quest.py. Import the whole repository as a Git folder, not just this notebook.")
_engine = types.ModuleType("quest_engine")
exec(compile(_file.read_text(), str(_file), "exec"), _engine.__dict__)
quest = _engine.Quest(spark)
'''

SQL = "%sql\n-- Write your SQL here\n"
PY = "# Write your Python here\n"


def notebook(path, cells):
    out = []
    for i, (kind, text) in enumerate(cells):
        cell = {"cell_type": kind, "id": f"c{i:02d}", "metadata": {}, "source": text.strip("\n").splitlines(True)}
        if kind == "code":
            cell.update(execution_count=None, outputs=[])
        out.append(cell)
    nb = {"cells": out, "nbformat": 4, "nbformat_minor": 5,
          "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                       "language_info": {"name": "python"}}}
    (ROOT / path).write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n")


def phase(n, path, intro, missions, outro):
    cells = [("markdown", intro), ("code", LOADER + f"quest.start({n})")]
    for number, text, starter in missions:
        cells += [("markdown", f"## {number}\n{text.strip()}"), ("code", starter), ("code", f'quest.check("{number.split()[0]}")')]
    notebook(path, cells + [("markdown", outro), ("code", "quest.progress()")])


phase(0, "phases/phase_0_boarding.ipynb", """
# Phase 0: Boarding

Welcome to **Horizon Retail**. The last data engineer left on Friday, without a handover. You start today.

**How to play**
1. Read the brief.
2. Write your code in the empty cell and run it.
3. Run the `quest.check(...)` cell. It looks at what you built, not at how you wrote it.

Stuck? Run `quest.hint("0.1")`. There are three hints per mission. The first is free, the other two cost one star each.

Run cells one at a time. *Run all* skips the game.
""", [
    ("0.1 Sign the crew list", """
Everyone on the team signs in.

**Mission:** create a table called `crew` with one column, `name`, holding your name (or a nickname).

This one is on the house. Change the name and run it:
""", "%sql\nCREATE OR REPLACE TABLE crew AS SELECT 'your name' AS name\n"),
    ("0.2 The locked door", """
The office door needs a code, and nobody wrote it down. Well, almost nobody.

**Mission:** create a table called `door` with one column, `code`, holding the right code.

Ask for a hint in the cell below, then replace it with your SQL.
""", 'quest.hint("0.2")\n'),
    ("0.3 Where am I?", """
A **catalog** is a filing cabinet. A **schema** is a drawer inside it. A **table** is a folder in the drawer.
You always have one drawer open, and short names point there.

**Mission:** create a table called `coordinates` with one row and two columns, `catalog_name` and `schema_name`,
showing where you are now. Let SQL find out for you.
""", SQL),
    ("0.4 Save and load", """
Your session ends after a while without activity. Variables disappear. Tables, files and your save stay.

You can also carry your progress to another account with a save code.

**Mission:** run `quest.export_save()`, copy the code, and load it back with `quest.load_save("...")`.
""", "quest.export_save()\n"),
], """
### Next: `phase_1_territory`

Lost the session? Run the first code cell of the notebook again and carry on.
""")

phase(1, "phases/phase_1_territory.ipynb", """
# Phase 1: Territory

Your first task at Horizon Retail: give the store data a proper home.

You will create a schema, a volume, a table and a view, and learn which of them survive when you go home.
""", [
    ("1.1 Open a drawer", """
Loose tables in a shared drawer are how data gets lost. Every project gets its own schema.

**Mission:** create a schema called `horizon_quest_p1` in your catalog. The catalog name is printed above.
""", SQL),
    ("1.2 A place for files", """
Not everything is a table. CSV, JSON and images need a place too. In Unity Catalog, that place is a **volume**.

**Mission:** create a volume called `landing` in your new schema.
""", SQL),
    ("1.3 The first delivery", """
Operations sends the list of stores:

| store_id | city | region |
|---|---|---|
| 1 | Porto Alegre | south |
| 2 | Curitiba | south |
| 3 | Recife | northeast |
| 4 | Manaus | north |

**Mission:** write it as a CSV file called `stores.csv` in the `landing` volume, with a header line. Use Python.

The folder path is printed at the top, next to *Files*.
""", PY),
    ("1.4 From file to table", """
A file is only text. A table knows that `store_id` is a number.

**Mission:** create a table called `stores` with the same four rows. `store_id` must be a whole number type.
""", SQL),
    ("1.5 Leave a note", """
In six months nobody will remember what `region` means. Including you.

**Mission:** add a comment to the `stores` table and another to its `region` column.
""", SQL),
    ("1.6 A window that stays open", """
The sales manager only cares about the south, and wants to look at it every morning.

**Mission:** create a view called `south_stores` with only the stores in the south. It must still be there tomorrow.
""", SQL),
], "### Next: `phase_2_ingestion`")

phase(2, "phases/phase_2_ingestion.ipynb", """
# Phase 2: Ingestion

Files from the shops have been piling up in the `landing` volume, and they are not clean.

| Folder | What is inside |
|---|---|
| `sales/` | One CSV per month |
| `events/` | JSON from the website and the app |
| `returns/` | A CSV somebody edited by hand |

You will load them in four different ways and see what each one is good at. The folder path is printed below, next to *Files*.
""", [
    ("2.1 Load it all, even the mess", """
The first layer of a lakehouse is called **bronze**: data exactly as it arrived. No fixing, no removing duplicates.
What you do add is where each row came from.

**Mission:** load the CSV files in `sales/` into a table called `bronze_sales`. Keep every row and every column,
and add a column called `source_file` with the path of the original file.
""", SQL),
    ("2.2 COPY INTO", """
Rebuilding the whole table every day gets expensive. `COPY INTO` loads only files it has not seen before.

**Mission:** load `sales/` into a table called `sales_copy` using `COPY INTO`.
""", SQL),
    ("2.3 February arrives", """
Run `quest.deliver("february")` and a new file lands in the folder.

**Mission:** get February into `sales_copy` without loading January twice.
""", 'quest.deliver("february")\n'),
    ("2.4 Auto Loader", """
Website events arrive all day long. **Auto Loader** watches a folder as a stream and remembers what it has processed.

**Mission:** use Auto Loader to load the JSON files in `events/` into a table called `bronze_events`.

Keep its schema and checkpoint folders inside `landing`, but outside `events/`.
""", PY),
    ("2.5 Unpack the boxes", """
Look at `bronze_events`: one event can hold several items, packed inside a list.

**Mission:** create a table called `silver_events` with **one row per item** and the columns
`event_id`, `customer_id`, `sku` and `qty`. `qty` must be a whole number type.
""", SQL),
    ("2.6 Rescue mission", """
Somebody typed text into the amount column of `returns/`. A strict load would turn it into nulls, and nobody would notice.

**Mission:** load `returns/` into a table called `bronze_returns` with a numeric `amount`. Keep all rows,
and keep the values that do not fit in a column called `_rescued_data`.
""", SQL),
], """
### That is all for now

Phase 3, *Transformation*, is next on the roadmap. Run `quest.export_save()` to keep your progress.
""")

notebook("tests/autoplay.ipynb", [("markdown", """
# Autoplay: tests the game on a real workspace

For maintainers. Solves every mission with the reference solution, checking that each one **fails before** and **passes after**.
Then it rebuilds each phase from the save.

**This erases the tables of all game phases in this workspace.** Your save is put back at the end.
"""), ("code", LOADER), ("code", '''
import contextlib, copy, io, json, time

def silent(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        value = fn(*args)
    return value, out.getvalue().strip()[-300:]

original, report = copy.deepcopy(quest.state), {}
try:
    quest.state = _engine.new_save()
    for phase, info in _engine.PHASES.items():
        silent(quest.restart, phase)
        for m in info["missions"]:
            t = time.time()
            try:
                before, _ = silent(quest.check, m)
                silent(quest.play_solution, m)
                after, message = silent(quest.check, m)
                ok = after and not before
                report[m] = "PASS" if ok else f"FAIL before={before} after={after}: {message}"
            except Exception as e:
                report[m] = f"ERROR {type(e).__name__}: {str(e)[:300]}"
            print(m, report[m], f"({time.time() - t:.0f}s)")
        try:
            silent(quest.rebuild, phase)
            lost = [m for m in info["missions"] if not silent(quest.check, m)[0]]
            report[f"rebuild_{phase}"] = f"FAIL {lost}" if lost else "PASS"
        except Exception as e:
            report[f"rebuild_{phase}"] = f"ERROR {type(e).__name__}: {str(e)[:300]}"
        print("rebuild", phase, report[f"rebuild_{phase}"])
finally:
    quest.state = original
    quest._write_save()

print(json.dumps(report, indent=2))
''')])
print("Notebooks written.")
