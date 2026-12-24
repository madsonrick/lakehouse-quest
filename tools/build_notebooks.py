"""Builds the .ipynb files from the texts here and in lessons.py. Run: python tools/build_notebooks.py"""
import json
from pathlib import Path

from lessons import DRAWINGS, EXAM_NOTES, LESSONS, STUDY_MAP

ROOT = Path(__file__).resolve().parent.parent

LOADER = '''# Run this cell first, and again whenever your session restarts.
import types
from pathlib import Path

_here = Path.cwd()
_file = next((p / "engine" / "quest.py" for p in [_here, *_here.parents] if (p / "engine" / "quest.py").exists()), None)
if _file is None:
    raise FileNotFoundError("I can't find engine/quest.py. Import the whole repository as a Git folder, not just this notebook.")
_engine = types.ModuleType("quest_engine")
_engine.__file__ = str(_file)
exec(compile(_file.read_text(), str(_file), "exec"), _engine.__dict__)
quest = _engine.Quest(spark)
'''

SQL = "%sql\n-- Write your SQL here\n"
PY = "# Write your Python here\n"


def notebook(path, cells):
    (ROOT / path).parent.mkdir(exist_ok=True)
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


NOTES_TEXT = """
## For the exam: what the missions did not show

The certification exam is multiple choice. It does not ask you to type a command. It describes a situation, and asks **what to use, and why**.
So this part is about choosing. If you are not studying for the exam, you can skip it.
"""

QUIZ_TEXT = """
## What do you remember?

Five questions about the missions of this phase, if you like. They are in the style of the certification exam, and do not change your stars.
Run the first cell, and write your answers in the second one, like `quest.answer("1b 2c 3a 4d 5b")`.
"""


def phase(n, path, intro, missions, outro):
    if n in DRAWINGS:
        intro = intro.rstrip() + "\n\n```\n" + DRAWINGS[n].strip("\n") + "\n```\n"
    cells = [("markdown", intro), ("code", LOADER + f"quest.start({n})")]
    for title, text, starter in missions:
        number = title.split()[0]
        story, _, task = text.strip().partition("**Mission:**")
        starters = starter if isinstance(starter, list) else [starter]
        lesson = f"### Learn\n{LESSONS[number].strip()}" if n != 13 else f"*Stuck? {LESSONS[number].strip()}*"
        cells += [("markdown", f"## {title}\n{story.strip()}\n\n{lesson}"),
                  ("markdown", f"### Your turn\n**Mission {number}:** {task.strip()}"),
                  *[("code", s) for s in starters], ("code", f'quest.check("{number}")')]
    cells.append(("code", "quest.progress()"))
    if n in EXAM_NOTES:
        cells += [("markdown", NOTES_TEXT), *[("markdown", note) for note in EXAM_NOTES[n]],
                  ("markdown", QUIZ_TEXT), ("code", f"quest.quiz({n})"), ("code", 'quest.answer("")')]
    notebook(path, cells + [("markdown", outro)])


