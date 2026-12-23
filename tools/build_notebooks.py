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
### Next: `phase_3_transformation`

Run `quest.export_save()` if you want a copy of your progress.
""")

phase(3, "phases/phase_3_transformation.ipynb", """
# Phase 3: Transformation

The files are in. Now the numbers do not add up: two people asked for total sales and got two different answers.

The game gives you these tables:

| Table | What is inside |
|---|---|
| `raw_orders` | Orders as they arrived. Every column is text |
| `stores` | All stores, including one that opened yesterday |
| `price_list` | Official price of each product |
| `price_updates` | Price changes that start today |
| `live_prices` | The prices the website is using right now |

Missions 3.1 to 3.5 build on each other.
""", [
    ("3.1 One language, please", """
Take a look at `raw_orders` first. `LAMP`, ` lamp ` and `lamp` are the same product, and one of the shops writes dates the other way round.

**Mission:** create `orders_typed` with the same columns and **all** the rows, but with proper types:
- `order_id`, `store_id`, `quantity`: whole numbers
- `price`: a number, NULL when missing
- `sale_date`: a date
- `updated_at`: a timestamp
- `product`: lowercase, no spaces around it
""", SQL),
    ("3.2 Seeing double", """
Some orders appear twice, because the shop corrected them later. Counting both is how the totals went wrong.

**Mission:** create `orders_unique` with one row per `order_id`, keeping the most recent version of each.
""", SQL),
    ("3.3 Missing price tags", """
Some orders came without a price. The official price is in `price_list`.

**Mission:** create `orders_priced` with every order, and these two columns:
- `price`: the price in the order, or the official one if it is missing
- `amount`: price times quantity

Do not lose any orders on the way. You will need `store_id`, `product` and `sale_date` later, so keep them too.
""", SQL),
    ("3.4 The Monday report", """
The director wants one table with sales by region. **Every** region, she said.

**Mission:** create `revenue_by_region` with the columns `region`, `orders` (how many) and `revenue`.
""", SQL),
    ("3.5 Best of the month", """
**Mission:** create `top_products` with the two best-selling products of each month, by revenue. Columns:
`month` (like `2026-01`), `product` and `position` (1 or 2).
""", SQL),
    ("3.6 New prices, all at once", """
`price_updates` has one price change, one new product and one that will no longer be sold. The website reads `live_prices`
all the time, so it must never see a half-finished update.

**Mission:** apply all three to `live_prices` with a single `MERGE`.
""", SQL),
], "### Next: `phase_4_time_machine`")

phase(4, "phases/phase_4_time_machine.ipynb", """
# Phase 4: Time machine

Monday, 8:02. According to the `inventory` table, Horizon Retail has nothing to sell. Zero lamps. Zero chairs. Zero everything.

Somebody ran something on Friday at 17:58 and went home.

| Table | What is inside |
|---|---|
| `inventory` | Stock per product. All zeros |
| `clicks` | Website clicks, saved in several small files |
""", [
    ("4.1 Read the logbook", """
Delta tables remember everything that was done to them.

**Mission:** find out which version of `inventory` broke it. Create a table called `culprit` with one row and one column,
`version`, holding that number.
""", SQL),
    ("4.2 One minute earlier", """
**Mission:** create `inventory_before` with the contents `inventory` had right before the accident.
""", SQL),
    ("4.3 Undo", """
**Mission:** bring `inventory` itself back to that version. No copying rows by hand.
""", SQL),
    ("4.4 Practise on a copy", """
Whoever did it was testing on the real table. Show them a better way.

**Mission:** clone `inventory` into `inventory_test`. Then set every stock to 0, only in the clone.
""", SQL),
    ("4.5 Never again", """
While you are here: last month the stock of lamps was -12 for two days.

**Mission:** make `inventory` refuse any negative `stock`.
""", SQL),
    ("4.6 Tidy shelves", """
`clicks` gets a new small file all the time, and everybody filters it by `store_id`. Reading it means opening every file.

**Mission:** cluster `clicks` by `store_id` and reorganise its files.
""", SQL),
], "### Next: `phase_7_the_vault`\n\nPhases 5 and 6 are still being built. Phase 7 does not depend on them.")

phase(7, "phases/phase_7_the_vault.ipynb", """
# Phase 7: The vault

An auditor is coming on Thursday. She has one question: *who can see what, and why?*

Right now the honest answer is "no idea".

| Table | What is inside |
|---|---|
| `stores` | The list of stores. Not a secret |
| `customers` | Names and emails. Very much a secret |
| `orders` | Sales by region |

`account users` is the group with everybody in your Databricks account. In a free account that is probably just you, and all the data is made up.
""", [
    ("7.1 Two locks, one door", """
Everybody may see the list of stores.

