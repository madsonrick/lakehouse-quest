"""The short lesson before each mission, and the drawing at the start of each phase.

Rules, checked by tests/test_quest.py:
- every mission has a lesson, one idea at a time, in no more than 130 words plus one example
- the example comes from another business, a coffee shop, so it is never the answer to the mission
"""

DRAWINGS = {
    1: """
catalog            the filing cabinet
 └── schema        a drawer
      ├── table    rows and columns
      ├── view     a saved query
      └── volume   files of any kind
""",
    2: """
files in a volume  ──►  BRONZE  ──►  silver  ──►  gold
CSV, JSON, ...          as it        clean        answers
                        arrived
                        ▲
                        you are here
""",
    3: """
bronze  ──►  SILVER  ──►  GOLD
as it        clean        answers
arrived
             ▲            ▲
             3.1 to 3.3   3.4 and 3.5
""",
    4: """
version 0 ──► version 1 ──► version 2 ──► version 3
created       changed       changed       oops

Delta keeps them all, so you can go back
""",
    5: """
files ──► bronze_orders ──► silver_orders ──► gold_revenue
          (5.1)       │     (5.2)             (5.4)
                      │
                      └──► quarantine_orders
                           (5.3)
""",
    6: """
        job: horizon_quest_nightly
┌──────────┐            ┌──────────┐
│   load   │  ───────►  │  report  │      every day at 2:00
└──────────┘            └──────────┘
""",
    7: """
Who may come in?          GRANT, REVOKE      7.1, 7.2
Which values do they see? column mask        7.3
Which rows do they see?   row filter         7.4
Where are the secrets?    tags               7.5
What do we share?         a view             7.6
And the next 300 tables?  one policy         7.7, 7.8
""",
    8: """
code in files ──► tests ──► bundle ──► dev ──► prod
8.1               8.2       8.3, 8.4
""",
    9: """
signups       ──► members_clean ──► members ───────┐
                  (9.2)             (9.3)          ├──► unknown_visits  (9.5)
visits_north ──┐                                   │
               ├──► visits ────────────────────────┘
visits_south ──┘    (9.4)  │
                           ├──► region_report  (9.6)
                           └──► last_visits    (9.7)
""",
    10: """
job     ──►  the whole thing                       10.4
 └── stage   ──►  work between two shuffles        10.1, 10.2
      └── task   ──►  one piece of the data
cluster ──►  the machines that do it               10.5
""",
    11: """
                          yes
count_new ──► any_new? ───────► load_orders ──► each_region ──► clean_up
(11.1)        (11.2)            (11.2)          (11.3)          (11.4)
                 │                              south, north...
                 └── no: the rest is skipped
""",
    12: """
databricks.yml ──► validate ──► deploy ──► [dev you] horizon_quest_launch
   (12.1, 12.2)                 (12.3)
                        └─────► deploy -t prod ──► horizon_quest_launch
                                (12.5)
""",
}