phase(0, "phases/phase_0_boarding.ipynb", """
# Phase 0: Boarding

Welcome to **Horizon Retail**. The last data engineer left on Friday, without a handover. You start today.

**How to play**
1. Read the story, and then **Learn**: one idea, explained in about a minute, with an example.
2. In **Your turn**, write your code in the empty cell and run it.
3. Run the `quest.check(...)` cell. It looks at what you built, not at how you wrote it.

The examples come from a coffee shop next door. They are there to be read: their tables do not exist, so running them gives an error.
Already know the subject? Go straight to **Your turn**.

Stuck? Run `quest.hint("0.1")`. There are three hints per mission. The first is free, the other two cost one star each.

Run cells one at a time. *Run all* skips the game.

**Two languages in one notebook**

The cells of this notebook are Python, and that is why `quest.check(...)` works. To write SQL, the **first line** of the cell must be `%sql`:

```
%sql
-- this is a comment in SQL
SELECT 1
```

In a Python cell, comments start with `#`. If a cell with SQL gives you a syntax error, look for a missing `%sql`, or for something written above it.
""", [
    ("0.1 Sign the crew list", """
Everyone on the team signs in.

**Mission:** create a table called `crew` with one column, `name`, holding your name (or a nickname).

This one is on the house. Change the name and run it:
""", "%sql\nCREATE OR REPLACE TABLE crew AS SELECT 'your name' AS name\n"),
    ("0.2 The locked door", """
The office door needs a code, and nobody wrote it down. Well, almost nobody.

**Mission:** create a table called `door` with one column, `code`, holding the right code.

Ask for a hint in the first cell below. Then write your SQL in the second one.
""", ['quest.hint("0.2")\n', SQL]),
    ("0.3 Where am I?", """
The office is large, and all the doors look the same.

**Mission:** create a table called `coordinates` with one row and two columns, `catalog_name` and `schema_name`,
showing where you are now. Do not type the names: let SQL find out for you.
""", SQL),
    ("0.4 Save and load", """
It is almost lunch time. What will still be here when you come back?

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
The shops send files, and so far they arrive by e-mail. Three people have the list of stores, in three versions.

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
    ("1.7 Before somebody cleans up", """
On Fridays, somebody deletes old files to save space. Your `stores.csv` is the only copy.

**Mission:** copy it into a folder called `backup`, inside `landing`. The original stays where it is.

Then list the folder, to be sure.
""", PY),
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
The sales files are a mess. The first idea is to clean them right away. Resist it.

**Mission:** load the CSV files in `sales/` into a table called `bronze_sales`. Keep every row and every column,
and add a column called `source_file` with the path of the original file.
""", SQL),
    ("2.2 COPY INTO", """
Your table from the last mission is rebuilt from zero every time. With two years of files, that will take all night.

**Mission:** load `sales/` into a table called `sales_copy` using `COPY INTO`.
""", SQL),
    ("2.3 February arrives", """
A month has passed, and there is another file on the way.

**Mission:** run `quest.deliver("february")`, and a new file lands in the folder. Get February into `sales_copy` without loading January twice.
""", 'quest.deliver("february")\n'),
    ("2.4 Auto Loader", """
The website never sleeps, and it writes a new file with events every few minutes.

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
    ("2.7 A column nobody announced", """
The loyalty club sends a file every week, in the folder `loyalty/`. Next week, there will be one more column. They will forget to tell you.

**Mission:**
1. Load `loyalty/` into a table called `bronze_loyalty`, with Auto Loader
2. Run `quest.deliver("coupons")`: the next file arrives
3. Load again, until the table has the rows of both files and the column `coupon`

The files are CSV. Auto Loader reads their first line as the header.
""", PY),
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
Before you fix anything, find out what happened.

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
], "### Next: `phase_5_assembly_line`")

phase(7, "phases/phase_7_the_vault.ipynb", """
# Phase 7: The vault

An auditor is coming on Thursday. She has one question: *who can see what, and why?*

Right now the honest answer is "no idea".

| Table | What is inside |
|---|---|
| `stores` | The list of stores. Not a secret |
| `customers` | Names and emails. Very much a secret |
| `orders` | Sales by region |
| `suppliers`, `employees` | Names and phone numbers |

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
    ("7.7 The official label", """
The auditor is happy with `customers`. Then she turns the page: "And the phone numbers? And next year's tables?"

You cannot put a mask on a table that does not exist yet. But you can start with a label that everybody uses in the same way.

**Mission:** create a **governed** tag called `horizon_quest_private`, and put it on the column `phone` of `suppliers` and of `employees`.

A new governed tag can take half a minute to be known everywhere.
""", PY),
    ("7.8 One rule for all of them", """
Two tables today. Three hundred next year.

**Mission:** hide the phone numbers of both tables with **one policy** on the schema `horizon_quest_p7`, for `account users`. It should find the columns by the tag `horizon_quest_private`.

What people see instead is up to you, as long as it is not the number. The game will also create a new table with the same tag, to see if your rule covers it.
""", SQL),
], """
### Next: `phase_8_delivery`
""")

PIPE = 'quest.pipeline("""\n-- Write your pipeline here\n""")\n'
JOBS = "from databricks.sdk import WorkspaceClient\nfrom databricks.sdk.service import jobs\n\nw = WorkspaceClient()\n# Write your Python here, or use the Jobs & Pipelines screen\n"

phase(5, "phases/phase_5_assembly_line.ipynb", """
# Phase 5: Assembly line

Until now, every new file meant running your queries again, in the right order. With three tables, that is annoying. With three hundred, it is a job nobody wants.

A **declarative pipeline** turns that around. You describe the tables you want, and Databricks works out the order, what is new and what to update.

**How this phase works**
- Write the whole pipeline as SQL inside `quest.pipeline(...)`. The game saves it, runs it and tells you how it went. Each run takes about a minute.
- The code you send **replaces** the previous one, so from one mission to the next, **keep what you had and add to it**.
- You can see the pipeline drawn on the screen: open **Jobs & Pipelines** and look for `horizon_quest_p5`.

The new orders are in the folder `orders/`, inside the path printed below. A table called `stores` is there too.
""", [
    ("5.1 The first belt", """
**Mission:** make a pipeline with a **streaming table** called `bronze_orders` that reads the CSV files in `orders/`.
""", PIPE),
    ("5.2 Quality gate", """
Some orders have a price of zero, or less. Nobody pays you to take a lamp home.

**Mission:** add a **materialized view** called `silver_orders`, reading from `bronze_orders`, with a rule that drops those rows.
Use a quality rule, so that the pipeline counts them.
""", PIPE),
    ("5.3 The reject box", """
Dropping bad rows is fine. Losing them is not: somebody has to call the shop.

**Mission:** add `quarantine_orders`, a materialized view with exactly the rows that `silver_orders` refuses.
""", PIPE),
    ("5.4 End of the line", """
**Mission:** add `gold_revenue`, a materialized view with the columns `region` and `revenue` (price times quantity), using only the good orders.
""", PIPE),
    ("5.5 Day two", """
Tomorrow has come, and with it another file.

**Mission:** run `quest.deliver("day_2")` and bring all four tables up to date.
""", 'quest.deliver("day_2")\n'),
], "### Next: `phase_6_autopilot`")

phase(6, "phases/phase_6_autopilot.ipynb", """
# Phase 6: Autopilot

The director wants her report on her desk at eight in the morning. You want to be asleep at two.

Both are possible. That is what **jobs** are for.

The game has put two notebooks in the folder printed below:

| Notebook | What it does |
|---|---|
| `load_sales` | Converts the sales of the day to dollars |
| `build_report` | Makes the report, using the result of `load_sales` |

You can solve this phase on the **Jobs & Pipelines** screen, in Python, or with a bit of both. The game looks at the job, not at how you made it.
""", [
    ("6.1 The night shift", """
**Mission:** create a job called `horizon_quest_nightly` with one task, called `load`, that runs the notebook `load_sales`.
""", JOBS),
    ("6.2 One after the other", """
**Mission:** add a second task to the same job, called `report`, that runs `build_report`, but only after `load` has finished.
""", JOBS),
    ("6.3 It broke", """
**Mission:** run the job and wait for it to finish, which takes about a minute. It will fail. That is not your fault.

Find the task that caused the problem, and write its name in a table called `incident`, with one row and one column, `task`.
""", JOBS),
    ("6.4 Repair, do not repeat", """
**Mission:** read the error message of that task and fix what is missing. Then make **the same run** finish, without starting a new one.
""", JOBS),
    ("6.5 Try again before you wake me", """
Sometimes the problem is just the network, and it goes away in a minute.

**Mission:** make the task `load` try again by itself when it fails. Keep the rest of the job as it is.
""", JOBS),
    ("6.6 Two in the morning", """
**Mission:** schedule the job for every day at 2:00, in your time zone. Then leave the schedule **paused**, so the game does not spend your free quota every night.
""", JOBS),
], "### Next: `phase_7_the_vault`")

phase(8, "phases/phase_8_delivery.ipynb", """
# Phase 8: Delivery

A new developer starts on Monday. She will ask where the code is, how she can test it, and how it gets to production.

"In my notebook", "you run it and see" and "I click on things" are not the answers you want to give.

In this phase you write **files**, in the folder printed below. From Python, that is `with open("...", "w") as f:`.
You can also open the folder in the workspace and use the editor.
""", [
    ("8.1 Out of the notebook", """
The rule for discounts has been copied into eleven notebooks. In three of them, it is wrong.

**Mission:** write a file called `discounts.py` with a function `final_price(price, percent)` that
- returns the price after the discount, rounded to two decimal places
- raises `ValueError` when `percent` is below 0 or above 100
""", PY),
    ("8.2 Prove it", """
It works today. Will it still work after somebody "improves" it?

**Mission:** write `test_discounts.py` with at least three tests for `final_price`, using `pytest`.

The game will break the function in three different ways. Your tests have to notice every time.
""", PY),
    ("8.3 Two worlds", """
The new developer wants to try things out. You would rather she did not do it in production.

**Mission:** write `databricks.yml` with
- a name for the bundle
- a target called `dev`, in development mode, which is the default
- a target called `prod`, in production mode
""", PY),
    ("8.4 The job as code", """
In phase 6 you made a job by hand. If somebody deletes it, it is gone.

**Mission:** add a job to `databricks.yml` that runs the file `nightly_report.py`, which is already in the folder. Keep what you had.

The game checks the file. It does not deploy anything.
""", PY),
], """
### You made it

Files in, tables out, checked, scheduled, protected and written down. Not bad for a first week.

Run `quest.export_save()` to keep your progress, and tell me what you thought: [open an issue](https://github.com/madsonrick/lakehouse-quest/issues).

**Going for the certification?** Two more phases are waiting: `phase_9_second_language` and `phase_10_cold_cases`.
""")

phase(9, "phases/phase_9_second_language.ipynb", """
# Phase 9: Second language

Horizon Retail bought a small chain with a loyalty club. Their data team wrote everything in Python, and leaves at the end of the month.
You know how to do this in SQL. Now you need to say it in **PySpark**.

The game gives you these tables:

| Table | What is inside |
|---|---|
| `signups` | The sign-up form of the club. Every column is text, and some people sent it twice |
| `visits_north` | Visits to the shops in the north |
| `visits_south` | The same for the south, with one more column, and in another order |

The game only looks at the tables, so it cannot tell if you used SQL. But the certification exam shows Python too, so try it here.

Most of these missions build on each other.
""", [
    ("9.1 Same question, other words", """
The marketing team wants to thank the big spenders of the north.

**Mission:** from `visits_north`, create `big_visits` with the visits of **more than 100**, and only the columns `visit_id`, `member_id` and `spent`.
""", PY),
    ("9.2 Handwriting", """
People filled in the form as they pleased: ` ANA SOUZA`, `ana souza`. Dates are day first. And under *points*, somebody wrote "none".

**Mission:** from `signups`, create `members_clean` with **all** the rows and the same columns:
- `member_id`: a whole number
- `full_name`: like `Ana Souza`, with no spaces around it
- `joined`: a date
- `points`: a whole number, NULL when it is not one
""", PY),
    ("9.3 Signed up twice", """
Some people pressed the button twice. They would get the birthday gift twice, too.

**Mission:** from `members_clean`, create `members` with one row per `member_id`. People with no points should have 0.
""", PY),
    ("9.4 Two shops, one table", """
Look at the columns of `visits_north` and `visits_south`. They are almost the same. Almost.

**Mission:** create `visits` with the rows of both, all the columns, and a new one called `region`, with `north` or `south`.
""", PY),
    ("9.5 Who are these people?", """
The total of visits is higher than it should be. Somebody has been using cards that do not exist.

**Mission:** create `unknown_visits` with the visits whose `member_id` is not in `members`.
""", PY),
    ("9.6 Three numbers per region", """
The director has two minutes. She wants to compare the regions.

**Mission:** from `visits`, create `region_report` with one row per region:
- `visits`: how many
- `members`: how many different `member_id`
- `average_spent`: the average of `spent`, with two decimal places
""", PY),
    ("9.7 Last seen", """
Who has not come back for a while? To find out, you need the last visit of each one.

**Mission:** from `visits`, create `last_visits` with the most recent visit of each `member_id`. Keep `visit_date` and `spent`.
""", PY),
], """
### Next: `phase_10_cold_cases`

You solve old problems by reading the clues.
""")

phase(10, "phases/phase_10_cold_cases.ipynb", """
# Phase 10: Cold cases

In the last drawer of the desk, there is a folder: *"Slow. Broken. No idea why."* Six cases that nobody solved.

Databricks shows clues like these on the screen, in the **Spark UI**, in the list of runs and in the event log of a cluster. Free Edition has only serverless compute,
so there is no Spark UI and there are no clusters to look at. Here, the game puts the same kind of numbers into tables, and you investigate with SQL. They were made up for this phase.

| Table | What is inside |
|---|---|
| `stage_tasks` | One row per task: how long it took, how much it read, how much it spilled |
| `joins` | Six joins, with the size of each table in MB |
| `job_history` | Minutes of each task of a job, for 20 days |
| `cluster_events` | What happened to three clusters that did not start |
| `causes`, `cases`, `treatments` | For the last two missions |

There is nothing to fix here. You find the cause and write it down.
""", [
    ("10.1 The one that never ends", """
"It gets to 99% in a minute, and then stays there for a very long time."

**Mission:** in `stage_tasks`, find the stage with **skew**. Create `skewed_stage` with one row and one column, `stage_id`.
""", SQL),
    ("10.2 No room on the desk", """
"This one works. It just takes forever, and nobody knows what it is doing with the disk."

**Mission:** find the stage in which **most of the tasks** spill to disk. Create `spilling_stage` with one row and one column, `stage_id`.
""", SQL),
    ("10.3 Send the small one", """
"We bought a faster network, and the joins are still slow."

**Mission:** in `joins`, find the ones with a table of **10 MB or less**. Create `broadcast_list` with `join_id` and `small_table`, the name of the table to copy to every machine.
""", SQL),
    ("10.4 It used to take 40 minutes", """
"The job was never fast, but this month it is much worse. Nobody changed anything." Somebody always did.

**Mission:** in `job_history`, find the task that got slower **and stayed that way**. Create `slowdown` with one row: `task_key` and `since`, the date of its first slow day.
""", SQL),
    ("10.5 It will not start", """
Three teams, three clusters, and the same message: "It does not work."

**Mission:** read `cluster_events`, and create `cluster_causes` with one row per `cluster` and its `cause`. Use the words in the table `causes`.
""", ["%sql\nSELECT * FROM cluster_events ORDER BY cluster, step\n", SQL]),
    ("10.6 The right medicine", """
The last page of the folder has six symptoms, and somebody's note: "Buy bigger machines?"

**Mission:** create `prescriptions` with one row per `case_id` and the best `treatment` for it. Use the words in the table `treatments`. One of them is not needed.
""", ["%sql\nSELECT * FROM cases ORDER BY case_id\n", "%sql\nSELECT * FROM treatments\n", SQL]),
], """
### Next: `phase_11_crossroads`

Jobs that can decide.
""")

phase(11, "phases/phase_11_crossroads.ipynb", """
# Phase 11: Crossroads

The nightly job works. But on days without orders, it fails. For each region, somebody made a copy of it. And it leaves a table behind whenever something goes wrong.

You will build one job that can decide. This is phase 6 again, with more turns, so play that one first.

The game has put four notebooks in the folder printed below. Open them: they are short.

| Notebook | What it does |
|---|---|
| `count_new` | Counts the orders of the day, and writes two task values: `new_rows` and `regions` |
| `load_orders` | Puts the orders of the day in a work table |
| `region_report` | Makes the report of one region. It needs a parameter called `region` |
| `clean_up` | Removes the work table |

The orders are in the table `arrivals`. On `day_1` there are twelve. On `day_2`, none.

You can use the **Jobs & Pipelines** screen, Python, or both. The game looks at the job, not at how you made it. In Python, `w.jobs.update` replaces the whole list of tasks,
so always send all of them.
""", [
    ("11.1 One job, any day", """
Somebody needs the orders of last Tuesday. The old job only knows today.

**Mission:** create a job called `horizon_quest_smart` with
- a **job** parameter called `day`, with the default `day_1`
- a task called `count_new`, which runs the notebook `count_new`
""", JOBS),
    ("11.2 Is there anything to do?", """
Sunday, no orders. The job fails, and somebody gets a call.

**Mission:** add two tasks:
- `any_new`, an If/else condition: is `new_rows`, from `count_new`, greater than 0?
- `load_orders`, which runs the notebook `load_orders`, only when the answer is **true**
""", JOBS),
    ("11.3 One task, many regions", """
Three regions, three copies of the same task. A fourth region opens in May.

**Mission:** add a For each task called `each_region`, after `load_orders`. It repeats the notebook `region_report` for every item of the task value `regions`, at least two at a time.
Each round gives its item to the parameter `region`.
""", JOBS),
    ("11.4 Whatever happens", """
When a report fails, the work table stays there, and the next day starts with old data.

**Mission:** add a task called `clean_up`, after `each_region`, that runs the notebook `clean_up` **even if a report failed**.
""", JOBS),
    ("11.5 Dress rehearsal", """
On paper, it is perfect. So was the last one.

**Mission:** run the job twice, once with `day_1` and once with `day_2`, and wait until both have finished. It takes a few minutes.
""", JOBS),
    ("11.6 Do not look at the clock", """
The orders arrive at two, or at four, or at six. No schedule is right.

**Mission:** make the job start when the table `arrivals` is updated. Leave the trigger **paused**, so the game does not spend your free quota.
""", JOBS),
], """
### Next: `phase_12_launch`

The last step: your work leaves the notebook.
""")

phase(12, "phases/phase_12_launch.ipynb", """
# Phase 12: Launch

In phase 8, you wrote a `databricks.yml`, and nobody ever deployed it. Today is the day.

The game has put a small bundle in the folder printed below, `my_bundle`. It has two files: `databricks.yml` and `greet.py`, which prints a message. The bundle has problems. Of course it does.

**This phase is different.** Databricks does not allow a notebook to use its command line, so you will deploy yourself, and the game looks at what appears. There are two ways:

- **The screen:** open `databricks.yml` in the workspace and look for the **Deployments** icon
- **The web terminal:** a black window where you type commands. The first one is `cd`, with the folder printed below

Play phase 8 first.
""", [
    ("12.1 Before it leaves the harbour", """
The person who wrote this bundle was in a hurry. It does not even pass the first test.

**Mission:** find and fix the two problems in `databricks.yml`:
- it runs a file that does not exist
- when nobody says which target, there is no answer. It should be `dev`

You can edit the file on the screen, or write it from Python.
""", PY),
    ("12.2 One file, two voices", """
Last year, somebody sent "Hello, test test 123" to the director.

**Mission:** add a variable called `message`, and use it as the parameter of the task, in place of `"Hello"`:
- by default: `This is a test`
- in the target `prod`: `Good morning, director`
""", PY),
    ("12.3 Launch", """
Everybody is looking at you.

**Mission:** deploy the bundle to `dev`, and run its job once.
""", "# This one is not done here. Deploy, run the job, and come back to check.\n"),
    ("12.4 Somebody clicked", """
You go for a coffee. When you come back, something has changed.

**Mission:** run `quest.meddle()`. Then put things right, without repairing the job by hand.
""", "quest.meddle()\n"),
    ("12.5 The real thing", """
It works. The director is waiting.

**Mission:** deploy the same bundle to `prod`.
""", "# This one is not done here either.\n"),
], """
### One more

From a pile of messy files to a job in production, described in a file, that anybody on the team can deploy.

To remove the two jobs of this phase, use `databricks bundle destroy` for each target, or `quest.restart(12)`, which also erases your progress in it.

### Next: `phase_13_black_friday`

The final boss. Nobody will explain anything.
""")

phase(13, "phases/phase_13_black_friday.ipynb", """
# Phase 13: Black Friday

Saturday, 5:40 in the morning. Your phone rings.

*"We sold more than ever yesterday. The dashboard says we made almost nothing. The stores open at nine, and the board meets at ten. What is going on?"*

**This is the final boss.** There are no lessons here, only problems. Nobody knows how many things are broken. What they know is what they saw, and people do not always describe it well.

| Where | What is inside |
|---|---|
| `friday/`, in the landing volume | The sales files of yesterday |
| `bronze_sales` | What was loaded from them. In theory |
| `stores`, `products` | You know these |
| `vip_customers` | Names and phone numbers |
| `horizon_quest_friday` | The job that ran last night |

Look before you touch. The hints are there, but they cost stars, as always.
""", [
    ("13.1 Three files", """
*"There were three files. I am sure all three arrived. The load failed, I ran it again, and then it was fine. I think."* (night shift)

**Mission:** find out what really went in. Create `evidence` with one row for **each file in the folder**: `file_name` and `times_loaded`.
""", ["%sql\nSELECT * FROM bronze_sales LIMIT 20\n", PY]),
    ("13.2 Once, and only once", """
*"Can you just delete the wrong rows?"* (same person)

**Mission:** make `bronze_sales` right: every row of every file, once.
""", SQL),
    ("13.3 Everything is free", """
*"I was only changing the price of the lamp. Then I registered the gift box, and it looked normal."* (product team)

**Mission:** put the right prices back in `products`, without losing anything that was done on purpose.
""", SQL),
    ("13.4 The only number she wants", """
*"By region. And do not forget the website this time. It is store 9."* (the director)

**Mission:** create `friday_report` with `region`, `orders` and `revenue`. The website is the region `online`.
""", SQL),
    ("13.5 It happened at two in the morning", """
*"Some days the report is from the day before. And when the network blinks, everything stops, even if it is back a minute later."* (night shift again)

**Mission:** correct the job `horizon_quest_friday`, so that neither of them happens again. You do not need to run it.
""", JOBS),
    ("13.6 One more thing", """
*"By the way, marketing sent me our list of VIP customers, with their phone numbers. How do they have that? They only need to know how many there are in each region."* (the director, on her way out)

**Mission:** make sure `account users` cannot read `vip_customers`. Give them a view called `vip_by_region`, with `region` and `customers` (how many).
""", SQL),
], """
### 8:52

The numbers are right, the job is right, and the phone numbers are safe. Somebody brings you coffee.

That was Lakehouse Quest. Run `quest.progress()` to see your stars, and `quest.export_save()` to keep them.

- Studying for the certification? The practice exam is in `exam/practice_exam`
- Liked it, or found something wrong? [Open an issue](https://github.com/madsonrick/lakehouse-quest/issues)
""")


def study_map():
    lines = ["# Study map", "", "Every topic of the [official exam guide](https://www.databricks.com/learn/certification/data-engineer-associate) "
             "(August 2026), in our own words, and where this game explains it.", "",
             "*Notes of phase N* is the part called **For the exam**, near the end of each phase notebook.", ""]
    for section, topics in STUDY_MAP:
        lines += [f"## {section}", "", "| Topic | Where |", "|---|---|", *[f"| {t} | {w} |" for t, w in topics], ""]
    lines += ["This is not an official course. Read the exam guide before you book, because the topics change.", ""]
    (ROOT / "exam").mkdir(exist_ok=True)
    (ROOT / "exam" / "study_map.md").write_text("\n".join(lines))


study_map()

notebook("exam/practice_exam.ipynb", [("markdown", """
# Practice exam

45 multiple-choice questions in 90 minutes, with the same sections and weights as the **Databricks Certified Data Engineer Associate** exam.

You do not need to finish the game first. A good way to use it:
1. **Before you study**, to find out what to review. The result shows your score in each section, and which phases to play.
2. **At the end**, to see how much you have learned. The questions will be different: each exam picks 45 out of 135, so the first three do not repeat any. After that, the ones you got wrong come back first.

The questions were written for this game, from the topics in the [official exam guide](https://www.databricks.com/learn/certification/data-engineer-associate). **They are not real exam questions**, and a good score here does not promise that you will pass.
"""), ("code", LOADER), ("markdown", """
## Start

The clock starts when you run the next cell. If your session ends, run the cell above and this one again: your answers are saved, but the clock does not stop.
"""), ("code", "quest.exam()"), ("markdown", """
## Answer

Write the number and the letter of each answer, like `quest.answer("1b 2c 3a")`, and run the cell. The next questions appear below it.
Then write the new answers in the same cell. You can change an answer by sending it again.
"""), ("code", 'quest.answer("")'), ("markdown", "To look at one question again:"), ("code", "quest.question(1)"), ("markdown", """
## Finish

You will see your result, what to review first, and an explanation of each mistake.
"""), ("code", "quest.finish()"), ("markdown", "## Your scores so far"), ("code", "quest.results()")])

notebook("tests/autoplay.ipynb", [("markdown", """
# Autoplay: tests the game on a real workspace

For maintainers. Solves every mission with the reference solution, checking that each one **fails before** and **passes after**.
Then it rebuilds each phase from the save. Run it in a new session.

**This erases the tables of every phase it tests in this workspace.** At the end, your save is put back, and each phase is rebuilt from it.
"""), ("code", LOADER), ("code", '''
import contextlib, copy, io, json, time

def silent(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        value = fn(*args)
    return value, out.getvalue().strip()[-300:]

PHASES_TO_TEST = [13]         # the ones that changed. For all of them: list(_engine.PHASES)

original, report = copy.deepcopy(quest.state), {}
report["question_bank"] = "PASS" if len(_engine.bank().EXAM) == 135 else "FAIL"
print("question bank", report["question_bank"])
try:
    quest.state = _engine.new_save()
    for phase in PHASES_TO_TEST:
        info = _engine.PHASES[phase]
        try:
            silent(quest.restart, phase)
        except Exception as e:
            report[f"start_{phase}"] = f"ERROR {type(e).__name__}: {str(e)[:300]}"
            print("start", phase, report[f"start_{phase}"])
            continue
        automatic = [m for m in info["missions"] if "manual" not in _engine.MISSIONS[m]]     # a person has to deploy
        for m in automatic:
            t = time.time()
            try:
                before = bool(silent(quest.check, m)[0])
                _, played = silent(quest.play_solution, m)
                after, message = silent(quest.check, m)
                after = bool(after)
                ok = after and not before
                report[m] = "PASS" if ok else f"FAIL before={before} after={after}: {message} | While solving: {played}"
            except Exception as e:
                report[m] = f"ERROR {type(e).__name__}: {str(e)[:300]}"
            print(m, report[m], f"({time.time() - t:.0f}s)")
        try:
            silent(quest.rebuild, phase)
            lost = {}
            for m in automatic:
                ok, message = silent(quest.check, m)
                if not ok:
                    lost[m] = message
            report[f"rebuild_{phase}"] = f"FAIL {lost}" if lost else "PASS"
        except Exception as e:
            report[f"rebuild_{phase}"] = f"ERROR {type(e).__name__}: {str(e)[:300]}"
        print("rebuild", phase, report[f"rebuild_{phase}"])
finally:
    quest.state = original
    quest._write_save()
    for phase in PHASES_TO_TEST:               # do not leave the missions solved for the next player
        try:
            silent(quest.rebuild, phase)
        except Exception as e:
            print("Could not tidy up phase", phase, "-", str(e)[:200], "- run quest.rebuild in a new session.")

print(json.dumps(report, indent=2))
''')])
print("Notebooks written.")