**Mission:** let the group `account users` read the table `stores`. Make sure they can also get into the schema.
""", SQL),
    ("7.2 Too generous", """
Somebody gave `account users` permission to **change** the `customers` table.

**Mission:** take that permission away.
""", SQL),
    ("7.3 Behind the mask", """
Only the group `hr_team` may see full emails. Everybody else, you included, should see `***@example.com`.

**Mission:** put a mask on the `email` column of `customers`. Do not change the data.
""", SQL),
    ("7.4 Mind your own region", """
The team that uses `orders` works for the south, and should only see the south.

**Mission:** put a row filter on `orders`, so that only rows from the region `south` are visible.
""", SQL),
    ("7.5 Label it", """
The auditor will ask where the personal data is. Do not make her search.

**Mission:** add a tag called `pii` to the `email` column of `customers`.
""", SQL),
    ("7.6 Share the answer, not the data", """
Marketing wants to know how many customers there are in each region. They do not need to know who they are.

**Mission:** create a view called `customers_by_region` with the columns `region` and `customers` (how many),
and let `account users` read it. They must not be able to read `customers` directly.
""", SQL),
], """
### That is all for now

Phases 5, 6 and 8 are on the way. Run `quest.export_save()` to keep your progress.
""")

LAB_SETUP = '''import base64, json, time, uuid
from datetime import timedelta
from databricks.sdk import WorkspaceClient
from databricks.sdk.service import jobs, pipelines, workspace

w = WorkspaceClient()
RUN = uuid.uuid4().hex[:6]
CATALOG = spark.sql("SELECT current_catalog()").first()[0]
SCHEMA = f"horizon_quest_lab_{RUN}"
FOLDER = f"/Workspace/Users/{w.current_user.me().user_name}/horizon_quest_lab_{RUN}"
RESULTS, CREATED = {}, {"jobs": [], "pipelines": []}

def check(name):
    def run(fn):
        start = time.time()
        try:
            status, detail = "PASS", fn()
        except Exception as e:
            status, detail = "FAIL", f"{type(e).__name__}: {str(e)[:500]}"
        RESULTS[name] = {"status": status, "seconds": round(time.time() - start), "detail": detail}
        print(f"[{status}] {name}: {detail}")
    return run

def upload(name, text):
    """Create a Python notebook in the lab folder."""
    w.workspace.import_(path=f"{FOLDER}/{name}", format=workspace.ImportFormat.SOURCE, language=workspace.Language.PYTHON,
                        content=base64.b64encode(text.encode()).decode(), overwrite=True)
    return f"{FOLDER}/{name}"

spark.sql(f"CREATE SCHEMA `{CATALOG}`.`{SCHEMA}`")
w.workspace.mkdirs(FOLDER)
print(SCHEMA, FOLDER)
'''

notebook("tests/lab_phases_5_6_8.ipynb", [("markdown", """
# Lab: what do phases 5, 6 and 8 need?

For maintainers. Finds out which pipeline, job and test features work on this account, before writing the missions.
**Run all**, wait (it can take 10 minutes or more), then copy the JSON at the end.

It creates its own schema, workspace folder, jobs and one pipeline, none of them scheduled, and deletes them in the last cell.
It does not touch the game or your save.
"""), ("code", LAB_SETUP), ("markdown", "## Phase 5: declarative pipeline"), ("code", '''
@check("pipeline_with_expectations")
def _():
    path = upload("pipeline_code", """# Databricks notebook source
import dlt

@dlt.table
def bronze():
    return spark.createDataFrame([(1, 10.0), (2, -5.0), (3, 7.5)], "id INT, amount DOUBLE")

@dlt.table
@dlt.expect_or_drop("positive_amount", "amount > 0")
def silver():
    return dlt.read("bronze")