LESSONS = {
    # ------------------------------------------------------------ 0. Boarding
    "0.1": """
A **table** holds data in rows and columns. The quickest way to make one is from a query: whatever the `SELECT` returns becomes the table.

`AS` gives a column its name.

```sql
CREATE OR REPLACE TABLE menu AS
SELECT 'espresso' AS drink
```

`OR REPLACE` means you can run the cell again without an error.
""",
    "0.2": """
Every mission has three **hints**. Each time you run `quest.hint("0.2")`, you see the next one. The first is free, and the last one is the full solution.

A table can have as many columns as you like, separated by commas. Text goes between single quotes, and numbers do not:

```sql
CREATE OR REPLACE TABLE stock AS
SELECT 'oat milk' AS product, 12 AS boxes
```
""",
    "0.3": """
A **catalog** is a filing cabinet. A **schema** is a drawer inside it. A **table** is a folder in the drawer.

You always have one drawer open. When you write a short name, like `menu`, Databricks looks there. The full name has all three parts: `main.cafe.menu`.

SQL has functions that tell you about your session. They need no table:

```sql
SELECT current_user() AS who, current_date() AS today
```

There is one like these for the catalog and one for the schema. Can you guess their names?
""",
    "0.4": """
Your **session** is the time you are connected. It ends after a while without activity.

| Lost when the session ends | Kept |
|---|---|
| Python variables | Tables and views |
| Temporary views | Files in volumes |
| Installed libraries | Your progress in this game |

To take your progress to another account, you use a **save code**: one line of text with everything you have solved.
""",
    # ------------------------------------------------------------ 1. Territory
    "1.1": """
A **schema** groups the tables, views and files of one project. It also makes permissions simpler: you can give access to the whole drawer at once.

You create it inside a catalog, so its name has two parts:

```sql
CREATE SCHEMA IF NOT EXISTS main.cafe
```

With `IF NOT EXISTS`, nothing happens if it is already there.
""",
    "1.2": """
Not everything is a table. CSV files, photos and PDFs need a place too, and in Unity Catalog that place is a **volume**.

It lives inside a schema, so its full name has three parts:

```sql
CREATE VOLUME IF NOT EXISTS main.cafe.photos
```

The files inside it have a normal path: `/Volumes/main/cafe/photos/`
""",
    "1.3": """
In Python, a volume works like any other folder. You open a file with `"w"` (write), and put text in it.

Three quotes let the text have several lines:

```python
text = \"\"\"drink,price
espresso,2.5
latte,4.0
\"\"\"

with open("/Volumes/main/cafe/files/menu.csv", "w") as f:
    f.write(text)
```

The first line of a CSV file, the **header**, has the names of the columns.
""",
    "1.4": """
When you create a table column by column, you choose the **type** of each one: `STRING` for text, `INT` for whole numbers, `DOUBLE` for numbers with decimals, `DATE` for dates.

Types protect you. A table with a numeric price will not accept `cheap`.

```sql
CREATE OR REPLACE TABLE menu (drink STRING, price DOUBLE);

INSERT INTO menu VALUES
  ('espresso', 2.5),
  ('latte', 4.0)
```

A semicolon separates two commands in the same cell.
""",
    "1.5": """
A **comment** is a note that stays with the table. Other people see it in Catalog Explorer, right where they look for data.

There is one command for the table, and another for a column:

```sql
COMMENT ON TABLE menu IS 'Drinks we sell, one row per drink';

ALTER TABLE menu ALTER COLUMN price COMMENT 'In reais, taxes included'
```

A good comment says what one row means, and explains what the name does not.
""",
    "1.6": """
A **view** is a saved query. It has no data of its own: each time you read it, the query runs again, so it is always up to date.

```sql
CREATE OR REPLACE VIEW cheap_drinks AS
SELECT * FROM menu WHERE price < 3
```

There is also `CREATE TEMPORARY VIEW`. It looks the same, but only you can see it, and it disappears with your session.
""",
    "1.7": """
`dbutils.fs` works with files from Python. It is always there, you do not import it.

```python
for file in dbutils.fs.ls("/Volumes/main/cafe/files"):
    print(file.name, file.size)

dbutils.fs.mkdirs("/Volumes/main/cafe/files/old")
dbutils.fs.mv("/Volumes/main/cafe/files/menu.csv", "/Volumes/main/cafe/files/old/menu.csv")
```

| Command | What it does |
|---|---|
| `ls` | Lists a folder |
| `mkdirs` | Makes a folder |
| `cp`, `mv` | Copies, moves |
| `head` | Shows the start of a file |
| `rm` | Deletes, and there is no recycle bin |

To only look, there are two shortcuts: `%fs ls /Volumes/...` in a cell of its own, or `LIST '/Volumes/...'` in SQL.

Older courses use paths like `dbfs:/FileStore` or `dbfs:/mnt`. Today, use volumes.
""",
    # ------------------------------------------------------------ 2. Ingestion
    "2.1": """
The first layer of a lakehouse is **bronze**: data exactly as it arrived. No fixing, no removing duplicates. If a cleaning rule turns out to be wrong, you can always start again from here.

`read_files` reads a whole folder as if it were a table. Each row also has a hidden column, `_metadata`, that knows which file it came from:

```sql
CREATE OR REPLACE TABLE bronze_menu AS
SELECT *, _metadata.file_name AS file, _metadata.file_size AS bytes
FROM read_files('/Volumes/main/cafe/files/menu', format => 'json')
```

Besides `file_name`, there is `file_path`, with the whole path. For CSV files with a header, add `header => true`.
""",
    "2.2": """
Imagine a folder that gets a new file every day. If you load the whole folder each time, yesterday's rows go in twice.

`COPY INTO` remembers the files it has already loaded, and skips them.

```sql
CREATE TABLE IF NOT EXISTS coffee_orders;

COPY INTO coffee_orders
FROM '/Volumes/main/cafe/files/orders'
FILEFORMAT = JSON
COPY_OPTIONS ('mergeSchema' = 'true')
```

- `FROM` is the folder, not a single file
- `mergeSchema` lets it create the columns, because the table starts empty
- For CSV files with a header, add `FORMAT_OPTIONS ('header' = 'true')` before `COPY_OPTIONS`
""",
    "2.3": """
Loads fail, and people run them again. What happens then? A command is **idempotent** when running it twice gives the same result as running it once.

| You run it twice | Result |
|---|---|
| `INSERT INTO ... SELECT` | Every row twice |
| `CREATE OR REPLACE TABLE ... AS` | Right, but it reads everything again |
| `COPY INTO` | Right, and it reads only what is new |

This is one of the most useful words in data engineering. Jobs that are idempotent can fail at three in the morning without drama.
""",
    "2.4": """
**Auto Loader** reads a folder as a **stream**: a table that keeps growing. It suits folders with a great many files, or files whose columns change.

It needs two places to remember things: the columns (`schemaLocation`) and the files it has read (`checkpointLocation`).

```python
base = "/Volumes/main/cafe/files"

(spark.readStream
    .format("cloudFiles")                        # this is Auto Loader
    .option("cloudFiles.format", "csv")          # type of the files
    .option("cloudFiles.inferColumnTypes", "true")
    .option("cloudFiles.schemaLocation", base + "/_state/menu_schema")
    .load(base + "/menu")
    .writeStream
    .option("checkpointLocation", base + "/_state/menu_checkpoint")
    .trigger(availableNow=True)                  # read what is there, and stop
    .toTable("menu_stream")
    .awaitTermination())                         # wait until it is done
```

Without `inferColumnTypes`, every column would be text.
""",
    "2.5": """
JSON can hold things inside other things. Two of them are common:

- A **struct** is a group of fields. You reach inside it with a dot: `chef.name`
- An **array** is a list. `explode` turns it into rows, one for each element

```sql
CREATE OR REPLACE TABLE recipe_steps AS
SELECT recipe_id, chef_name, step.text, step.minutes
FROM (
  SELECT recipe_id, chef.name AS chef_name, explode(steps) AS step
  FROM recipes
)
```

A recipe with 5 steps becomes 5 rows. From now on, one row means one *step*, so be careful when you count recipes.
""",
    "2.6": """
When you tell `read_files` the types you expect, some values may not fit: the word `free` in a column of prices, for example. They become `NULL`, and that is easy to miss.

The **rescued data column** keeps what did not fit:

```sql
SELECT * FROM read_files(
  '/Volumes/main/cafe/files/menu',
  format => 'csv',
  header => true,
  schema => 'drink STRING, price DOUBLE',
  rescuedDataColumn => '_rescued_data')
```

For good rows, `_rescued_data` is empty. For the others, it shows the original value.
""",
    "2.7": """
Files change without telling you. When Auto Loader finds a column that it does not know, it does something surprising: it **stops**, with an error. Before that, it writes down the new column. The next run works, and the table has one more column.

This is called **schema evolution**. For the table to accept the column, the writing side needs `mergeSchema`:

```python
(stream.writeStream
    .option("checkpointLocation", base + "/_state/menu_checkpoint")
    .option("mergeSchema", "true")
    .trigger(availableNow=True)
    .toTable("menu_stream")
    .awaitTermination())
```

Rows that arrived before have `NULL` in the new column.

The cell turns red when it stops. Here, that is part of the plan.
""",
    # ------------------------------------------------------------ 3. Transformation
    "3.1": """
The second layer is **silver**: the same facts, but clean and with the right types. These functions do most of the work:

| Function | What it does |
|---|---|
| `trim(x)`, `lower(x)` | Removes spaces around a text, makes it lowercase |
| `CAST(x AS INT)` | Changes the type, and fails if it does not fit |
| `try_cast(x AS DOUBLE)` | The same, but gives `NULL` instead of failing |
| `to_date(x, 'MM-dd-yyyy')` | Reads a date written in that format |

When the same column needs two treatments, use `CASE`:

```sql
SELECT upper(trim(drink)) AS drink,
       CASE WHEN size LIKE '%ml' THEN 'metric' ELSE 'other' END AS unit
FROM raw_menu
```

In a date format, `dd` is the day, `MM` the month and `yyyy` the year.
""",
    "3.2": """
`DISTINCT` only removes rows that are equal in every column. To choose one row in each group, you **number** them, and keep number 1.

```sql
CREATE OR REPLACE TABLE priciest_drinks AS
SELECT * FROM menu
QUALIFY row_number() OVER (PARTITION BY category ORDER BY price DESC) = 1
```

- `PARTITION BY` makes the groups: one for each category
- `ORDER BY` decides who is number 1: here, the highest price
- `QUALIFY` filters on the result, like a `WHERE` for window functions
""",
    "3.3": """
A **join** puts two tables side by side. Imagine `orders` with a lamp and a gift card, and `prices` with only the lamp:

| | What you get |
|---|---|
| `orders JOIN prices` | Only the lamp. The gift card is gone, without a warning |
| `orders LEFT JOIN prices` | Both. The gift card has `NULL` as its price |

A left join keeps every row of the table on the left.

`coalesce(a, b)` returns the first value that is not `NULL`. It is handy after a left join:

```sql
SELECT c.name, coalesce(c.nickname, p.nickname, 'friend') AS call_me
FROM clients c LEFT JOIN profiles p ON c.client_id = p.client_id
```

Count the rows before and after a join. It takes ten seconds and saves a lot of trouble.
""",
    "3.4": """
The last layer is **gold**: small tables that answer one question each. `GROUP BY` makes one row per group, and `count` and `sum` summarise it.

Which table goes on the left matters. To show a category with no sales, start from the list of categories:

```sql
SELECT c.category,
       count(o.order_id) AS orders,
       coalesce(sum(o.total), 0) AS total
FROM categories c LEFT JOIN coffee_orders o ON c.category = o.category
GROUP BY c.category
```

- `count(o.order_id)` ignores `NULL`, so an empty category gives 0. `count(*)` would give 1
- `sum` of nothing is `NULL`, and `coalesce` turns it into 0
""",
    "3.5": """
Some questions need two steps: first add things up, then compare the totals. `WITH` gives a name to the first step, so the second can use it.

```sql
WITH tips AS (
  SELECT date_format(day, 'yyyy') AS year, waiter, sum(tip) AS total
  FROM shifts
  GROUP BY 1, 2
)
SELECT year, waiter, row_number() OVER (PARTITION BY year ORDER BY total DESC) AS place
FROM tips
QUALIFY place <= 3
```

This gives the three best waiters of each year. `date_format(day, 'yyyy')` takes the year from a date, and `GROUP BY 1, 2` means the first two columns.
""",
    "3.6": """
`MERGE` compares two tables and decides, row by row, what to do. It is one single operation: people see the table before or after, never in the middle.

```sql
MERGE INTO stock t
USING deliveries d ON t.product = d.product
WHEN MATCHED THEN UPDATE SET t.boxes = t.boxes + d.boxes
WHEN NOT MATCHED THEN INSERT (product, boxes) VALUES (d.product, d.boxes)
```

You can add a condition, and you can also delete: `WHEN MATCHED AND d.status = 'expired' THEN DELETE`.

The first `WHEN` that fits a row is the one that counts, so put the special cases on top.
""",
    # ------------------------------------------------------------ 4. Time machine
    "4.1": """
Every change to a Delta table creates a new **version**, and the table keeps a diary of them:

```sql
DESCRIBE HISTORY menu
```

| version | operation | operationParameters |
|---|---|---|
| 2 | DELETE | `price > 100` |
| 1 | WRITE | `mode: Append` |
| 0 | CREATE TABLE AS SELECT | |

`operationParameters` shows the condition that was used. An `UPDATE` or a `DELETE` with no condition touches every row of the table.
""",
    "4.2": """
You can read a table as it was in the past. This is called **time travel**. You choose a version, or a moment:

```sql
SELECT * FROM menu VERSION AS OF 1;

SELECT * FROM menu TIMESTAMP AS OF '2026-01-15 09:00:00'
```

The old version is only read. The table itself does not change.

It does not work forever: a command called `VACUUM` removes the files of very old versions, to save space.
""",
    "4.3": """
Reading the past is one thing. `RESTORE` makes the past the present again:

```sql
RESTORE TABLE menu TO TIMESTAMP AS OF '2026-01-15 09:00:00'
```

You can also use `VERSION AS OF`, with a number.

It does not erase the mistake. It creates one more version, equal to the old one, so the diary stays complete. You can even undo the undo.
""",
    "4.4": """
A **clone** is a copy of a table that you can break without fear.

| | What it copies | Good for |
|---|---|---|
| `DEEP CLONE` | Everything, data included | A copy that lives on its own |
| `SHALLOW CLONE` | Only the metadata. It reads the original files | A quick test |

```sql
CREATE OR REPLACE TABLE menu_backup DEEP CLONE menu
```

In both cases, what you change in the clone never changes the original.
""",
    "4.5": """
A **constraint** is a rule that the table enforces by itself, whoever is writing.

```sql
ALTER TABLE menu ADD CONSTRAINT price_makes_sense CHECK (price BETWEEN 1 AND 200)
```

If one row breaks the rule, the whole write fails, and nothing goes in. The name of the constraint appears in the error message, so choose one that explains the problem.

Databricks checks the rows that already exist, too. If one of them breaks the rule, the constraint is not created.
""",
    "4.6": """
A table is made of files. To answer a query, Databricks skips the files that cannot have the rows you want. That works best when similar rows are stored together, and it is called **liquid clustering**.

You choose the columns that people filter by most:

```sql
CREATE TABLE visits (visit_id INT, client_id INT, day DATE)
CLUSTER BY (client_id)
```

For a table that already exists, the command is `ALTER TABLE ... CLUSTER BY (...)`.

This only sets the rule. `OPTIMIZE visits` does the work: it groups the rows, and combines small files into larger ones.
""",
    # ------------------------------------------------------------ 5. Assembly line
    "5.1": """
In a pipeline, you describe the tables you want. There are two main kinds:

| | How it works | Good for |
|---|---|---|
| **Streaming table** | Reads only what is new | Files that keep arriving |
| **Materialized view** | Keeps the result of a query up to date | Cleaning, joins, totals |

The word `STREAM` tells it to read each file only once:

```sql
CREATE OR REFRESH STREAMING TABLE bronze_menu AS
SELECT * FROM STREAM read_files('/Volumes/main/cafe/files/menu', format => 'json');
```

End each table with a semicolon.
""",
    "5.2": """
In a pipeline, a quality rule is called an **expectation**. You write what a good row looks like, and what to do with the others:

| After the rule | A bad row |
|---|---|
| nothing | is kept, and counted |
| `ON VIOLATION DROP ROW` | is dropped, and counted |
| `ON VIOLATION FAIL UPDATE` | stops the pipeline |

```sql
CREATE OR REFRESH MATERIALIZED VIEW silver_menu (
  CONSTRAINT has_name EXPECT (drink IS NOT NULL) ON VIOLATION DROP ROW
) AS SELECT drink, price FROM bronze_menu;
```

A `WHERE` would drop the rows too, but nobody would know how many.
""",
    "5.3": """
A **quarantine** table keeps the rows that were rejected, so that somebody can look at them and correct the source.

You write it like any other table, with the rule turned around:

```sql
CREATE OR REFRESH MATERIALIZED VIEW quarantine_menu AS
SELECT * FROM bronze_menu WHERE drink IS NULL;
```

Notice that it reads from **bronze**. In silver, the bad rows are already gone.

Good rows plus rejected rows should always add up to the total in bronze.
""",
    "5.4": """
You never say which table comes first. The pipeline reads your queries, sees that gold needs silver and silver needs bronze, and builds a **graph**.

It can also read tables from outside, like any query:

```sql
CREATE OR REFRESH MATERIALIZED VIEW gold_menu AS
SELECT s.supplier, count(*) AS drinks, avg(m.price) AS average_price
FROM silver_menu m JOIN suppliers s ON m.supplier_id = s.supplier_id
GROUP BY s.supplier;
```

After the run, open the pipeline in **Jobs & Pipelines** to see the graph with the number of rows in each table.
""",
    "5.5": """
What happens when a pipeline runs a second time?

- **Streaming tables** read the new files, and leave the old ones alone
- **Materialized views** are brought up to date. The result is what the query would give on all the data

The code describes the result, not the steps. So when the data changes, the code usually does not.

In this game, `quest.pipeline(...)` saves your code and runs it, and `quest.run_pipeline()` only runs it again. In real life, a schedule does that for you.
""",
    # ------------------------------------------------------------ 6. Autopilot
    "6.1": """
A **job** is work that runs without you. It is made of **tasks**, and each time it works, that is a **run**.

On the screen: **Jobs & Pipelines > Create > Job**, then a name, a task name and a notebook.

In Python, with the Databricks SDK:

```python
w.jobs.create(
    name="cafe_morning",
    tasks=[
        jobs.Task(
            task_key="open_shop",
            notebook_task=jobs.NotebookTask(notebook_path="/Workspace/Users/ana/open_shop"),
        )
    ],
)
```

`task_key` is the name of the task. The path has no `.ipynb` at the end.
""",
    "6.2": """
A **dependency** says that one task waits for another. Tasks without dependencies run at the same time.

To change a job, you need its id. You can find it by name:

```python
job_id = next(iter(w.jobs.list(name="cafe_morning"))).job_id

open_shop = jobs.Task(task_key="open_shop",
    notebook_task=jobs.NotebookTask(notebook_path="/Workspace/Users/ana/open_shop"))
make_coffee = jobs.Task(task_key="make_coffee",
    depends_on=[jobs.TaskDependency(task_key="open_shop")],
    notebook_task=jobs.NotebookTask(notebook_path="/Workspace/Users/ana/make_coffee"))

w.jobs.update(job_id=job_id, new_settings=jobs.JobSettings(tasks=[open_shop, make_coffee]))
```

On the screen, open the job, click **Add task**, and fill in **Depends on**.
""",
    "6.3": """
When a run ends, each task has a result:

| Result | What happened |
|---|---|
| `SUCCESS` | It worked |
| `FAILED` | It ran, and had an error |
| `UPSTREAM_FAILED` | It never started, because a task before it failed |

```python
run_id = w.jobs.run_now(job_id=job_id).run_id

# a minute later
for task in w.jobs.get_run(run_id).tasks:
    print(task.task_key, task.state.result_state)
```

On the screen, open the job and look at the list of runs. In the graph, the problem is the first red task.
""",
    "6.4": """
Suppose task 5 fails after three hours. A new run would start from zero. A **repair** keeps what worked, and runs only the rest.

First, find the cause. On the screen, open the run and click the failed task to read its error. Then, after you have fixed it, click **Repair run**, or:

```python
w.jobs.repair_run(run_id=run_id, rerun_tasks=["make_coffee"])
```

To run all the failed tasks and the ones that were waiting for them, use `rerun_all_failed_tasks=True` instead of the list.
""",
    "6.5": """
Some errors go away by themselves: a network that blinks, a service that is busy. For those, a task can have **retries**.

```python
jobs.Task(
    task_key="call_supplier",
    max_retries=3,
    min_retry_interval_millis=60_000,      # wait a minute between them
    notebook_task=jobs.NotebookTask(notebook_path="/Workspace/Users/ana/call_supplier"),
)
```

Retries do not help with a missing table or a typing mistake. It would fail three more times, and you would find out later.

As in 6.2, send **all** the tasks of the job when you update it.
""",
    "6.6": """
A schedule is written as a **cron** expression. Databricks uses the Quartz kind, with six parts:

| second | minute | hour | day of month | month | day of week |
|---|---|---|---|---|---|
| 0 | 30 | 8 | ? | * | MON-FRI |

That means 8:30, from Monday to Friday. `*` is every, and `?` is for the day that you leave open.

```python
opening = jobs.CronSchedule(
    quartz_cron_expression="0 30 8 ? * MON-FRI",
    timezone_id="America/Sao_Paulo",
    pause_status=jobs.PauseStatus.PAUSED,
)
w.jobs.update(job_id=job_id, new_settings=jobs.JobSettings(schedule=opening))
```
""",
    # ------------------------------------------------------------ 7. The vault
    "7.1": """
In Unity Catalog, nobody sees anything until somebody gives permission. A permission is called a **privilege**, and you give it with `GRANT`.

To read a table, a person needs three: `USE CATALOG`, `USE SCHEMA` and `SELECT`. Think of the building, the floor and the room.

```sql
GRANT MODIFY ON TABLE menu TO `cooks`;

GRANT CREATE TABLE ON SCHEMA main.cafe TO `cooks`
```

After `ON` comes the kind of object, and then its name. Names of groups go between backticks.
""",
    "7.2": """
Before you change permissions, look at the ones that exist:

```sql
SHOW GRANTS ON TABLE menu
```

| Principal | ActionType | ObjectType |
|---|---|---|
| waiters | SELECT | TABLE |

`REVOKE` takes a privilege away. It is `GRANT ... TO` turned around:

```sql
REVOKE SELECT ON TABLE menu FROM `waiters`
```

The rule to remember is **least privilege**: people get what their work needs, and no more.
""",
    "7.3": """
A **column mask** is a function that runs each time somebody reads the column. It receives the real value, and returns what that person may see.

`is_account_group_member` tells you who is asking:

```sql
CREATE OR REPLACE FUNCTION mask_phone(phone STRING) RETURNS STRING
RETURN CASE WHEN is_account_group_member('managers') THEN phone
            ELSE concat('*****', right(phone, 4)) END;

ALTER TABLE clients ALTER COLUMN phone SET MASK mask_phone
```

The data in the table does not change. To take the part of a text after a symbol, use `split_part(text, '@', 2)`.
""",
    "7.4": """
A **row filter** is a function that answers one question for each row: may this person see it? `TRUE` shows the row, and `FALSE` hides it.

```sql
CREATE OR REPLACE FUNCTION morning_only(shift STRING) RETURNS BOOLEAN
RETURN is_account_group_member('managers') OR shift = 'morning';

ALTER TABLE tips SET ROW FILTER morning_only ON (shift)
```

`ON (shift)` says which column goes into the function.

Hidden rows leave no trace. A total can look wrong to somebody who does not know about the filter.
""",
    "7.5": """
A **tag** is a label with a name and, if you like, a value. It hides nothing. It helps people, searches and rules to find things.

```sql
ALTER TABLE clients SET TAGS ('team' = 'front desk')
```

That one is on the table. For a column, say which one before `SET TAGS`: `ALTER TABLE clients ALTER COLUMN phone SET TAGS (...)`.

Companies often tag **PII**, personally identifiable information: names, emails, phone numbers. One policy can then protect every column with that tag.
""",
    "7.6": """
Often, people do not need the data. They need an answer that comes from it.

A view can be shared **without** sharing the tables behind it. It reads them with the permissions of the person who owns the view.

```sql
CREATE OR REPLACE VIEW tips_by_shift AS
SELECT shift, sum(tip) AS total FROM tips GROUP BY shift;

GRANT SELECT ON VIEW tips_by_shift TO `waiters`
```

The waiters see the totals. If they try to open `tips`, they get an error.
""",
    "7.7": """
With normal tags, one person writes `pii`, another writes `PII`, and a third writes `personal`. No rule can trust them.

A **governed tag** is official. It is created once, for the whole account, and somebody decides who may use it.

- On the screen: **Catalog > Govern > Governed Tags**
- In Python:

```python
from databricks.sdk import WorkspaceClient
from databricks.sdk.service import tags

w = WorkspaceClient()
w.tag_policies.create_tag_policy(tags.TagPolicy(tag_key="allergens"))
```

You put it on a column like any other tag. When it has no value, the value is an empty text:

```sql
ALTER TABLE menu ALTER COLUMN ingredients SET TAGS ('allergens' = '')
```
""",
    "7.8": """
A mask protects one column of one table. With 300 tables, you will forget one. **ABAC**, attribute-based access control, turns it around: you write one **policy**, and it finds the columns by their tag.

```sql
CREATE POLICY hide_recipes
ON SCHEMA main.cafe
COLUMN MASK main.cafe.hide_text
TO `account users` EXCEPT `cooks`
FOR TABLES
MATCH COLUMNS has_tag('secret_recipe') AS c
ON COLUMN c
```

Read it like a sentence: on this schema, use this function, for these people, in every column with this tag.

The function is an ordinary one, like in mission 7.3. A table that somebody creates tomorrow is covered as soon as its column has the tag.
""",
    # ------------------------------------------------------------ 8. Delivery
    "8.1": """
Code in a notebook is easy to copy and hard to test. A function in a `.py` file can be imported by any notebook, and changed in one place.

A good function also refuses bad input. `raise` stops it with a clear error:

```python
def cups_needed(people, cups_each):
    if people < 0:
        raise ValueError("people cannot be negative")
    return round(people * cups_each, 1)
```

To write this into a file, put the code between three quotes and use `open(..., "w")`, as in mission 1.3.
""",
    "8.2": """
A **test** is a small function that uses your code and checks the answer. `pytest` runs every function whose name starts with `test_`.

```python
import pytest
from cups import cups_needed

def test_normal_day():
    assert cups_needed(10, 1.5) == 15

def test_refuses_negative_people():
    with pytest.raises(ValueError):
        cups_needed(-1, 2)
```

`assert` fails if the comparison is false. `pytest.raises` checks that the error does happen.

Test the normal case, the limits and the bad input. Ask yourself: if somebody broke this line, would a test notice?
""",
    "8.3": """
A **bundle** describes a whole project in one file, `databricks.yml`, so it can be deployed the same way every time. **Targets** are the places it can go to.

```yaml
bundle:
  name: cafe

targets:
  rehearsal:
    mode: development
    default: true
```

- `mode: development` puts your name on what you deploy, and pauses the schedules
- `mode: production` is for the real thing, and is more strict
- `default: true` is the target you get when you do not say which

In YAML, the spaces at the start of a line show what belongs to what.
""",
    "8.4": """
What the bundle creates goes under `resources`: jobs, pipelines and more. You describe the job in the file, and the deployment creates it.

```yaml
resources:
  jobs:
    open_shop:
      name: cafe_open_shop
      tasks:
        - task_key: open
          environment_key: default
          spark_python_task:
            python_file: ./open_shop.py
      environments:
        - environment_key: default
          spec:
            environment_version: "2"
```

- A dash starts an item of a list
- `./` means the folder of this file, so it works on any machine
- `environments` says which version and libraries a serverless task runs with
""",
    # ------------------------------------------------------------ 9. Second language
    "9.1": """
In PySpark, a table becomes a **DataFrame**, and you say what you want one step at a time:

```python
(spark.table("menu")
    .filter("price < 5")
    .select("drink", "price")
    .write.mode("overwrite").saveAsTable("cheap_menu"))
```

Read it from top to bottom: take the menu, keep the cheap ones, keep two columns, save.

- The parentheses around everything let you break the line
- `mode("overwrite")` replaces the table, so you can run it again

The first steps only **describe** the work. Nothing is read until something asks for a result: a write, `count()` or `display(df)`.
""",
    "9.2": """
`withColumn("name", ...)` changes a column, or adds one. The functions live in a module that people call `F`:

```python
from pyspark.sql import functions as F

menu = (spark.table("raw_menu")
    .withColumn("drink", F.lower(F.trim("drink")))
    .withColumn("price", F.col("price").cast("double"))
    .withColumn("since", F.to_date("since", "MM-dd-yyyy"))
    .withColumn("stock", F.expr("try_cast(stock AS INT)")))
display(menu)
```

- `F.col("price")` means the column, and not the word "price"
- `F.expr` lets you write a bit of SQL. Here, `try_cast` gives `NULL` when the value does not fit, where `cast` would fail
- `F.initcap` makes The First Letters Capital
""",
    "9.3": """
Two ways to remove repeated rows:

| | It compares | It keeps |
|---|---|---|
| `distinct()` | every column | one of the equal rows |
| `dropDuplicates(["drink"])` | only the columns in the list | **any one** of them. You do not choose which |

And two ways to deal with `NULL`:

```python
menu = (spark.table("menu_clean")
    .dropna(subset=["drink"])        # throw away rows with no name
    .fillna({"stock": 1}))           # fill in a value, column by column
```

A DataFrame never changes. Each step returns a new one, so remember to use the result.
""",
    "9.4": """
To put one table under the other, there are two methods, and one of them is a trap:

| | It matches columns by |
|---|---|
| `a.union(b)` | **position**: first with first, second with second |
| `a.unionByName(b)` | **name** |

If the columns are in a different order, `union` mixes them up, and usually without an error.

```python
from pyspark.sql import functions as F

week = spark.table("menu_week").withColumn("when", F.lit("week"))
weekend = spark.table("menu_weekend").withColumn("when", F.lit("weekend"))
menu = week.unionByName(weekend, allowMissingColumns=True)
```

- `F.lit` makes a column with a fixed value
- `allowMissingColumns=True` accepts a column that only one side has, and fills the other with `NULL`

Neither of them removes duplicates.
""",
    "9.5": """
`a.join(b, "key", kind)` joins two DataFrames. The third part says what to keep:

| Kind | Rows of `a` that stay |
|---|---|
| `"inner"` | with a match, plus the columns of `b` |
| `"left"` | all, plus the columns of `b` |
| `"left_semi"` | with a match, **without** the columns of `b` |
| `"left_anti"` | with **no** match |

```python
orders, menu = spark.table("orders"), spark.table("menu")

on_the_menu = orders.join(menu, "drink", "left_semi")
```

To join by two columns, use a list: `["drink", "size"]`.
""",
    "9.6": """
`groupBy` makes the groups, and `agg` does the calculations, as many as you like:

```python
from pyspark.sql import functions as F

(spark.table("tips")
    .groupBy("shift")
    .agg(F.sum("tip").alias("total"),
         F.max("tip").alias("best"),
         F.countDistinct("waiter").alias("waiters"))
    .write.mode("overwrite").saveAsTable("tips_by_shift"))
```

- `alias` gives the result a name. Without it, the column is called `sum(tip)`
- `F.count("*")` counts rows, and `F.countDistinct("waiter")` counts different waiters
- `F.avg` is the average, and `F.round(..., 2)` leaves two decimal places
""",
    "9.7": """
`dropDuplicates` does not let you choose the row. A **window** does. It is the same idea as in mission 3.2: make groups, put each one in order, and number the rows.

```python
from pyspark.sql import functions as F
from pyspark.sql.window import Window

by_price = Window.partitionBy("category").orderBy(F.col("price").desc())

priciest = (spark.table("menu")
    .withColumn("n", F.row_number().over(by_price))
    .filter("n = 1")
    .drop("n"))
```

- `partitionBy` makes the groups, and `orderBy` decides who is number 1
- `.desc()` puts the largest value first. For dates, that is the most recent
""",
    # ------------------------------------------------------------ 10. Cold cases
    "10.1": """
Spark cuts the data into pieces, and each piece is a **task**. The machines work on many tasks at once, and a **stage** ends when its last task ends.

If one piece has most of the rows, everybody waits for it. That is **skew**.

To find it, do not look at the average. Compare the slowest task with a normal one:

```sql
SELECT kitchen, max(minutes) AS slowest, percentile_approx(minutes, 0.75) AS normal
FROM meals
GROUP BY kitchen
```

The 75th percentile means that three out of four took this long or less. The Spark UI shows both numbers for every stage.
""",
    "10.2": """
Each task has a limited amount of memory, like a desk. When the data does not fit, Spark puts part of it on the disk and reads it back later. That is **spill**. The work ends well, but slowly.

What matters is how many tasks do it:

- **Almost all of them:** the pieces are too large. Cut the data into more pieces, or use more memory
- **Only one:** it is skew again

`count_if` counts the rows that meet a condition:

```sql
SELECT kitchen, count_if(minutes > 60) AS late, count(*) AS meals
FROM meals
GROUP BY kitchen
```
""",
    "10.3": """
To join two large tables, Spark moves both of them between the machines, so that rows with the same key meet. That is a **shuffle**, and it is expensive.

If one table is small, there is a better way: send a **copy** of it to every machine, and leave the large one where it is. That is a **broadcast join**.

Spark does it by itself below a limit, and in open source Spark the limit is 10 MB.

`least` and `CASE` help you compare two columns of the same row:

```sql
SELECT least(price_here, price_there) AS best_price,
       CASE WHEN price_here < price_there THEN 'here' ELSE 'there' END AS where_to_buy
FROM prices
```
""",
    "10.4": """
When a job gets slower, people look at the longest task. But perhaps it was always the longest. Compare each task **with its own past**.

An average with a `CASE` inside only counts part of the rows, so you can put two periods side by side:

```sql
SELECT waiter,
       avg(CASE WHEN day < '2026-02-01' THEN tip END) AS january,
       avg(CASE WHEN day >= '2026-02-01' THEN tip END) AS february
FROM shifts
GROUP BY waiter
```

Be careful with a single bad day. One slow run is noise. A change that stays is a cause to look for.

In a real job, this history is on the screen, in the list of runs.
""",
    "10.5": """
When a cluster does not start, its **event log** tells the story, one line at a time. The last line says that it ended. The **reason** is usually just above it.

| What you read | What it means |
|---|---|
| A limit or a quota of the cloud | There are no more machines for you. Ask for more, or use another type |
| An init script ended with an error | A script that prepares the machines failed. Read its log |
| No permission, or a policy | Somebody has to give you access |

A small answer can go straight into a table:

```sql
CREATE OR REPLACE TABLE todays_soup AS
SELECT * FROM VALUES ('monday', 'onion'), ('tuesday', 'lentil') AS s(day, soup)
```
""",
    "10.6": """
Before you choose a treatment, ask **where** it hurts:

| Where | Typical sign |
|---|---|
| The **driver**, the machine that runs your notebook | It fails when you bring a lot of data back, with `collect()` |
| **One** task | Skew |
| **All** the tasks | Pieces that are too large |
| The **network** | A large shuffle |
| The **files** | Thousands of tiny ones |
| The **libraries** | It worked yesterday, and fails on `import` |

More machines are rarely the answer. They help when there is a lot of work, and it is well divided.
""",
    # ------------------------------------------------------------ 11. Crossroads
    "11.1": """
A **job parameter** is a value that you choose when a run starts. It has a default, for the days when nobody chooses.

```python
w.jobs.create(
    name="cafe_menu",
    parameters=[jobs.JobParameterDefinition(name="season", default="summer")],
    tasks=[print_menu],
)
```

The notebook reads it with a widget, and does not need to know who started it:

```python
season = dbutils.widgets.get("season")
```

Without this, people copy the job and change one line in each copy. On the screen, look for **Job parameters** on the right.
""",
    "11.2": """
Tasks do not share variables. To pass on a small value, a task writes a **task value**:

```python
dbutils.jobs.taskValues.set(key="guests", value=12)
```

Another task reads it with `{{tasks.count_tables.values.guests}}`: the name of the task, and then the name of the value.

An **If/else condition** is a task that compares two things. What comes after it says which answer it waits for:

```python
is_full = jobs.Task(task_key="is_full",
    depends_on=[jobs.TaskDependency(task_key="count_tables")],
    condition_task=jobs.ConditionTask(left="{{tasks.count_tables.values.guests}}",
                                      op=jobs.ConditionTaskOp.EQUAL_TO, right="40"))
call_help = jobs.Task(task_key="call_help",
    depends_on=[jobs.TaskDependency(task_key="is_full", outcome="true")],
    notebook_task=jobs.NotebookTask(notebook_path="/Workspace/Users/ana/call_help"))
```

The other side is **Excluded**, and that is not an error.
""",
    "11.3": """
**For each** repeats one task for every item of a list. Each round receives its item as `{{input}}`.

```python
one_cake = jobs.Task(task_key="one_cake",
    notebook_task=jobs.NotebookTask(notebook_path="/Workspace/Users/ana/bake",
                                    base_parameters={"flavour": "{{input}}"}))
bake_all = jobs.Task(task_key="bake_all",
    for_each_task=jobs.ForEachTask(inputs='["lemon", "carrot", "chocolate"]',
                                   concurrency=3, task=one_cake))
```

- `inputs` is a list. You can write it, as here, or take it from a task value
- `concurrency` is how many rounds run at the same time. The default is one

If one round fails, you can repair only that one.
""",
    "11.4": """
Normally, a task runs only if everything before it worked. **Run if** changes that rule:

| Run if | Good for |
|---|---|
| All succeeded, the default | The next step |
| All done | Cleaning up, whether it worked or not |
| At least one failed | Telling somebody |

```python
send_alert = jobs.Task(task_key="send_alert",
    depends_on=[jobs.TaskDependency(task_key="bake_all")],
    run_if=jobs.RunIf.AT_LEAST_ONE_FAILED,
    notebook_task=jobs.NotebookTask(notebook_path="/Workspace/Users/ana/send_alert"))
```

One detail: if everything before a task was **Excluded**, that task is Excluded too, whatever its rule says.
""",
    "11.5": """
To start a job with another value, you do not edit it. You choose the value for that run only:

```python
run_id = w.jobs.run_now(job_id=job_id, job_parameters={"season": "winter"}).run_id
```

On the screen, it is the arrow next to **Run now**.

Test each path of a job at least once before you trust it. The path that nobody tried is the one that fails on a holiday.
""",
    "11.6": """
A schedule asks "what time is it?". Sometimes the better question is "is there something new?".

| Trigger | It starts when |
|---|---|
| File arrival | a new file reaches a volume |
| Table update | somebody changes a table |

```python
trigger = jobs.TriggerSettings(
    pause_status=jobs.PauseStatus.UNPAUSED,
    file_arrival=jobs.FileArrivalTriggerConfiguration(url="/Volumes/main/cafe/files/"))
w.jobs.update(job_id=job_id, new_settings=jobs.JobSettings(trigger=trigger))
```

For a table, it is `table_update`, with a list of full names in `table_names`.
""",
    # ------------------------------------------------------------ 12. Launch
    "12.1": """
Before you deploy a bundle, ask for its opinion:

```
databricks bundle validate
```

It reads the files and tells you what does not make sense: a path that does not exist, a word in the wrong place, a missing target. It changes nothing in the workspace.

A target can be the **default**, the one that is used when you do not say which:

```yaml
targets:
  rehearsal:
    mode: development
    default: true
```

The safe choice is the one where a mistake costs nothing. Nobody should reach production by forgetting a word.
""",
    "12.2": """
What changes from one place to another goes into a **variable**. You declare it once, use it anywhere, and each target can give it another value.

```yaml
variables:
  menu:
    default: tasting_menu

targets:
  opening_night:
    variables:
      menu: full_menu
```

In the rest of the file, you write it like this:

```yaml
parameters: ["${var.menu}"]
```

The value inside the target wins over the default. This is how one file serves development, tests and production, each with its own catalog, names and sizes.
""",
    "12.3": """
**Deploy** creates in the workspace what the files describe. If it already exists, it is updated.

There are two ways to do it in Databricks:

| Where | How |
|---|---|
| On the screen | Open `databricks.yml`, click the **Deployments** icon (a rocket), choose the target and press **Deploy**. Then run the job from the list of resources |
| In the **web terminal** | The commands below. They are also the ones in the exam |

```
databricks bundle validate
databricks bundle deploy
databricks bundle run morning_menu
```

The last word is the **key** of the job in the file, and not its name on the screen.

In development mode, your name goes in front of everything, so two people can deploy the same bundle without a fight.
""",
    "12.4": """
A deployed job can still be changed on the screen. When that happens, the job and the file no longer agree. This is called **drift**.

Which one is right? With bundles, always **the file**. It is in Git, somebody reviewed it, and you can see who changed what.

So you have two choices:

- The change was a mistake: deploy again, and the job goes back to what the file says
- The change was a good idea: write it in the file, and then deploy

What you should not do is repair the job by hand. The next deployment would undo your work.
""",
    "12.5": """
To deploy to another target, you say its name:

```
databricks bundle deploy -t opening_night
```

`mode: production` is more strict, and changes other things:

| | development | production |
|---|---|---|
| Your name in front | Yes | No |
| Schedules and triggers | Paused | As in the file |
| Who should deploy | You | An automatic process, with a service principal |

To remove what a target created, there is `databricks bundle destroy -t opening_night`. It asks before it does it. Read the question.
""",
    # ------------------------------------------------------------ 13. Black Friday: no lessons, only where to look
    "13.1": "You have seen this kind of problem in missions 1.7, 2.1 and 2.3.",
    "13.2": "You have seen this kind of problem in missions 2.1 and 2.3.",
    "13.3": "You have seen this kind of problem in missions 4.1, 4.2 and 3.6.",
    "13.4": "You have seen this kind of problem in missions 3.2, 3.3 and 3.4.",
    "13.5": "You have seen this kind of problem in missions 6.2 and 6.5.",
    "13.6": "You have seen this kind of problem in missions 7.2 and 7.6.",
}