""")
    p = w.pipelines.create(name=f"quest_lab_{RUN}", catalog=CATALOG, schema=SCHEMA, serverless=True, continuous=False,
                           libraries=[pipelines.PipelineLibrary(notebook=pipelines.NotebookLibrary(path=path))])
    CREATED["pipelines"].append(p.pipeline_id)
    update = w.pipelines.start_update(p.pipeline_id).update_id
    for _i in range(90):
        state = w.pipelines.get_update(p.pipeline_id, update).update.state.value
        if state in ("COMPLETED", "FAILED", "CANCELED"):
            break
        time.sleep(10)
    if state != "COMPLETED":
        errors = [e.message for e in w.pipelines.list_pipeline_events(p.pipeline_id, max_results=25) if e.level and e.level.value == "ERROR"]
        raise RuntimeError(f"{state}: {errors[:2]}")
    n = spark.table(f"`{CATALOG}`.`{SCHEMA}`.silver").count()
    assert n == 2, n
    return "bad row dropped by the expectation"

@check("pipeline_event_log")
def _():
    n = spark.sql(f"SELECT * FROM event_log('{CREATED['pipelines'][0]}') WHERE event_type = 'flow_progress'").count()
    return f"{n} flow_progress events"
'''), ("markdown", "## Phase 6: jobs"), ("code", '''
def describe(run):
    run = w.jobs.get_run(run.run_id)
    detail = run.status.termination_details if run.status else None
    return {"legacy_result": str(run.state.result_state) if run.state else None,
            "code": str(detail.code) if detail else None, "type": str(detail.type) if detail else None,
            "tasks": {t.task_key: str(t.state.result_state) if t.state else None for t in run.tasks or []}}

def wait(run_id, minutes=10):
    for _i in range(minutes * 12):
        run = w.jobs.get_run(run_id)
        if run.state and run.state.life_cycle_state.value in ("TERMINATED", "SKIPPED", "INTERNAL_ERROR"):
            return run
        time.sleep(5)
    raise TimeoutError("job still running")

def notebook_task(key, path, after=None):
    return jobs.Task(task_key=key, notebook_task=jobs.NotebookTask(notebook_path=path),
                     depends_on=[jobs.TaskDependency(task_key=after)] if after else None)

@check("condition_only_job")
def _():
    job = w.jobs.create(name=f"quest_lab_gate_{RUN}", tasks=[jobs.Task(task_key="gate",
        condition_task=jobs.ConditionTask(op=jobs.ConditionTaskOp.EQUAL_TO, left="1", right="1"))])
    CREATED["jobs"].append(job.job_id)
    return describe(wait(w.jobs.run_now(job_id=job.job_id).run_id))

@check("two_notebook_tasks_fail_and_repair")
def _():
    table = f"`{CATALOG}`.`{SCHEMA}`.job_input"
    first = upload("task_1", f"# Databricks notebook source\\nprint(spark.table('{table}').count())")
    second = upload("task_2", "# Databricks notebook source\\nprint('done')")
    job = w.jobs.create(name=f"quest_lab_tasks_{RUN}", tasks=[notebook_task("load", first), notebook_task("report", second, "load")])
    CREATED["jobs"].append(job.job_id)
    run = wait(w.jobs.run_now(job_id=job.job_id).run_id)          # fails: the table does not exist yet
    before = describe(run)
    spark.sql(f"CREATE TABLE {table} AS SELECT 1 AS id")
    w.jobs.repair_run(run_id=run.run_id, rerun_all_failed_tasks=True)
    time.sleep(10)
    return {"before": before, "after_repair": describe(wait(run.run_id))}
'''), ("markdown", "## Phase 8: tests"), ("code", '''
@check("pytest_available")
def _():
    import pytest
    return pytest.__version__

@check("run_pytest_from_notebook")
def _():
    import os, sys, tempfile, pytest
    folder = tempfile.mkdtemp()
    with open(f"{folder}/test_sample.py", "w") as f:
        f.write("def test_ok():\\n    assert 1 + 1 == 2\\n")
    sys.dont_write_bytecode = True
    code = pytest.main([folder, "-q", "-p", "no:cacheprovider"])
    assert code == 0, code
    return "OK"

@check("databricks_cli_in_notebook")
def _():
    import shutil
    return shutil.which("databricks") or "not installed"
'''), ("markdown", "## Report\n\nCopy the JSON below."), ("code", "print(json.dumps(RESULTS, indent=2, default=str))"),
    ("markdown", "## Clean up\n\nDeletes only what this lab created."), ("code", '''
for job_id in CREATED["jobs"]:
    w.jobs.delete(job_id=job_id)
for pipeline_id in CREATED["pipelines"]:
    w.pipelines.delete(pipeline_id=pipeline_id)
spark.sql(f"DROP SCHEMA IF EXISTS `{CATALOG}`.`{SCHEMA}` CASCADE")
w.workspace.delete(FOLDER, recursive=True)
print("Clean.")
''')])

notebook("tests/autoplay.ipynb", [("markdown", """
# Autoplay: tests the game on a real workspace

For maintainers. Solves every mission with the reference solution, checking that each one **fails before** and **passes after**.
Then it rebuilds each phase from the save.

**This erases the tables of every phase it tests in this workspace.** Your save is put back at the end.
"""), ("code", LOADER), ("code", '''
import contextlib, copy, io, json, time

def silent(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        value = fn(*args)
    return value, out.getvalue().strip()[-300:]

PHASES_TO_TEST = list(_engine.PHASES)      # or, for example, [3, 4, 7]

original, report = copy.deepcopy(quest.state), {}
try:
    quest.state = _engine.new_save()
    for phase in PHASES_TO_TEST:
        info = _engine.PHASES[phase]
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