# What the certification exam asks and the missions do not show. One heading per idea, always as a choice:
# when to use this and not that. Sources: the official exam guide and the Databricks documentation.
EXAM_NOTES = {
    1: ["""
### Which compute should I use?

| You need to | Use | Why |
|---|---|---|
| Explore data in a notebook | Serverless | Starts fast, nothing to configure |
| Run many SQL queries or dashboards | SQL warehouse, serverless if possible | Made for many people at once |
| Run something every night | Serverless or **jobs** compute | It ends when the run ends |
| Use RDDs, R, or special machine settings | Classic compute | Serverless does not support them |

**All-purpose** compute is for working interactively. It is billed at a different rate from jobs compute, and stays on until somebody stops it or the auto-termination does. A nightly job on all-purpose compute is a classic wrong answer.
""", """
### Who can share a classic cluster?

- **Standard** access mode: many people at once. Each one is isolated, and has only their own permissions
- **Dedicated** access mode: one person, or one group
""", """
### How do the pieces fit together?

| Piece | What it does |
|---|---|
| Cloud storage | Keeps the files. It exists without any compute |
| **Delta Lake** | Adds a log to those files: transactions, versions, history |
| **Unity Catalog** | One place for permissions, lineage and search, for all the workspaces attached to it |
| Compute | Reads and writes. You can turn it off, and the data stays |

If a question is about undoing a mistake in a table, think of Delta. If it is about who can see something, think of Unity Catalog.
"""],
    2: ["""
### Which tool should bring the data in?

| Where the data is | Use |
|---|---|
| Files in cloud storage, thousands of them, and a team that likes SQL | `COPY INTO` |
| Files in cloud storage, millions of them, or columns that change | **Auto Loader** |
| An application like Salesforce or Workday | **Lakeflow Connect**, managed connector |
| A database, with updates and deletes | **Lakeflow Connect**, database connector (change data capture) |
| Messages in Kafka | A streaming read |
| A small API with no connector | A notebook that calls it, scheduled as a job |
| One small file, once | Upload it on the screen |

A **managed** connector does everything for you. A **standard** connector gives you the connection, and you write the pipeline. Start with the most managed option that solves the problem.
""", """
### A new column appears. What does Auto Loader do?

You choose with `cloudFiles.schemaEvolutionMode`:

| Mode | What happens |
|---|---|
| `addNewColumns` (the default) | The stream **stops**, learns the column, and works after a restart |
| `rescue` | It goes on. The new data goes to the rescued data column |
| `failOnNewColumns` | It stops, and stays stopped until you change something |
| `none` | It goes on, and ignores the new column |

That is why people run Auto Loader in a job with retries: the restart is automatic.

If you want to fix the type of one column only, use `cloudFiles.schemaHints`.
""", """
### How does Auto Loader find new files?

- **Directory listing**: it looks through the folder. Simple, and slow when the folder is huge
- **File notification**: the storage tells it what is new. Best for large volumes. The recommended way to do it is called *file events*
""", """
### Reading a database directly

With JDBC, Spark reads the table in **one** piece, unless you tell it how to split it: `partitionColumn`, `lowerBound`, `upperBound` and `numPartitions`. Then several tasks read at the same time.
""", """
### Data whose shape keeps changing

- `VARIANT` is a column type that holds JSON without a fixed schema. Store it now, and decide later
- Images and PDFs go to a volume
- `COPY_OPTIONS ('force' = 'true')` makes `COPY INTO` load everything again, even files it knows
"""],
    3: ["""
### And in Python?

You solved this phase in SQL. The exam shows PySpark too. Phase 9 asks you the same kind of questions in Python, and ends with a dictionary of both.
""", """
### Joins and unions

| You want | Use |
|---|---|
| Only the rows with a match | inner join |
| All the rows of the left table | left join |
| The rows of the left table with **no** match | left anti join |
| Every combination: 10 rows and 7 rows give 70 | cross join |
| To match on two columns | `join(other, ["store_id", "day"])` |
| To put one table under the other | `union`, by position, or `unionByName`, by name |

In SQL, `UNION` removes duplicates and `UNION ALL` keeps them. In PySpark, `union` **keeps** them.
""", """
### Duplicates, and counting

- `distinct()` removes rows that are equal in every column
- `dropDuplicates(["order_id"])` keeps one row for each order, but you do not choose which. To choose, number them, as in mission 3.2
- `count(*)` counts rows. `count(x)` skips `NULL`
- `approx_count_distinct(x)` is an estimate: much faster on huge data, and not exact
- `df.summary()` shows count, mean, quartiles and more, in one go
""", """
### Why is my query slow? The shuffle

Some operations need rows from different machines together: joins, `GROUP BY`, `DISTINCT`. Moving them is called a **shuffle**, and it is the expensive part.

| Setting | What it controls |
|---|---|
| `spark.sql.shuffle.partitions` | How many pieces the data has after a shuffle. The default is 200 |
| `spark.default.parallelism` | The same idea, for the older RDD API |
| `spark.sql.autoBroadcastJoinThreshold` | Largest table that Spark copies to every machine by itself. The default is 10 MB, and -1 turns it off |
| Executor memory | Space for the work on each piece |
| Driver memory | Space for what comes back to the notebook, as with `collect()` |

A **broadcast join** copies the small table to every machine, so the large one does not move. After you change a setting, measure again.
""", """
### Which object for the gold layer?

| Object | Stores data? | Use it when |
|---|---|---|
| View | No, the query runs every time | It is quick, and must always be current |
| **Materialized view** | Yes, and it is refreshed | It is slow, and many people read it |
| **Streaming table** | Yes, it adds what is new | Rows only arrive, and never change |
| Table | Yes, you update it yourself | You need full control, with `MERGE` for example |
"""],
    4: ["""
### Clustering, partitions and maintenance

| | What to remember |
|---|---|
| **Liquid clustering** | Groups similar rows. You can change the columns later without rewriting the table |
| Partitions and `ZORDER` | The older ways. They cannot be combined with liquid clustering |
| `CLUSTER BY AUTO` | Databricks chooses the columns, from the queries people run |
| **Predictive optimization** | Runs `OPTIMIZE`, `VACUUM` and `ANALYZE` by itself, on **managed** tables |

`OPTIMIZE` combines small files. `VACUUM` deletes old ones, and with them the possibility of going back that far.
"""],
    5: ["""
### Pipeline or job?

| | What it does |
|---|---|
| **Pipeline** | Keeps a set of **tables** up to date. You describe them, and it finds the order |
| **Job** | Runs **tasks** of any kind, in the order you decide |

They work together: a pipeline is often one of the tasks in a job.
""", """
### Triggered or continuous?

- **Triggered**: it processes what is there, and stops. Cheaper, and right for most cases
- **Continuous**: it never stops, and new data appears within moments. It costs more, because the compute is always on
""", """
### Streaming table or materialized view?

Ask one question: **can the old rows change?**

- They only arrive, and never change: streaming table
- They change, or you need joins and totals over everything: materialized view

A **full refresh** starts again from zero. For a streaming table, that means reading all the files once more, so be sure that they still exist.
"""],
    6: ["""
### What starts the job?

| Trigger | Use it when |
|---|---|
| Scheduled | The **clock** decides: a report at 6:00 |
| File arrival | Files come at any time, to a volume or an external location |
| Table update | Another team updates a table, and you never know when |
| Continuous | One run must always be active |
| Manual | You, or another system, start it |

If the data decides, do not use a schedule that looks every five minutes. It costs more, and is still late.
""", """
### Kinds of task

A task can be a notebook, a Python file, a SQL query, a dashboard to refresh, a pipeline, or another job. SQL tasks run on a **SQL warehouse**. To show fresh numbers as soon as they exist: a pipeline task, and after it a dashboard task.
""", """
### Is it healthy?

Look at the **run history** before you look at the code. A job that took 20 minutes and now takes 70 usually has one task to blame. Compare it with the earlier runs: since when, and which task?

**Notifications** tell you about a failure. A **timeout** stops a task that hangs.
"""],
    7: ["""
### Managed or external?

| | Managed table | External table |
|---|---|---|
| Where the files are | Unity Catalog decides | A path that you choose |
| `DROP TABLE` | The files are removed after some days | **The files stay** |
| Predictive optimization | Yes | No |
| Use it | Almost always | When other systems need the same files |

- To convert: `ALTER TABLE t SET MANAGED`. It keeps the name, the permissions and the history
- To go back: `ALTER TABLE t UNSET MANAGED`, within 14 days
- Dropped by mistake? `UNDROP TABLE t`, within 7 days by default
""", """
### Privileges worth knowing

| Privilege | It allows |
|---|---|
| `USE CATALOG`, `USE SCHEMA` | Going in. Nothing works without them |
| `SELECT` | Reading a table or a view |
| `MODIFY` | Adding, changing and deleting rows |
| `CREATE TABLE`, `CREATE SCHEMA` | Making new objects |
| `READ VOLUME` | Reading files |
| `BROWSE` | Seeing that something exists, but not its data |

They are **inherited**: `SELECT` on a schema covers all its tables, including the ones that do not exist yet.

They **add up**: if Ana has access directly and through a group, taking one away leaves the other.
""", """
### People, groups and robots

- Give privileges to **groups**, not to people. When somebody changes teams, you move one person
- Automatic work uses a **service principal**: an identity that is nobody, and does not leave the company
- The **owner** of an object can do anything with it, and give access to others. A group can be an owner
""", """
### One table, or three hundred?

| | Mask or filter on the table | **ABAC** policy |
|---|---|---|
| Where you write it | On each table | Once, on a catalog or schema |
| How it finds the columns | You name them | By their **tags** |
| New tables | You have to remember them | Covered when they are tagged |
| Can the table owner remove it? | Yes | No, if it was made at a higher level |

Column mask: changes the **values** you see. Row filter: hides whole **rows**.
""", """
### A note about DENY

The exam guide mentions `DENY`, next to `GRANT` and `REVOKE`. The idea is simple: a denial wins over any grant.

In practice, it is more limited. When this was written (December 2026), the old `DENY` command did not work in Unity Catalog. There were new `DENY` **policies**, in beta, for a single privilege: the one to manage who has access. To stop somebody from reading a table, you still use `REVOKE`. Check the current documentation before your exam.
"""],
    8: ["""
### Git, step by step

1. Make a **branch**, so that your work does not disturb anyone
2. **Commit**: save a set of changes, with a message
3. **Push**: send your commits to the remote
4. Open a **pull request**: ask for a review, on GitHub or your Git provider
5. **Merge**: your changes go into the main branch
6. **Pull**: the others bring them to their own folders

A **Git folder** in Databricks does steps 1, 2, 3 and 6. Two branches that change the same lines cause a **conflict**, and a person has to choose.
""", """
### The bundle commands

| Command | What it does |
|---|---|
| `databricks bundle validate` | Checks the files. Changes nothing |
| `databricks bundle deploy -t prod` | Creates or updates everything in the target `prod` |
| `databricks bundle run nightly` | Runs what was deployed under that name |
| `databricks bundle destroy` | Deletes what was deployed |

The order is **validate, deploy, run**. Without `-t`, the default target is used.

They are now called **Declarative Automation Bundles**. You will still find the old name, *Databricks Asset Bundles*.
""", """
### One code, several places

A **variable** holds what changes from one target to another:

```yaml
variables:
  catalog:
    default: dev_cafe

targets:
  dev:
    default: true
  prod:
    variables:
      catalog: prod_cafe
```

In the rest of the file, you write `${var.catalog}`. What is inside a target wins over the general value. This is always better than two copies of the project.
""", """
### Automatic, and safe

- **CI** runs the tests on every pull request, before the merge
- **CD** deploys after the merge, with a **service principal** and not with somebody's account
- Passwords never go into the code. They live in a **secret scope**: `dbutils.secrets.get("my_scope", "db_password")`
- If somebody changes a deployed job by hand, the next deployment puts it back. The files are the truth
"""],
    9: ["""
### SQL and PySpark, side by side

A dictionary for the exam, which shows both:

| SQL | PySpark |
|---|---|
| `SELECT a, b` | `df.select("a", "b")` |
| `WHERE x > 1 AND y < 5` | `df.filter((col("x") > 1) & (col("y") < 5))` |
| `x * 2 AS y` | `df.withColumn("y", col("x") * 2)` |
| `x AS y` (rename) | `df.withColumnRenamed("x", "y")` |
| leave a column out | `df.drop("x")` |
| `coalesce(x, 0)` | `df.fillna({"x": 0})` |
| `GROUP BY k`, `sum(v)` | `df.groupBy("k").agg(sum("v"))` |
| `LEFT JOIN ... ON k` | `df.join(other, "k", "left")` |
| `explode(items)` | `df.withColumn("item", explode("items"))` |

A DataFrame never changes. Each line returns a **new** one. And nothing runs until you ask for a result, with `count`, `show` or a write.
""", """
### Now, or later?

| Transformations: only describe the work | Actions: make it happen |
|---|---|
| `select`, `filter`, `withColumn`, `join`, `groupBy`, `union` | `count`, `show`, `collect`, `first`, `write` |

That is why an error in your data can appear many lines after the line that caused it.

`collect()` and `toPandas()` bring **every** row to the driver. With a lot of data, that ends in an out of memory error. Use `limit` or summarise first.
""", """
### What if the table already exists?

| `df.write.mode(...)` | What it does |
|---|---|
| `"append"` | Adds the rows |
| `"overwrite"` | Replaces the table |
| `"ignore"` | Does nothing, and says nothing |
| `"errorifexists"` (the default) | Fails |

With `append`, a run that is repeated writes the rows twice. To add a new column to a Delta table, use `.option("mergeSchema", "true")`. To replace the columns too, use `overwrite` with `.option("overwriteSchema", "true")`.
""", """
### Mistakes the exam likes

| Wrong | Right |
|---|---|
| `(col("a") > 1) and (col("b") < 5)` | `(col("a") > 1) & (col("b") < 5)` |
| `col("a") == None` | `col("a").isNull()` |
| `df.drop("x")`, and then using `df` | `df = df.drop("x")` |
| `union` with columns in another order | `unionByName` |
""", """
### Your own functions

A **UDF** is a Python function that runs on each row. Spark cannot look inside it to make it faster, so look for a function in `F` first. There is almost always one.
"""],
    10: ["""
### Reading the Spark UI, in one table

The **Spark UI** shows what each machine did. In this phase you had its numbers in tables. These are the names on the screen:

| You see | It means | What helps |
|---|---|---|
| One task takes far longer than the others | **Skew**: one piece has most of the rows | Adaptive Query Execution, or a better key |
| `Spill (disk)` with large numbers | A piece does not fit in **memory** | More partitions, or more memory |
| Large `Shuffle Read` and `Write` | A lot of data moves between machines | Filter earlier, broadcast the small table |

To find skew, compare the **maximum** task time with the **75th percentile**. If the maximum is far above it, that is skew. If all the tasks are slow, it is something else.

**Adaptive Query Execution** (AQE) looks at the real sizes while the query runs, and splits the pieces that are too large.
""", """
### Where is it on the screen?

| Tab of the Spark UI | Look here for |
|---|---|
| Jobs | Which part took long, and when |
| **Stages** | The times of the tasks: skew, spill, shuffle |
| SQL / DataFrame | The plan of the query, and the kind of join it used |
| Executors | Memory and errors of each machine |

On serverless compute and SQL warehouses, you use the **query profile**: it shows the time and the rows of each step of one query.
""", """
### The cluster is the problem

| What happens | Likely cause | What to do |
|---|---|---|
| It does not start | The cloud has no more machines for you, or a permission is missing | Read the event log. Ask for a higher limit, or choose another machine type |
| An import fails, and the code did not change | A **library conflict**, or a new version | Fix the version. Install it for one notebook with `%pip` |
| Out of memory on the **driver** | `collect()` or `toPandas()` on too much data | Keep the work in Spark, and bring back a small result |
| Out of memory on an **executor** | Pieces that are too large, often from skew | More partitions, or more memory |
""", """
### More pieces, or fewer?

| | What it does |
|---|---|
| `repartition(200)` | Makes more pieces, or fewer, of about the same size. It needs a shuffle |
| `coalesce(10)` | Makes fewer, by joining the ones it has. No shuffle, but the pieces can be uneven |
"""],
    11: ["""
### Changing the path

| You want | Use |
|---|---|
| To try again after a short failure | **Retries** |
| One path if there are new rows, another if not | **If/else** condition |
| The same task for each of 40 stores | **For each**, with a limit on how many run together |
| A task that runs only in some situations | **Run if** |

**Run if** looks at the tasks before it. The options you will see most:

| Option | It runs when |
|---|---|
| All succeeded (the default) | everything went well |
| All done | everything ended, well or not. Good for cleaning up |
| At least one failed | something went wrong. Good for alerts |
| None failed | nothing failed, even if some were skipped |
""", """
### Tasks that talk to each other

Tasks do not share variables or temporary views. To pass a small value, one of them sets a **task value**, and the other reads it:

```python
dbutils.jobs.taskValues.set(key="new_rows", value=120)
dbutils.jobs.taskValues.get(taskKey="count_rows", key="new_rows")
```

For a value that you choose when the job starts, like a date, use a **job parameter**. The notebook reads it with `dbutils.widgets.get("run_date")`.

In the settings of another task, write `{{tasks.count_rows.values.new_rows}}`. It is the better way, because the notebook does not need to know the names of the other tasks. Task values are for **small** things: large data goes into a table.
""", """
### Which one is it?

| The story says | Think of |
|---|---|
| "It fails sometimes, and works the next minute" | Retries |
| "On Sundays there is nothing to load" | If/else |
| "The same notebook, for each of our 40 stores" | For each |
| "Delete the temporary files, even if it fails" | Run if: All done |
| "Load last Tuesday again" | A job parameter |
| "As soon as the other team finishes their table" | Table update trigger |
"""],
    12: ["""
### From an idea to production

| Step | Who does it |
|---|---|
| 1. Change the files in a branch | You |
| 2. `bundle deploy` to dev, and try it | You |
| 3. Open a pull request | You |
| 4. Run the tests and `bundle validate` | CI, automatically |
| 5. Review and merge | Somebody else |
| 6. `bundle deploy -t prod` | CD, automatically, with a service principal |

If a question asks why a person should not deploy to production from a laptop: nobody reviewed it, and it depends on that person's permissions.
""", """
### Where does the value come from?

A variable can get its value in several places. From the strongest to the weakest:

1. The command: `databricks bundle deploy --var="message=Hi"`
2. An environment variable: `BUNDLE_VAR_message`
3. A file called `variable-overrides.json`, if there is one
4. The target
5. The default

If none of them has a value, the deployment fails.
""", """
### What the CLI needs

- On your computer, you install it and sign in with `databricks auth login`. In the web terminal, both are already done
- In an automatic process, it signs in as a **service principal**, and the secrets come from the CI system, never from the files
"""],
}

# Objectives of the official exam guide (August 2026), in our own words, and where the game explains them.
STUDY_MAP = [
    ("Platform (6%)", [
        ("Main parts of the platform: architecture, Delta Lake, Unity Catalog", "Notes of phase 1; missions 1.1 and 4.1"),
        ("Types of compute, their limits and costs", "Notes of phase 1"),
    ]),
    ("Ingestion (21%)", [
        ("Batch, streaming and incremental loading", "Missions 2.1 to 2.4"),
        ("COPY INTO", "Missions 2.2 and 2.3"),
        ("Auto Loader, schema evolution, and how it finds files", "Missions 2.4 and 2.7; notes of phase 2"),
        ("Lakeflow Connect, managed and standard connectors", "Notes of phase 2"),
        ("Databases with JDBC, and REST APIs", "Notes of phase 2"),
        ("Choosing between the tools", "Notes of phase 2"),
        ("JSON, nested and unstructured data", "Missions 2.5 and 2.6; notes of phase 2"),
    ]),
    ("Transformation and modeling (22%)", [
        ("Cleaning bronze data into silver", "Missions 3.1, 9.1 and 9.2"),
        ("Joins and unions", "Missions 3.3, 3.4, 9.4 and 9.5; notes of phase 3"),
        ("Working with columns, rows and arrays", "Missions 2.5, 3.1 and 9.2; notes of phase 9"),
        ("Duplicates and aggregations", "Missions 3.2, 3.4, 3.5, 9.3, 9.6 and 9.7; notes of phase 3"),
        ("Basic tuning: shuffle, memory, broadcast", "Missions 10.2 and 10.3; notes of phases 3 and 10"),
        ("Tables, views, materialized views and streaming tables", "Missions 1.6, 5.1, 5.2 and 5.4; notes of phases 3 and 5"),
        ("Data quality rules", "Missions 4.5, 5.2 and 5.3"),
    ]),
    ("Lakeflow Jobs (16%)", [
        ("Retries, conditions and loops", "Missions 6.5 and 11.2 to 11.4; notes of phase 11"),
        ("Kinds of task and dependencies", "Missions 6.1, 6.2 and 11.2; notes of phase 6"),
        ("Schedules, file arrival and table update triggers", "Missions 6.6 and 11.6; notes of phase 6"),
        ("Clock or data: which trigger to choose", "Notes of phase 6"),
    ]),
    ("CI/CD (10%)", [
        ("Git folders: branches, commits, pull requests", "Notes of phase 8"),
        ("Variables and overrides for dev, test and prod", "Missions 8.3 and 12.2; notes of phases 8 and 12"),
        ("Bundles", "Missions 8.3, 8.4 and 12.1 to 12.5; notes of phase 8"),
        ("Databricks CLI", "Missions 12.1, 12.3 and 12.5; notes of phases 8 and 12"),
    ]),
    ("Troubleshooting and optimization (10%)", [
        ("Run history, and comparing with earlier runs", "Mission 10.4; notes of phase 6"),
        ("Job health, and finding what blocks the others", "Missions 6.3 and 6.4"),
        ("Spark UI: skew, shuffle and spill", "Missions 10.1 to 10.3; notes of phase 10"),
        ("Liquid clustering and predictive optimization", "Mission 4.6; notes of phase 4"),
        ("Clusters that do not start, libraries, memory", "Missions 10.5 and 10.6; notes of phase 10"),
    ]),
    ("Governance and security (15%)", [
        ("Managed and external tables", "Notes of phase 7"),
        ("GRANT and REVOKE, for users, groups and service principals", "Missions 7.1 and 7.2; notes of phase 7"),
        ("Column masks and row filters", "Missions 7.3 and 7.4"),
        ("ABAC policies", "Missions 7.5, 7.7 and 7.8; notes of phase 7"),
    ]),
]
