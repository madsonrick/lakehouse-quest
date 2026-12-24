"""Lakehouse Quest engine: saves, hints, checks and phase set-up."""
import base64
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

from pathlib import Path
from textwrap import dedent, fill

SAVE_VERSION = 1
GAME_SCHEMA = "horizon_quest"
RANKS = [(0, "Visitor"), (10, "Apprentice"), (30, "Data Engineer"), (70, "Senior Data Engineer"), (120, "Lakehouse Keeper")]


class NotYet(Exception):
    """The mission is not solved. The message tells the player why."""


class Result:
    """True or False for code, and nothing on the screen when it is the last line of a cell."""

    def __init__(self, ok):
        self.ok = bool(ok)

    def __bool__(self):
        return self.ok

    def __repr__(self):
        return ""

    def _ipython_display_(self):
        pass


def need(condition, message):
    if not condition:
        raise NotYet(message)


# ---------------------------------------------------------------- save codes
def encode_save(state):
    raw = json.dumps(state, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()[:8] + "." + base64.urlsafe_b64encode(raw).decode()


def decode_save(code):
    try:
        digest, body = "".join(code.split()).split(".", 1)
        raw = base64.urlsafe_b64decode(body)
        assert hashlib.sha256(raw).hexdigest()[:8] == digest
        return validate_save(json.loads(raw))
    except Exception:
        raise ValueError("This save code is damaged or incomplete. Copy the whole line and try again.") from None


def validate_save(state):
    if not isinstance(state, dict) or state.get("version") != SAVE_VERSION:
        raise ValueError("unsupported save")
    missions, events = state.get("missions"), state.get("events")
    if not isinstance(missions, dict) or not isinstance(events, list):
        raise ValueError("unsupported save")
    clean = {}
    for key, value in missions.items():
        if key in MISSIONS:                      # ignore missions this version does not know
            clean[key] = {"done": bool(value["done"]), "hints": max(0, min(3, int(value["hints"])))}
    clean_state = {"version": SAVE_VERSION, "missions": clean, "events": [str(e) for e in events]}
    known = {q[0] for q in bank().EXAM + bank().QUIZ}       # saves made before the exam existed have none of this
    clean_state["seen"] = [i for i in state.get("seen", []) if i in known]
    clean_state["missed"] = [i for i in state.get("missed", []) if i in known]
    clean_state["results"] = [{"date": str(r["date"]), "right": int(r["right"]), "total": int(r["total"]),
                               "sections": {str(k): [int(v[0]), int(v[1])] for k, v in r["sections"].items()}}
                              for r in state.get("results", [])]
    test = state.get("test")
    if test and all(i in known for i in test["ids"]):
        clean_state["test"] = test
    return clean_state


def new_save():
    return {"version": SAVE_VERSION, "missions": {}, "events": [], "seen": [], "missed": [], "results": []}


# ---------------------------------------------------------------- practice exam
EXAM_MINUTES = 90
PAGE = 9
_BANK = {}


def bank():
    """The question bank, in questions.py next to this file."""
    if not _BANK:
        path = Path(__file__).parent / "questions.py"
        exec(compile(path.read_text(), str(path), "exec"), _BANK)
    return _Bank(_BANK)


class _Bank:
    def __init__(self, values):
        self.SECTIONS, self.EXAM, self.QUIZ = values["SECTIONS"], values["EXAM"], values["QUIZ"]
        self.by_id = {q[0]: q for q in self.EXAM + self.QUIZ}


def draw_exam(seen, missed, chooser):
    """45 questions with the weights of the real exam.

    First the ones not seen yet, then the ones answered wrong last time, then any other.
    """
    chosen = []
    for section, (_, amount, _, _) in bank().SECTIONS.items():
        pool = [q[0] for q in bank().EXAM if q[1] == section]
        chooser.shuffle(pool)
        pool.sort(key=lambda i: (i in seen, i not in missed))      # a stable sort: random inside each group
        chosen += pool[:amount]
    chooser.shuffle(chosen)
    return chosen


def options(question_id, seed):
    """The four answers in the order of this test. The order depends only on the test and the question."""
    q = bank().by_id[question_id]
    answers = [q[3], *q[4]]
    random.Random(f"{seed}-{question_id}").shuffle(answers)
    return answers


def read_answers(text, total):
    """Reads '1b 2c', '1) b, 2) c' or one per line."""
    text = str(text)
    found = re.findall(r"(\d+)\s*[).:\-]?\s*([a-dA-D])(?![a-zA-Z0-9])", text)
    rest = re.sub(r"(\d+)\s*[).:\-]?\s*([a-dA-D])(?![a-zA-Z0-9])", "", text)
    if re.search(r"\w", rest) or not found:
        raise ValueError('Write the number and the letter of each answer, like this: quest.answer("1b 2c 3a")')
    wrong = [n for n, _ in found if not 1 <= int(n) <= total]
    if wrong:
        raise ValueError(f"There is no question {wrong[0]}. The questions go from 1 to {total}.")
    return {int(n): letter.lower() for n, letter in found}


# ---------------------------------------------------------------- game data
STORES = [(1, "Porto Alegre", "south"), (2, "Curitiba", "south"),
          (3, "Recife", "northeast"), (4, "Manaus", "north")]
PRODUCTS = [("lamp", 39.9), ("chair", 120.0), ("desk", 310.5), ("mug", 12.0), ("rug", 89.9)]


def sales_csv(month, first_id, orders):
    """Deterministic sales file, dirty on purpose: missing prices and repeated rows."""
    rows = []
    for i in range(orders):
        product, price = PRODUCTS[(i * 7 + month) % 5]
        rows.append(f"{first_id + i},{i % 4 + 1},{product},{'' if i % 17 == 5 else price},"
                    f"{i % 3 + 1},2026-{month:02d}-{i % 28 + 1:02d}")
    rows += rows[3:7]
    return "order_id,store_id,product,price,quantity,sale_date\n" + "\n".join(rows) + "\n", len(rows)


JAN_CSV, JAN_ROWS = sales_csv(1, 1000, 120)
FEB_CSV, FEB_ROWS = sales_csv(2, 2000, 80)

EVENTS = [{"event_id": i, "customer": {"id": 500 + i % 7, "channel": ["web", "app"][i % 2]},
           "items": [{"sku": f"SKU-{(i + k) % 9}", "qty": k + 1} for k in range(i % 3 + 1)]}
          for i in range(1, 31)]
FLAT_EVENTS = sorted((e["event_id"], e["customer"]["id"], it["sku"], it["qty"])
                     for e in EVENTS for it in e["items"])

BAD_RETURNS = {3: "N/A", 8: "ten reais"}
RETURN_ROWS = 12
RETURNS_CSV = "return_id,order_id,amount\n" + "".join(
    f"{i},{1000 + i},{BAD_RETURNS.get(i, i * 2.5)}\n" for i in range(1, RETURN_ROWS + 1))

LOYALTY = {"week_1": "member_id,points\n" + "".join(f"{i},{i * 10}\n" for i in range(1, 9)),
           "week_2": "member_id,points,coupon\n" + "".join(f"{i},{i * 5},{'MAY10' if i % 2 else ''}\n" for i in range(9, 14))}


# Phase 3: two date formats, untidy product names, corrected orders, missing prices
CATALOG_PRICES = {"lamp": 39.9, "chair": 120.0, "desk": 310.5, "mug": 12.0, "rug": 89.9}
P3_STORES = STORES + [(5, "Vitoria", "southeast")]          # opened yesterday, no sales yet
PRICE_UPDATES = [("lamp", 44.9, "change"), ("sofa", 899.0, "new"), ("mug", None, "discontinued")]


def _raw_orders():
    raw, final = [], {}
    names = list(CATALOG_PRICES) + ["gift card"]             # gift cards are not in the price list
    for i in range(90):
        order, store, name = 3000 + i, i % 4 + 1, names[(i * 5 + i // 7) % 6]
        month, day, qty = i % 3 + 1, i % 27 + 1, i % 4 + 1
        price = 50.0 if name == "gift card" else CATALOG_PRICES[name]
        shown = "" if i % 11 == 4 and name != "gift card" else str(price)
        date = f"{day:02d}/{month:02d}/2026" if i % 2 else f"2026-{month:02d}-{day:02d}"
        label = [name, name.upper(), f" {name} "][i % 3]
        raw.append((str(order), str(store), label, shown, str(qty), date, f"2026-04-01 08:{i % 60:02d}:00"))
        if i % 13 == 6:                                       # the shop corrected the quantity later
            qty += 5
            raw.insert(len(raw) - 1, (str(order), str(store), label, shown, str(qty), date, "2026-04-02 09:00:00"))
        final[order] = (order, store, name, price, qty, f"2026-{month:02d}-{day:02d}", bool(shown))
    return raw, final


RAW_ORDERS, FINAL_ORDERS = _raw_orders()


def _revenue_by_region():
    region = {i: r for i, _, r in P3_STORES}
    out = {r: [0, 0.0] for r in region.values()}
    for _, store, _, price, qty, _, _ in FINAL_ORDERS.values():
        out[region[store]][0] += 1
        out[region[store]][1] += price * qty
    return {r: (n, round(v, 2)) for r, (n, v) in out.items()}


def _top_products():
    total = {}
    for _, _, name, price, qty, date, _ in FINAL_ORDERS.values():
        total[(date[:7], name)] = total.get((date[:7], name), 0) + price * qty
    out = set()
    for month in {m for m, _ in total}:
        best = sorted(((v, n) for (m, n), v in total.items() if m == month), reverse=True)[:2]
        out |= {(month, n, place) for place, (_, n) in enumerate(best, 1)}
    return out


# Phase 4
INVENTORY = {"lamp": 40, "chair": 25, "desk": 8, "mug": 200, "rug": 15, "sofa": 3}     # the right numbers

# Phase 7
CUSTOMERS = [(1, "Ana", "ana@example.com", "south"), (2, "Bruno", "bruno@example.com", "north"),
             (3, "Carla", "carla@example.com", "south"), (4, "Davi", "davi@example.com", "northeast")]

PRIVATE_TAG = "horizon_quest_private"
PHONES = {"suppliers": [(1, "Lamp factory", "11 95550-0101"), (2, "Chair maker", "41 95550-0102")],
          "employees": [(1, "Rita", "11 95550-0201"), (2, "Saulo", "81 95550-0202"), (3, "Tania", "92 95550-0203")]}


# Phase 5: rows with a price of zero or less are mistakes
def _day(first, count):
    return [(first + i, i % 4 + 1, -1.0 if i % 9 == 4 else 0.0 if i % 13 == 7 else 10.0 + i, i % 3 + 1) for i in range(count)]


DAYS = {"day_1": _day(100, 40), "day_2": _day(200, 25)}


def _day_csv(day):
    return "order_id,store_id,price,quantity\n" + "".join(",".join(map(str, r)) + "\n" for r in DAYS[day])


# Phase 6
JOB_NAME = "horizon_quest_nightly"
LOAD_TASK = """# Databricks notebook source
# Task "load": converts the sales of the day to dollars
rate = spark.table("{schema}.exchange_rate").first()["rate"]
spark.sql(f"CREATE OR REPLACE TABLE {schema}.nightly_sales AS SELECT order_id, amount * {{rate}} AS usd FROM {schema}.sales")
"""
REPORT_TASK = """# Databricks notebook source
# Task "report": needs the table created by "load"
spark.sql("CREATE OR REPLACE TABLE {schema}.nightly_report AS SELECT count(*) AS orders, sum(usd) AS usd FROM {schema}.nightly_sales")
"""

# Phase 11
SMART_JOB = "horizon_quest_smart"
ARRIVALS = [("day_1", i, ["south", "north", "northeast"][i % 3], 10.0 * i) for i in range(1, 13)]     # nothing arrives on day_2
SMART_NOTEBOOKS = {
    "count_new": """# Databricks notebook source
# How many orders arrived on this day, and in which regions? The answers become task values.
dbutils.widgets.text("day", "day_1")
day = dbutils.widgets.get("day")
rows = spark.table("{schema}.arrivals").where(f"day = '{{day}}'")
dbutils.jobs.taskValues.set(key="new_rows", value=rows.count())
dbutils.jobs.taskValues.set(key="regions", value=sorted(r["region"] for r in rows.select("region").distinct().collect()))
""",
    "load_orders": """# Databricks notebook source
# Puts the orders of the day in a work table
dbutils.widgets.text("day", "day_1")
day = dbutils.widgets.get("day")
spark.sql(f"CREATE OR REPLACE TABLE {schema}.orders_today AS SELECT * FROM {schema}.arrivals WHERE day = '{{day}}'")
""",
    "region_report": """# Databricks notebook source
# Makes the report of one region
dbutils.widgets.text("region", "")
region = dbutils.widgets.get("region")
spark.sql(f"INSERT INTO {schema}.reports SELECT '{{region}}' AS region, sum(amount) AS total FROM {schema}.orders_today WHERE region = '{{region}}'")
""",
    "clean_up": """# Databricks notebook source
# Removes the work table
spark.sql("DROP TABLE IF EXISTS {schema}.orders_today")
""",
}

# Phase 13: the final boss. Several things are broken, and each one hides another
FRIDAY_JOB = "horizon_quest_friday"
FRIDAY_PRICES = {"lamp": 44.9, "chair": 120.0, "desk": 310.5, "mug": 12.0}
NEW_PRODUCT = ("gift box", 25.0)                          # added after the accident, so a RESTORE would lose it
VIPS = [(1, "Ulisses", "11 95550-0401", "south"), (2, "Vera", "92 95550-0402", "north"), (3, "Wagner", "41 95550-0403", "south")]


def _friday():
    """Three files. Store 9 is the website, which is not in `stores`. Some orders are corrected in a later file."""
    prices = FRIDAY_PRICES | dict([NEW_PRODUCT])
    names, files, final = list(prices), {1: [], 2: [], 3: []}, {}
    for i in range(90):
        order, store, name, qty = 5000 + i, [1, 2, 3, 4, 9][i % 5], names[(i * 3 + i // 5) % 5], i % 3 + 1
        shown = "" if i % 7 == 3 else str(prices[name])
        part = i // 30 + 1
        files[part].append((order, store, name, shown, qty, f"2026-11-27 {8 + part:02d}:{i % 60:02d}:00"))
        if i % 12 == 5:
            qty += 2
            files[min(3, part + 1)].append((order, store, name, shown, qty, f"2026-11-27 {14 + part:02d}:{i % 60:02d}:00"))
        final[order] = (store, name, qty, prices[name])
    return files, final


FRIDAY_FILES, FRIDAY_ORDERS = _friday()


def _friday_report(orders):
    region = {i: r for i, _, r in STORES} | {9: "online"}
    out = {}
    for store, _, qty, price in orders.values():
        n, total = out.get(region[store], (0, 0.0))
        out[region[store]] = (n + 1, round(total + qty * price, 2))
    return out


# Phase 12: the bundle has two mistakes
LAUNCH_JOB = "horizon_quest_launch"
LAUNCH_BUNDLE = """bundle:
  name: horizon_quest_bundle

targets:
  dev:
    mode: development
  prod:
    mode: production
    workspace:
      root_path: /Workspace/Users/${workspace.current_user.userName}/.bundle/${bundle.name}/${bundle.target}

resources:
  jobs:
    launch:
      name: horizon_quest_launch
      timeout_seconds: 600
      tasks:
        - task_key: greet
          environment_key: default
          spark_python_task:
            python_file: ./greeting.py
            parameters: ["Hello"]
      environments:
        - environment_key: default
          spec:
            environment_version: "2"
"""
GREET = "import sys\n\nprint(sys.argv[1])\n"
MESSAGES = {"dev": "This is a test", "prod": "Good morning, director"}

# Phase 9: the sign-up form was sent twice by some people, with other spaces and capitals
MEMBERS = [(1, "Ana Souza", "2026-01-15", 120), (2, "Bruno Lima", "2026-01-20", None), (3, "Carla Dias", "2026-02-03", 45),
           (4, "Davi Rocha", "2026-02-11", 300), (5, "Elisa Prado", "2026-02-28", None), (6, "Fabio Nunes", "2026-03-02", 15),
           (7, "Gina Castro", "2026-03-09", 80), (8, "Hugo Melo", "2026-03-10", 210), (9, "Iara Pinto", "2026-04-01", None),
           (10, "Joao Reis", "2026-04-12", 60), (11, "Katia Alves", "2026-04-13", 5), (12, "Luis Moura", "2026-04-30", 95)]
UNREADABLE_POINTS = {2: "", 5: "n/a", 9: "none"}


def _signup(member, style):
    number, name, joined, points = member
    year, month, day = joined.split("-")
    label = [name.lower(), f"  {name}", f"{name.upper()} "][style % 3]
    return str(number), label, f"{day}/{month}/{year}", UNREADABLE_POINTS.get(number, str(points))


SIGNUPS = [_signup(m, m[0]) for m in MEMBERS] + [_signup(MEMBERS[i], MEMBERS[i][0] + 1) for i in (1, 6, 10)]


def _visit(number, member, day):
    return number, member, f"2026-{5 + day // 30:02d}-{day % 30 + 1:02d}", 20.0 + number * 37 % 180


VISITS_NORTH = [_visit(100 + i, i % 14 + 1, i) for i in range(24)]                    # members 13 and 14 do not exist
VISITS_SOUTH = [(m, v, d, s, "MAY10" if v % 3 == 0 else None)                         # the columns are in another order
                for v, m, d, s in (_visit(200 + i, i * 5 % 14 + 1, 30 + i) for i in range(18))]
ALL_VISITS = {v: (m, d, s, "north") for v, m, d, s in VISITS_NORTH} | {v: (m, d, s, "south") for m, v, d, s, _ in VISITS_SOUTH}


# Phase 10: numbers like the ones in the Spark UI, made up for the game
def _stage_tasks():
    rows = []
    for t in range(40):
        rows.append((1, t, 9 + t % 5, 48 + t % 7, 0))                                 # healthy
        rows.append((2, t, 412, 6800, 900) if t == 23 else (2, t, 8 + t % 6, 50 + t % 9, 0))      # one task has it all
        rows.append((3, t, 95 + t % 11, 1900 + t * 3, 650 + t % 40))                  # does not fit in memory
        rows.append((4, t, 300 + t % 9, 20 + t % 4, 0))                               # slow, but evenly
    return rows


STAGE_TASKS = _stage_tasks()
JOINS = [(1, "clicks", 84000, "countries", 1), (2, "sales", 52000, "returns", 31000), (3, "stores", 2, "visits", 9700),
         (4, "payments", 41000, "customers", 5200), (5, "sales", 52000, "products", 8), (6, "coupons", 640, "visits", 9700)]
BROADCAST_LIMIT_MB = 10


def _job_history():
    rows = []
    for day in range(1, 21):
        minutes = {"load_files": 24 + day % 3, "clean": 7 + day % 2, "join_customers": 6 + day % 2 + (46 if day >= 12 else 0),
                   "report": 41 if day == 5 else 4}
        rows += [(f"2026-03-{day:02d}", task, m) for task, m in minutes.items()]
    return rows


JOB_HISTORY = _job_history()
CLUSTER_EVENTS = [
    ("marketing", 1, "Start requested by ana"),
    ("marketing", 2, "Asking the cloud provider for 40 machines"),
    ("marketing", 3, "Refused: this account may use 64 cores in this region, and 60 are already in use"),
    ("marketing", 4, "Terminated"),
    ("finance", 1, "Start requested by bruno"),
    ("finance", 2, "Asking the cloud provider for 4 machines"),
    ("finance", 3, "4 machines are ready"),
    ("finance", 4, "Running the init script install_drivers.sh"),
    ("finance", 5, "The init script ended with exit code 1: package not found"),
    ("finance", 6, "Terminated"),
    ("research", 1, "Start requested by carla"),
    ("research", 2, "Request refused: carla has no permission to use the policy big_machines"),
]
CAUSES = [("cloud_limit", "The cloud account has reached its limit of machines"),
          ("init_script", "A script that runs at the start failed"),
          ("permission", "The person is not allowed to do this"),
          ("out_of_memory", "The machines are too small for the work")]
CLUSTER_CAUSES = {"marketing": "cloud_limit", "finance": "init_script", "research": "permission"}
CASES = [(1, "A notebook runs toPandas() on 200 million rows. The driver runs out of memory."),
         (2, "In a join, one task runs for 40 minutes and the other 199 finish in seconds. One customer has most of the rows."),
         (3, "Every task of a stage spills to disk, by about the same amount."),
         (4, "Nobody changed the code. Since yesterday, import fails, because a library has a new version."),
         (5, "A table has 90,000 files of 1 MB each. Every query on it starts slowly."),
         (6, "A join moves a table of 3 TB between the machines, to meet a table of 5 MB.")]
TREATMENTS = [("pin_version", "Say exactly which version of the library to install"),
              ("broadcast", "Send a copy of the small table to every machine"),
              ("summarise_first", "Do the work in Spark, and bring back only a small result"),
              ("optimize", "Combine small files into larger ones"),
              ("split_skew", "Let Adaptive Query Execution split the piece that is too large"),
              ("more_partitions", "Cut the data into more, smaller pieces"),
              ("bigger_warehouse", "Buy the largest SQL warehouse there is")]
PRESCRIPTIONS = {1: "summarise_first", 2: "split_skew", 3: "more_partitions", 4: "pin_version", 5: "optimize", 6: "broadcast"}

# Phase 8
GOOD_DISCOUNT = """def final_price(price, percent):
    if not 0 <= percent <= 100:
        raise ValueError("percent must be between 0 and 100")
    return round(price * (1 - percent / 100), 2)
"""
BROKEN_DISCOUNTS = {
    "it ignores the discount": GOOD_DISCOUNT.replace("price * (1 - percent / 100)", "price"),
    "it accepts a discount of 150%": GOOD_DISCOUNT.replace("<= 100:", "<= 1000:"),
    "it does not round to cents": GOOD_DISCOUNT.replace("round(price * (1 - percent / 100), 2)", "price * (1 - percent / 100)"),
}
HIDDEN_TESTS = """import pytest
from discounts import final_price

def test_normal():
    assert final_price(100, 10) == 90

def test_limits():
    assert final_price(80, 0) == 80 and final_price(80, 100) == 0

def test_rounding():
    assert final_price(9.99, 15) == 8.49

@pytest.mark.parametrize("percent", [-1, 101, 150])
def test_invalid(percent):
    with pytest.raises(ValueError):
        final_price(100, percent)
"""


def run_pytest(files):
    """Run pytest on some files in a separate process. Returns (passed everything, output)."""
    folder = tempfile.mkdtemp()
    try:
        for name, text in files.items():
            with open(f"{folder}/{name}", "w") as f:
                f.write(text)
        done = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", folder],
                              cwd=folder, capture_output=True, text=True, timeout=120)
        return done.returncode == 0, done.stdout + done.stderr
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def values(rows):
    """Rows as a SQL VALUES list."""
    def one(v):
        return "NULL" if v is None else f"'{v}'" if isinstance(v, str) else str(v)
    return ", ".join("(" + ", ".join(one(v) for v in r) + ")" for r in rows)


# ---------------------------------------------------------------- the game
class Quest:
    def __init__(self, spark):
        self.spark = spark
        catalog = spark.sql("SELECT current_catalog()").first()[0]
        self.catalog = "workspace" if catalog in ("hive_metastore", "samples", "system") else catalog
        self.sql(f"CREATE SCHEMA IF NOT EXISTS `{self.catalog}`.`{GAME_SCHEMA}`")
        self.sql(f"CREATE VOLUME IF NOT EXISTS `{self.catalog}`.`{GAME_SCHEMA}`.`saves`")
        self.save_path = f"/Volumes/{self.catalog}/{GAME_SCHEMA}/saves/save.json"
        self.phase = None
        self.users_root = "/Workspace/Users"
        self._client = None
        self.repo = Path(globals().get("__file__", ".")).resolve().parent.parent
        self.by_hand = None         # the tests put a function here, to play the missions that need a person
        self.state = self._read_save()

    # ---- helpers
    def sql(self, query):
        return self.spark.sql(query)

    def schema(self, phase):
        return f"horizon_quest_p{phase}"

    def landing(self, phase):
        return f"/Volumes/{self.catalog}/{self.schema(phase)}/landing"

    @property
    def client(self):
        """Databricks SDK client, used by the phases about pipelines and jobs."""
        if self._client is None:
            from databricks.sdk import WorkspaceClient
            self._client = WorkspaceClient()
        return self._client

    def folder(self, phase):
        if phase == 12:             # inside the Git folder of the game, because the bundle editor asks for one
            return f"{self.repo}/my_bundle"
        return f"{self.users_root}/{self.client.current_user.me().user_name}/{self.schema(phase)}"

    def _upload_notebook(self, path, text, language):
        from databricks.sdk.service import workspace
        self.client.workspace.import_(path=path, format=workspace.ImportFormat.SOURCE, overwrite=True,
                                      language=getattr(workspace.Language, language),
                                      content=base64.b64encode(text.encode()).decode())

    def _read(self, phase, name):
        path = f"{self.folder(phase)}/{name}"
        need(os.path.exists(path), f"There is no file at {path}")
        with open(path) as f:
            return f.read()

    def full(self, phase, name):
        return f"`{self.catalog}`.`{self.schema(phase)}`.`{name}`"

    def _schema_exists(self, phase):
        rows = self.sql(f"SHOW SCHEMAS IN `{self.catalog}` LIKE '{self.schema(phase)}'").collect()
        return len(rows) > 0

    def _table(self, phase, name):
        need(self._schema_exists(phase) and self.spark.catalog.tableExists(
            f"{self.catalog}.{self.schema(phase)}.{name}"),
            f"I can't find a table called `{name}` in `{self.schema(phase)}`.")
        return self.spark.table(self.full(phase, name))

    def _columns(self, df, *names):
        missing = [n for n in names if n not in df.columns]
        need(not missing, f"Missing column(s): {', '.join(missing)}. I found: {', '.join(df.columns)}.")

    def _operations(self, phase, name):
        return {r["operation"] for r in self.sql(f"DESCRIBE HISTORY {self.full(phase, name)}").collect()}

    # ---- saves
    def _read_save(self):
        if not os.path.exists(self.save_path):
            return new_save()
        try:
            with open(self.save_path) as f:
                return validate_save(json.load(f))
        except Exception:
            backup = self.save_path + ".broken"
            shutil.copyfile(self.save_path, backup)
            print(f"Your save could not be read. I kept a copy at {backup} and started a new game.\n"
                  "If you have a save code, run quest.load_save('...').")
            return new_save()

    def _write_save(self):
        with open(self.save_path, "w") as f:
            json.dump(self.state, f)

    def _entry(self, mission):
        return self.state["missions"].setdefault(mission, {"done": False, "hints": 0})

    def _event(self, name):
        if name not in self.state["events"]:
            self.state["events"].append(name)
            self._write_save()

    def is_done(self, mission):
        return self.state["missions"].get(mission, {}).get("done", False)

    def export_save(self):
        """Print a code that restores your progress in any account."""
        self._event("exported")
        code = encode_save({k: v for k, v in self.state.items() if k != "test"})    # a test in progress stays here
        print("Your save code (one line, keep it somewhere safe):\n")
        print(code)

    def load_save(self, code):
        """Restore progress from a save code."""
        self.state = decode_save(code)
        self._event("loaded")
        self._write_save()
        print("Save loaded. Run quest.start(n) to go back to a phase.")
        self.progress()

    # ---- phases
    def start(self, phase):
        """Open a phase, keeping whatever you already built there."""
        self._known(phase)
        self.phase = phase
        # Phase 1 asks the player to create the schema, so its absence is normal there.
        if not self._schema_exists(phase):
            self._build(phase)
        self._use(phase)
        info = PHASES[phase]
        print(f"PHASE {phase}: {info['title']}\n")
        print(f"  Catalog: {self.catalog}\n  Schema:  {self.schema(phase)}"
              + (f"\n  Files:   {self.landing(phase)}" if phase in (1, 2, 5, 13) else "")
              + (f"\n  Folder:  {self.folder(phase)}" if phase in (6, 8, 11, 12, 13) else "") + "\n")
        self._missions(phase)

    def restart(self, phase):
        """Delete everything in one phase and play it again."""
        self._known(phase)
        self._clear(phase)
        for m in PHASES[phase]["missions"]:
            self.state["missions"].pop(m, None)
        if phase == 0:
            self.state["events"] = []
        if phase == 12:
            self.state["events"] = [e for e in self.state["events"] if e != "meddled"]
        self._write_save()
        self._build(phase)
        self.start(phase)

    def rebuild(self, phase):
        """Reset the tables of a phase but keep your progress."""
        self._known(phase)
        self._clear(phase)
        self._build(phase)
        self.start(phase)

    def _clear(self, phase):
        """Empty a phase.

        A volume dropped and created again under the same name can stay unreadable for Spark
        until the session ends, so the volume is emptied instead of dropped. Phase 1 is the
        exception: there, creating the schema and the volume are missions.
        """
        if not self._schema_exists(phase):
            return
        if "clear" in PHASES[phase]:
            PHASES[phase]["clear"](self)
        where = f"`{self.catalog}`.`{self.schema(phase)}`"
        if phase == 1:
            self.sql(f"DROP SCHEMA IF EXISTS {where} CASCADE")
            print("Note: if dbutils cannot find a file that is there (mission 1.7), start a new session and run the first cell again.\n")
            return
        views = {r["viewName"] for r in self.sql(f"SHOW VIEWS IN {where}").collect() if not r["isTemporary"]}
        tables = {r["tableName"] for r in self.sql(f"SHOW TABLES IN {where}").collect() if not r["isTemporary"]}
        if phase == 5:
            self._drop_pipeline_tables((views | tables) - {"stores"})
            views, tables = set(), tables & {"stores"}
        for name in views:
            self.sql(f"DROP VIEW IF EXISTS {self.full(phase, name)}")
        for name in tables - views:
            self.sql(f"DROP TABLE IF EXISTS {self.full(phase, name)}")
        if os.path.isdir(self.landing(phase)):
            for item in os.listdir(self.landing(phase)):
                path = f"{self.landing(phase)}/{item}"
                shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)

    def _drop_pipeline_tables(self, names):
        """Remove streaming tables and materialized views left behind by a deleted pipeline.

        A new pipeline cannot take over tables that belonged to another one.
        """
        for name in sorted(names):
            errors = []
            for kind in ("MATERIALIZED VIEW", "TABLE", "VIEW"):
                if not self.spark.catalog.tableExists(f"{self.catalog}.{self.schema(5)}.{name}"):
                    break
                try:
                    self.sql(f"DROP {kind} IF EXISTS {self.full(5, name)}")
                except Exception as e:          # each kind of table only accepts its own DROP
                    errors.append(str(e).splitlines()[0])
            else:
                if self.spark.catalog.tableExists(f"{self.catalog}.{self.schema(5)}.{name}"):
                    raise RuntimeError(f"I could not remove {name} from the previous game: {errors}")

    def _known(self, phase):
        if phase not in PHASES:
            raise ValueError(f"There is no phase {phase!r}. Available: {', '.join(map(str, PHASES))}.")

    def _use(self, phase):
        self.sql(f"USE CATALOG `{self.catalog}`")
        if self._schema_exists(phase):
            self.sql(f"USE SCHEMA `{self.schema(phase)}`")

    def _build(self, phase):
        """Create the files of a phase and replay the missions already solved."""
        PHASES[phase]["setup"](self)
        done = [m for m in PHASES[phase]["missions"] if self.is_done(m)]
        if done:
            print("Rebuilding what you had finished in this phase...")
        if phase == 5:
            done = done[-1:]     # each solution contains the previous ones, and every run takes a minute
        if self.by_hand is None and any("manual" in MISSIONS[m] for m in done):
            print("The game cannot deploy for you. If you want the jobs back, deploy the bundle again.")
            done = [m for m in done if "manual" not in MISSIONS[m]]
        for m in done:
            self._use(phase)     # each time: the schema may have been created by the previous mission
            self.play_solution(m, rebuilding=True)

    def _put(self, phase, path, text):
        target = f"{self.landing(phase)}/{path}"
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w") as f:
            f.write(text)

    def deliver(self, what):
        """New files arrive in the landing volume."""
        deliveries = {"february": (2, "sales/sales_2026_02.csv", FEB_CSV),
                      "day_2": (5, "orders/day_2.csv", _day_csv("day_2")),
                      "coupons": (2, "loyalty/week_2.csv", LOYALTY["week_2"])}
        if what not in deliveries:
            raise ValueError(f"Unknown delivery. Available: {', '.join(deliveries)}.")
        phase, path, text = deliveries[what]
        if not self._schema_exists(phase):
            raise ValueError(f"Start phase {phase} first: quest.start({phase})")
        if what == "coupons" and not self.spark.catalog.tableExists(f"{self.catalog}.{self.schema(2)}.bronze_loyalty"):
            raise ValueError("Load the first file into bronze_loyalty before you ask for the next one.")
        self._put(phase, path, text)
        print(f"A new file arrived: {path}")

    # ---- pipelines (phase 5)
    def _pipeline_id(self):
        found = [p.pipeline_id for p in self.client.pipelines.list_pipelines(filter=f"name LIKE '{self.schema(5)}'")
                 if p.name == self.schema(5)]
        return found[0] if found else None

    def pipeline(self, code):
        """Save your SQL as the source of the phase 5 pipeline and run it."""
        from databricks.sdk.service import pipelines
        if not self._schema_exists(5):
            raise ValueError("Start phase 5 first: quest.start(5)")
        path = f"{self.folder(5)}/pipeline"
        self.client.workspace.mkdirs(self.folder(5))
        self._upload_notebook(path, "-- Databricks notebook source\n" + dedent(code).strip() + "\n", "SQL")
        if self._pipeline_id() is None:
            self.client.pipelines.create(
                name=self.schema(5), catalog=self.catalog, schema=self.schema(5), serverless=True, continuous=False,
                development=True,       # no automatic retries: the player sees the error at once
                libraries=[pipelines.PipelineLibrary(notebook=pipelines.NotebookLibrary(path=path))])
        return self.run_pipeline()

    def run_pipeline(self, minutes=15):
        """Run the phase 5 pipeline again, without changing its code."""
        pipeline = self._pipeline_id()
        if pipeline is None:
            raise ValueError("There is no pipeline yet. Create it with quest.pipeline(...)")
        from databricks.sdk.errors import ResourceConflict
        try:
            update = self.client.pipelines.start_update(pipeline).update_id
        except ResourceConflict:
            print("The pipeline is still busy with another run. Wait a minute and try again.")
            return Result(False)
        print("Running the pipeline. This takes about a minute...")
        deadline = time.time() + minutes * 60
        while time.time() < deadline:
            state = self.client.pipelines.get_update(pipeline, update).update.state.value
            if state in ("COMPLETED", "FAILED", "CANCELED"):
                break
            time.sleep(5)
        print(f"Pipeline: {state}")
        if state != "COMPLETED":
            events = self.client.pipelines.list_pipeline_events(pipeline, max_results=50)
            errors = [e.message for _, e in zip(range(50), events)
                      if e.level and e.level.value == "ERROR" and e.origin and e.origin.update_id == update]
            print("\n".join(errors[:3]) or "Open the pipeline in Jobs & Pipelines to see the error.")
        else:
            print(f"See it in Jobs & Pipelines, under the name {self.schema(5)}.")
        return Result(state == "COMPLETED")

    # ---- jobs (phase 6)
    def _job(self, name=JOB_NAME):
        found = list(self.client.jobs.list(name=name))
        need(found, f"There is no job called `{name}`.")
        need(len(found) == 1, f"There are {len(found)} jobs called `{name}`. Delete the extra ones in Jobs & Pipelines.")
        return self.client.jobs.get(found[0].job_id)

    # ---- deployed bundles (phase 12)
    def _deployed(self, target):
        """The job that the bundle created in a target, or None."""
        for job in self.client.jobs.list():
            name = job.settings.name or ""
            if name == LAUNCH_JOB if target == "prod" else name.startswith("[dev") and name.endswith(LAUNCH_JOB):
                return self.client.jobs.get(job.job_id)
        return None

    def meddle(self):
        """Somebody changes your deployed job by hand (phase 12)."""
        from databricks.sdk.service import jobs
        job = self._deployed("dev")
        if job is None:
            raise ValueError("There is no deployed job to change yet. Do mission 12.3 first.")
        self.client.jobs.update(job_id=job.job_id, new_settings=jobs.JobSettings(timeout_seconds=60))
        self._event("meddled")
        print("Somebody opened your job on the screen and set its time limit to 60 seconds. \"Just for a test.\"")

    # ---- missions
    def _mission(self, mission):
        mission = str(mission)
        if mission not in MISSIONS:
            raise ValueError(f"There is no mission {mission!r}. Run quest.progress() to see them all.")
        return mission, MISSIONS[mission]

    def check(self, mission):
        """Look at what you built and say whether the mission is solved."""
        mission, m = self._mission(mission)
        try:
            m["check"](self)
        except NotYet as e:
            print(f"NOT YET  {mission} {m['title']}\n\n{e}\n\nStuck? Run quest.hint(\"{mission}\")")
            return Result(False)
        entry = self._entry(mission)
        first_time = not entry["done"]
        entry["done"] = True
        self._write_save()
        self._use(int(mission.split(".")[0]))
        print(f"DONE  {mission} {m['title']}  {self._stars(mission)}")
        if first_time:
            print(f"\nGood to know: {m['lesson']}")
        phase = int(mission.split(".")[0])
        if first_time and all(self.is_done(x) for x in PHASES[phase]["missions"]):
            print(f"\n=== Phase {phase} complete: {PHASES[phase]['title']} ===")
            if phase == 13:
                print("The boss is down. The stores open at nine, and the numbers are right.")
            print(f"Rank: {self.rank()}. Run quest.export_save() to keep a copy of your progress.")
            if phase in {q[1] for q in bank().QUIZ}:
                print(f"Want to check what you remember? Run quest.quiz({phase}).")
        return Result(True)

    def hint(self, mission):
        """Show the next hint. The third one is the full solution."""
        mission, m = self._mission(mission)
        entry = self._entry(mission)
        if not entry["done"]:
            entry["hints"] = min(3, entry["hints"] + 1)
            self._write_save()
            level = entry["hints"]
        else:
            level = 3
        if level < 3:
            print(f"HINT {level} of 3\n\n{self._fill(mission, m['hints'][level - 1])}")
        else:
            print(f"HINT 3 of 3: one possible solution\n\n{self.solution(mission)}\n\nWhy: {m['lesson']}")

    def solution(self, mission):
        mission, m = self._mission(mission)
        return self._fill(mission, dedent(m["solution"]).strip())

    def _fill(self, mission, text):
        phase = int(mission.split(".")[0])
        for token, value in (("<LANDING>", self.landing), ("<CATALOG>", lambda _: self.catalog),
                             ("<SCHEMA>", self.schema), ("<FOLDER>", self.folder)):
            if token in text:
                text = text.replace(token, value(phase))
        return text

    def play_solution(self, mission, rebuilding=False):
        """Run the reference solution (used to rebuild a phase and by the autoplay test)."""
        text = self.solution(mission)
        if "manual" in MISSIONS[mission]:
            if self.by_hand is None:
                raise RuntimeError(f"Mission {mission} needs a person: {text}")
            return self.by_hand(mission)
        if rebuilding and "replay" in MISSIONS[mission]:
            text = self._fill(mission, dedent(MISSIONS[mission]["replay"]).strip())
        if text.startswith("%sql"):
            for statement in text[4:].split(";"):
                if statement.strip():
                    self.sql(statement.strip())
        else:
            names = {"spark": self.spark, "quest": self, "_file": LOYALTY["week_2"]}
            if "dbutils" in text:
                names["dbutils"] = self._dbutils()
            exec(compile(text, f"mission {mission}", "exec"), names)

    def _dbutils(self):
        """The dbutils of the notebook. It exists there, but not in this file."""
        try:
            from IPython import get_ipython
            return get_ipython().user_ns["dbutils"]
        except (ImportError, AttributeError, KeyError):
            return self.client.dbutils

    # ---- practice exam and quizzes
    def exam(self):
        """Start a practice exam, or go back to the one in progress."""
        test = self.state.get("test")
        if test and test["kind"] == "quiz":
            test = None
        if test is None:
            seed = random.randrange(10**9)
            test = {"kind": "exam", "seed": seed, "started": time.time(), "answers": {},
                    "ids": draw_exam(set(self.state["seen"]), set(self.state["missed"]), random.Random(seed))}
            self.state["test"] = test
            self._write_save()
            new = len(set(test["ids"]) - set(self.state["seen"]))
            print(f"PRACTICE EXAM: {len(test['ids'])} questions ({new} new to you), {EXAM_MINUTES} minutes. The clock is running.\n\n"
                  "Answer with quest.answer(\"1b 2c 3a\"). You can send a few at a time, and change your mind.\n"
                  "These questions were written for this game. They are not from the real exam.")
        elif self._minutes_left(test) <= 0:
            print("The time of this exam is over.")
            return self.finish(anyway=True)
        self._next_page(test)

    def quiz(self, phase):
        """Five questions about a phase. No clock and no stars."""
        ids = [q[0] for q in bank().QUIZ if q[1] == phase]
        if not ids:
            raise ValueError(f"There are quizzes for phases 1 to {max(q[1] for q in bank().QUIZ)}, like quest.quiz(3).")
        if self.state.get("test", {}).get("kind") == "exam":
            print("You have a practice exam in progress. Go back to it with quest.exam(), or end it with quest.finish().")
            return
        self.state["test"] = {"kind": "quiz", "seed": random.randrange(10**9), "started": time.time(), "answers": {}, "ids": ids}
        self._write_save()
        print(f"QUIZ: phase {phase}, {PHASES[phase]['title']}\n\nAnswer all five like this: quest.answer(\"1b 2c 3a 4d 5b\")")
        self._next_page(self.state["test"])

    def _test(self):
        if "test" not in self.state:
            raise ValueError("There is nothing to answer. Start with quest.exam(), or quest.quiz(n) for one phase.")
        return self.state["test"]

    def _minutes_left(self, test):
        return EXAM_MINUTES - (time.time() - test["started"]) / 60

    def _print_question(self, test, number):
        question = bank().by_id[test["ids"][number - 1]]
        mark = test["answers"].get(str(number))
        print("\n" + fill(f"{number}. {question[2]}", 96, subsequent_indent="   ") + (f"   (your answer: {mark})" if mark else ""))
        for letter, text in zip("abcd", options(question[0], test["seed"])):
            print(fill(f"{letter}) {text}", 96, initial_indent="   ", subsequent_indent="      "))

    def _next_page(self, test):
        total = len(test["ids"])
        missing = [n for n in range(1, total + 1) if str(n) not in test["answers"]]
        if test["kind"] == "exam":
            print(f"\nAnswered: {total - len(missing)} of {total}. Time left: {max(0, self._minutes_left(test)):.0f} minutes.")
        if not missing:
            print("You have answered everything. Look at any question again with quest.question(12), or end with quest.finish().")
            return
        for number in missing[:PAGE]:
            self._print_question(test, number)

    def question(self, number):
        """Show one question of the current test again."""
        test = self._test()
        if number not in range(1, len(test["ids"]) + 1):
            raise ValueError(f"The questions go from 1 to {len(test['ids'])}.")
        self._print_question(test, number)

    def answer(self, text):
        """Send answers, like "1b 2c 3a", and see the next questions."""
        test = self._test()
        if test["kind"] == "exam" and self._minutes_left(test) <= 0:
            print("Time is up. These last answers were not counted.")
            return self.finish(anyway=True)
        for number, letter in read_answers(text, len(test["ids"])).items():
            test["answers"][str(number)] = letter
        self._write_save()
        if test["kind"] == "quiz" and len(test["answers"]) == len(test["ids"]):
            return self.finish()
        self._next_page(test)

    def finish(self, anyway=False):
        """End the current test and see the result, with an explanation of each mistake."""
        test = self._test()
        missing = len(test["ids"]) - len(test["answers"])
        if missing and not anyway:
            print(f"{missing} question(s) without an answer count as wrong. To end now, run quest.finish(anyway=True).")
            return
        sections, mistakes = {}, []
        for number, question_id in enumerate(test["ids"], 1):
            question = bank().by_id[question_id]
            chosen = test["answers"].get(str(number))
            given = options(question_id, test["seed"])["abcd".index(chosen)] if chosen else None
            tally = sections.setdefault(str(question[1]), [0, 0])
            tally[1] += 1
            if given == question[3]:
                tally[0] += 1
            else:
                mistakes.append((number, question, given))
        right, total = sum(v[0] for v in sections.values()), len(test["ids"])
        print(f"RESULT: {right} of {total} ({100 * right / total:.0f}%)")
        if test["kind"] == "exam":
            self._report(sections)
            self.state["results"] = (self.state["results"] + [
                {"date": time.strftime("%Y-%m-%d"), "right": right, "total": total, "sections": sections}])[-10:]
            self.state["seen"] = sorted(set(self.state["seen"]) | set(test["ids"]))
            wrong = {question[0] for _, question, _ in mistakes}
            self.state["missed"] = sorted((set(self.state["missed"]) - set(test["ids"])) | wrong)
        for number, question, given in mistakes:
            print("\n" + fill(f"{number}. {question[2]}", 96, subsequent_indent="   "))
            print(fill(f"You said: {given or 'nothing'}", 96, initial_indent="   ", subsequent_indent="      "))
            print(fill(f"Right:    {question[3]}", 96, initial_indent="   ", subsequent_indent="      "))
            print(fill(f"Why:      {question[5]}", 96, initial_indent="   ", subsequent_indent="      "))
        if not mistakes:
            print("\nNot a single mistake. Well done.")
        del self.state["test"]
        self._write_save()

    def _report(self, sections):
        print()
        review = []
        for number, (name, _, weight, where) in bank().SECTIONS.items():
            right, total = sections.get(str(number), [0, 0])
            print(f"  {name:<34} {right:>2} of {total:<2}   {weight:>3} of the real exam")
            if total and right / total < 0.8:
                review.append((right / total, name, where))
        if review:
            print("\nReview first:")
            for _, name, where in sorted(review):
                print(f"  - {name}: {where}")
        print("\nThis is a practice score. The game cannot tell whether you will pass the real exam.")

    def results(self):
        """Show the scores of your practice exams."""
        if not self.state["results"]:
            print("No practice exams yet. Start one with quest.exam().")
        for r in self.state["results"]:
            print(f"{r['date']}   {r['right']} of {r['total']} ({100 * r['right'] / r['total']:.0f}%)")

    # ---- score
    def _stars(self, mission):
        entry = self.state["missions"].get(mission, {})
        return "*" * max(1, 3 - max(0, entry.get("hints", 0) - 1)) if entry.get("done") else ""

    def score(self):
        return sum(len(self._stars(m)) for m in MISSIONS)

    def rank(self):
        return [name for points, name in RANKS if self.score() >= points][-1]

    def _missions(self, phase):
        for m in PHASES[phase]["missions"]:
            print(f"  [{'x' if self.is_done(m) else ' '}] {m} {MISSIONS[m]['title']} {self._stars(m)}")

    def progress(self):
        """Show every phase, your stars and your rank."""
        print(f"Rank: {self.rank()}   Stars: {self.score()} of {3 * len(MISSIONS)}")
        for n, info in PHASES.items():
            print(f"\nPhase {n}: {info['title']}")
            self._missions(n)

    def help(self):
        print(dedent("""
            quest.start(n)          open a phase (safe to run again)
            quest.check("1.1")      check a mission
            quest.hint("1.1")       next hint; the third is the solution
            quest.progress()        stars and rank
            quest.deliver("...")    receive a new file (phases 2 and 5)
            quest.pipeline("...")   save and run your pipeline (phase 5)
            quest.run_pipeline()    run it again
            quest.meddle()          somebody changes your job (phase 12)
            quest.quiz(n)           five questions about a phase
            quest.exam()            practice exam: 45 questions, 90 minutes
            quest.answer("1b 2c")   answer the quiz or the exam
            quest.finish()          end the exam and see the result
            quest.results()         scores of your practice exams
            quest.export_save()     get a save code
            quest.load_save("...")  restore a save code
            quest.rebuild(n)        reset the tables of a phase, keep progress
            quest.restart(n)        erase a phase and play it again
            quest.uninstall()       how to remove the game
            """).strip())

    def uninstall(self, confirm=False):
        """Remove everything the game created."""
        names = [GAME_SCHEMA] + [self.schema(p) for p in PHASES]
        if not confirm:
            print("This permanently deletes these schemas and everything in them, including your save:\n  "
                  + "\n  ".join(names) + "\n\nIt also deletes the pipeline, the jobs and the workspace folders of phases 5, 6, 8, 11, 12 and 13, and the governed tag of phase 7."
                  "\n\nTo go ahead, run quest.uninstall(confirm=True)")
            return
        for phase, info in PHASES.items():
            if "clear" in info and self._schema_exists(phase):
                info["clear"](self)
        for phase in (8, 12):
            if self._schema_exists(phase) and os.path.isdir(self.folder(phase)):
                os.rmdir(self.folder(phase))
        for name in names:
            self.sql(f"DROP SCHEMA IF EXISTS `{self.catalog}`.`{name}` CASCADE")
        if _governed(self):
            self.client.tag_policies.delete_tag_policy(PRIVATE_TAG)
        print("Game removed. To install it again, start a new session first.")


# ---------------------------------------------------------------- set-up per phase
def setup_0(q):
    q.sql(f"CREATE SCHEMA IF NOT EXISTS `{q.catalog}`.`{q.schema(0)}`")


def setup_1(q):
    pass    # creating the schema is the first mission


def setup_2(q):
    q.sql(f"CREATE SCHEMA IF NOT EXISTS `{q.catalog}`.`{q.schema(2)}`")
    q.sql(f"CREATE VOLUME IF NOT EXISTS {q.full(2, 'landing')}")
    q._put(2, "sales/sales_2026_01.csv", JAN_CSV)
    for part in range(2):
        chunk = EVENTS[part * 15:(part + 1) * 15]
        q._put(2, f"events/events_{part + 1}.json", "".join(json.dumps(e) + "\n" for e in chunk))
    q._put(2, "returns/returns.csv", RETURNS_CSV)
    q._put(2, "loyalty/week_1.csv", LOYALTY["week_1"])


def _schema(q, phase):
    q.sql(f"CREATE SCHEMA IF NOT EXISTS `{q.catalog}`.`{q.schema(phase)}`")


def _give(q, phase, name, columns, rows):
    names = ", ".join(c.split()[0] for c in columns.split(", "))
    casts = ", ".join(f"CAST({c.split()[0]} AS {c.split()[1]}) AS {c.split()[0]}" for c in columns.split(", "))
    q.sql(f"CREATE OR REPLACE TABLE {q.full(phase, name)} AS SELECT {casts} FROM VALUES {values(rows)} AS v({names})")


def setup_3(q):
    _schema(q, 3)
    _give(q, 3, "raw_orders", "order_id STRING, store_id STRING, product STRING, price STRING, quantity STRING, "
          "sale_date STRING, updated_at STRING", RAW_ORDERS)
    _give(q, 3, "stores", "store_id INT, city STRING, region STRING", P3_STORES)
    _give(q, 3, "price_list", "product STRING, list_price DOUBLE", list(CATALOG_PRICES.items()))
    _give(q, 3, "price_updates", "product STRING, new_price DOUBLE, action STRING", PRICE_UPDATES)
    _give(q, 3, "live_prices", "product STRING, list_price DOUBLE", list(CATALOG_PRICES.items()))


def setup_4(q):
    _schema(q, 4)
    inventory = q.full(4, "inventory")
    start = [(k, v - 10 if k == "mug" else v) for k, v in INVENTORY.items() if k != "sofa"]
    _give(q, 4, "inventory", "product STRING, stock INT", start)
    q.sql(f"UPDATE {inventory} SET stock = 200 WHERE product = 'mug'")
    q.sql(f"INSERT INTO {inventory} VALUES ('sofa', 3)")
    q.sql(f"UPDATE {inventory} SET stock = 0")                  # Friday, 17:58
    clicks = q.full(4, "clicks")
    _give(q, 4, "clicks", "click_id INT, store_id INT", [(i, i % 4 + 1) for i in range(20)])
    for part in range(1, 5):
        q.sql(f"INSERT INTO {clicks} VALUES {values([(part * 20 + i, i % 4 + 1) for i in range(20)])}")


def setup_7(q):
    _schema(q, 7)
    _give(q, 7, "stores", "store_id INT, city STRING, region STRING", STORES)
    _give(q, 7, "customers", "customer_id INT, name STRING, email STRING, region STRING", CUSTOMERS)
    _give(q, 7, "orders", "order_id INT, region STRING, amount DOUBLE",
          [(i, STORES[i % 4][2], 10.0 * i) for i in range(1, 21)])
    for name, rows in PHONES.items():
        _give(q, 7, name, "id INT, name STRING, phone STRING", rows)
    q.sql(f"GRANT MODIFY ON TABLE {q.full(7, 'customers')} TO `account users`")


def clear_7(q):
    """Remove the policies of the schema. The governed tag stays until the game is uninstalled."""
    schema = f"{q.catalog}.{q.schema(7)}"
    try:
        for policy in list(q.client.policies.list_policies("SCHEMA", schema, include_inherited=False)):
            q.client.policies.delete_policy("SCHEMA", schema, policy.name)
    except Exception as e:
        print(f"I could not remove the policies of {schema}: {str(e).splitlines()[0][:200]}")


def _governed(q):
    return PRIVATE_TAG in {t.tag_key for t in q.client.tag_policies.list_tag_policies()}


def setup_5(q):
    _schema(q, 5)
    q.sql(f"CREATE VOLUME IF NOT EXISTS {q.full(5, 'landing')}")
    _give(q, 5, "stores", "store_id INT, city STRING, region STRING", STORES)
    q._put(5, "orders/day_1.csv", _day_csv("day_1"))


def clear_5(q):
    pipeline = q._pipeline_id()
    if pipeline:
        # Without cascade, the tables stay. The raw call also works with older versions of the SDK.
        q.client.api_client.do("DELETE", f"/api/2.0/pipelines/{pipeline}", query={"cascade": "true"})
    _delete_folder(q, 5)


def setup_6(q):
    _schema(q, 6)
    _give(q, 6, "sales", "order_id INT, amount DOUBLE", [(i, 10.0 * i) for i in range(1, 11)])
    q.client.workspace.mkdirs(q.folder(6))
    schema = f"{q.catalog}.{q.schema(6)}"
    q._upload_notebook(f"{q.folder(6)}/load_sales", LOAD_TASK.format(schema=schema), "PYTHON")
    q._upload_notebook(f"{q.folder(6)}/build_report", REPORT_TASK.format(schema=schema), "PYTHON")


def clear_6(q):
    for job in list(q.client.jobs.list(name=JOB_NAME)):
        q.client.jobs.delete(job_id=job.job_id)
    _delete_folder(q, 6)


def setup_8(q):
    _schema(q, 8)
    # In this phase the player uses open(), so the game does too. A folder made through the API
    # can stay invisible to open() for a while.
    for attempt in range(10):
        try:
            os.makedirs(q.folder(8), exist_ok=True)
            with open(f"{q.folder(8)}/nightly_report.py", "w") as f:
                f.write("print('This is the nightly report')\n")
            return
        except OSError:
            if attempt == 9:
                raise
            time.sleep(3)


def clear_8(q):
    """Empty the folder, but keep it.

    Files written with open() reach the workspace a little later. If the folder is deleted
    in the meantime, that late write fails and stops the notebook.
    """
    _empty(q.folder(8))


def _empty(folder):
    for name in os.listdir(folder) if os.path.isdir(folder) else []:
        path = f"{folder}/{name}"
        shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)


def _delete_folder(q, phase):
    from databricks.sdk.errors import NotFound
    try:
        q.client.workspace.delete(q.folder(phase), recursive=True)
    except NotFound:
        pass


def setup_9(q):
    _schema(q, 9)
    _give(q, 9, "signups", "member_id STRING, full_name STRING, joined STRING, points STRING", SIGNUPS)
    _give(q, 9, "visits_north", "visit_id INT, member_id INT, visit_date DATE, spent DOUBLE", VISITS_NORTH)
    _give(q, 9, "visits_south", "member_id INT, visit_id INT, visit_date DATE, spent DOUBLE, coupon STRING", VISITS_SOUTH)


def setup_10(q):
    _schema(q, 10)
    _give(q, 10, "stage_tasks", "stage_id INT, task_id INT, seconds INT, shuffle_read_mb INT, spill_disk_mb INT", STAGE_TASKS)
    _give(q, 10, "joins", "join_id INT, left_table STRING, left_mb INT, right_table STRING, right_mb INT", JOINS)
    _give(q, 10, "job_history", "run_date DATE, task_key STRING, minutes INT", JOB_HISTORY)
    _give(q, 10, "cluster_events", "cluster STRING, step INT, message STRING", CLUSTER_EVENTS)
    _give(q, 10, "causes", "cause STRING, meaning STRING", CAUSES)
    _give(q, 10, "cases", "case_id INT, symptom STRING", CASES)
    _give(q, 10, "treatments", "treatment STRING, meaning STRING", TREATMENTS)


def setup_11(q):
    _schema(q, 11)
    _give(q, 11, "arrivals", "day STRING, order_id INT, region STRING, amount DOUBLE", ARRIVALS)
    q.sql(f"CREATE TABLE IF NOT EXISTS {q.full(11, 'reports')} (region STRING, total DOUBLE)")
    q.client.workspace.mkdirs(q.folder(11))
    for name, text in SMART_NOTEBOOKS.items():
        q._upload_notebook(f"{q.folder(11)}/{name}", text.format(schema=f"{q.catalog}.{q.schema(11)}"), "PYTHON")


def clear_11(q):
    for job in list(q.client.jobs.list(name=SMART_JOB)):
        q.client.jobs.delete(job_id=job.job_id)
    _delete_folder(q, 11)


def setup_12(q):
    _schema(q, 12)
    os.makedirs(q.folder(12), exist_ok=True)
    for name, text in (("databricks.yml", LAUNCH_BUNDLE), ("greet.py", GREET)):
        with open(f"{q.folder(12)}/{name}", "w") as f:
            f.write(text)


def clear_12(q):
    """Remove what the bundle deployed, and what it remembers about it."""
    from databricks.sdk.errors import NotFound
    for job in [q._deployed("dev"), q._deployed("prod")]:
        if job:
            q.client.jobs.delete(job_id=job.job_id)
    try:
        me = q.client.current_user.me().user_name
        q.client.workspace.delete(f"/Workspace/Users/{me}/.bundle/horizon_quest_bundle", recursive=True)
    except NotFound:
        pass
    _empty(q.folder(12))


def setup_13(q):
    from databricks.sdk.service import jobs
    _schema(q, 13)
    q.sql(f"CREATE VOLUME IF NOT EXISTS {q.full(13, 'landing')}")
    head = "order_id,store_id,product,price,quantity,updated_at\n"
    for part, rows in FRIDAY_FILES.items():
        q._put(13, f"friday/part_{part}.csv", head + "".join(",".join(map(str, r)) + "\n" for r in rows))
    # part 1 was loaded twice, and part 3 never was
    loaded = [tuple(map(str, r)) + (f"part_{part}.csv",) for part in (1, 1, 2) for r in FRIDAY_FILES[part]]
    _give(q, 13, "bronze_sales", "order_id STRING, store_id STRING, product STRING, price STRING, quantity STRING, "
          "updated_at STRING, source_file STRING", loaded)
    _give(q, 13, "stores", "store_id INT, city STRING, region STRING", STORES)
    products = q.full(13, "products")
    _give(q, 13, "products", "product STRING, price DOUBLE", [(k, 39.9 if k == "lamp" else v) for k, v in FRIDAY_PRICES.items()])
    q.sql(f"UPDATE {products} SET price = 44.9 WHERE product = 'lamp'")
    q.sql(f"UPDATE {products} SET price = 0")
    q.sql(f"INSERT INTO {products} VALUES ('{NEW_PRODUCT[0]}', {NEW_PRODUCT[1]})")
    _give(q, 13, "vip_customers", "id INT, name STRING, phone STRING, region STRING", VIPS)
    q.sql(f"GRANT SELECT ON SCHEMA `{q.catalog}`.`{q.schema(13)}` TO `account users`")
    folder = q.folder(13)
    q.client.workspace.mkdirs(folder)
    for name in ("load_friday", "build_report"):
        q._upload_notebook(f"{folder}/{name}", f"# Databricks notebook source\nprint('{name}')\n", "PYTHON")
    q.client.jobs.create(name=FRIDAY_JOB, tasks=[
        jobs.Task(task_key=key, notebook_task=jobs.NotebookTask(notebook_path=f"{folder}/{name}"))
        for key, name in (("load", "load_friday"), ("report", "build_report"))])


def clear_13(q):
    q.sql(f"REVOKE SELECT ON SCHEMA `{q.catalog}`.`{q.schema(13)}` FROM `account users`")
    for job in list(q.client.jobs.list(name=FRIDAY_JOB)):
        q.client.jobs.delete(job_id=job.job_id)
    _delete_folder(q, 13)


# ---------------------------------------------------------------- checks
def check_0_1(q):
    df = q._table(0, "crew")
    q._columns(df, "name")
    rows = df.limit(5).collect()
    need(rows and all((r["name"] or "").strip() for r in rows), "The table exists, but `name` is empty.")


def check_0_2(q):
    df = q._table(0, "door")
    q._columns(df, "code")
    need([str(r["code"]) for r in df.limit(5).collect()] == ["7421"], "Wrong code. The door stays shut.")


def check_0_3(q):
    df = q._table(0, "coordinates")
    q._columns(df, "catalog_name", "schema_name")
    rows = [tuple(r) for r in df.select("catalog_name", "schema_name").limit(5).collect()]
    need(rows == [(q.catalog, q.schema(0))], f"I expected one row with your current catalog and schema, but found {rows}.")


def check_0_4(q):
    need("exported" in q.state["events"], "You have not exported a save yet: quest.export_save()")
    need("loaded" in q.state["events"], "Exported. Now load it back: quest.load_save(\"your code\")")


def check_1_1(q):
    need(q._schema_exists(1), f"There is no schema called `{q.schema(1)}` in `{q.catalog}`.")


def check_1_2(q):
    check_1_1(q)
    names = [r["volume_name"] for r in q.sql(f"SHOW VOLUMES IN `{q.catalog}`.`{q.schema(1)}`").collect()]
    need("landing" in names, f"There is no volume called `landing`. Volumes I found: {names or 'none'}.")


def check_1_3(q):
    path = f"{q.landing(1)}/stores.csv"
    need(os.path.exists(path), f"There is no file at {path}")
    with open(path) as f:
        lines = [line.strip() for line in f if line.strip()]
    need(lines and lines[0].replace(" ", "") == "store_id,city,region",
         "The first line must be the header: store_id,city,region")
    got = sorted(tuple(p.strip() for p in line.split(",")) for line in lines[1:])
    need(got == sorted((str(a), b, c) for a, b, c in STORES), f"The header is right, but the rows differ from the brief. I read {len(got)} row(s).")


def check_1_4(q):
    df = q._table(1, "stores")
    q._columns(df, "store_id", "city", "region")
    kind = dict(df.dtypes)["store_id"]
    need(kind in ("int", "bigint"), f"`store_id` is {kind}. IDs here should be a whole number type.")
    got = sorted(tuple(r) for r in df.select("store_id", "city", "region").limit(50).collect())
    need(got == sorted(STORES), f"The rows differ from the brief. I found {len(got)} row(s); I expected {len(STORES)}.")


def check_1_5(q):
    q._table(1, "stores")
    rows = q.sql(f"DESCRIBE TABLE EXTENDED {q.full(1, 'stores')}").collect()
    need(any(r["col_name"] == "Comment" and (r["data_type"] or "").strip() for r in rows), "The table has no comment yet.")
    first = next(r for r in rows if r["col_name"] == "region")
    need((first["comment"] or "").strip(), "The table is documented. Now add a comment to the `region` column.")


def check_1_6(q):
    check_1_1(q)
    rows = [r for r in q.sql(f"SHOW VIEWS IN `{q.catalog}`.`{q.schema(1)}`").collect() if r["viewName"] == "south_stores"]
    need(rows, "There is no view called `south_stores`.")
    need(any(not r["isTemporary"] for r in rows),
         "That is a temporary view. It disappears when your session ends. Create a permanent one.")
    df = q._table(1, "south_stores")
    q._columns(df, "city")
    got = sorted(r["city"] for r in df.select("city").collect())
    need(got == ["Curitiba", "Porto Alegre"], f"The view should return only the stores in the south. It returns {got}.")


def check_1_7(q):
    first, copy = f"{q.landing(1)}/stores.csv", f"{q.landing(1)}/backup/stores.csv"
    need(os.path.exists(copy), f"There is no file at {copy}" if os.path.exists(first) else
         "`stores.csv` is not in `landing` or in `landing/backup`. Mission 1.3 creates it.")
    need(os.path.isfile(copy), "`backup/stores.csv` is a folder. The second path of the copy should end with the name of the file.")
    need(os.path.exists(first), "The backup is there, but the original is gone. You moved it. A backup needs both.")
    with open(first) as a, open(copy) as b:
        need(a.read() == b.read(), "The two files are different. Copy it again.")


def _sales_rows(df):
    n = df.count()
    need(n != 2 * JAN_ROWS and n != 2 * JAN_ROWS + FEB_ROWS, f"{n} rows: January was loaded twice.")
    return n


def check_2_1(q):
    df = q._table(2, "bronze_sales")
    q._columns(df, "order_id", "store_id", "product", "price", "quantity", "sale_date", "source_file")
    n = _sales_rows(df)
    need(n in (JAN_ROWS, JAN_ROWS + FEB_ROWS),
         f"I expected {JAN_ROWS} rows and found {n}. Bronze keeps everything, including duplicates and missing prices.")
    bad = df.where("source_file IS NULL OR NOT source_file LIKE '%.csv'").count()
    need(bad == 0, "`source_file` must hold the path of the CSV each row came from.")


def check_2_2(q):
    df = q._table(2, "sales_copy")
    n = _sales_rows(df)
    need(n in (JAN_ROWS, JAN_ROWS + FEB_ROWS), f"I expected {JAN_ROWS} rows and found {n}.")
    need("COPY INTO" in q._operations(2, "sales_copy"), "The rows are right, but the table history shows no COPY INTO.")
    q._columns(df, "order_id", "price")


def check_2_3(q):
    need(os.path.exists(f"{q.landing(2)}/sales/sales_2026_02.csv"), "February has not arrived. Run quest.deliver('february') first.")
    n = _sales_rows(q._table(2, "sales_copy"))
    need(n != JAN_ROWS, "The new file is in the volume, but `sales_copy` still has only January.")
    need(n == JAN_ROWS + FEB_ROWS, f"I expected {JAN_ROWS + FEB_ROWS} rows and found {n}.")


def check_2_4(q):
    df = q._table(2, "bronze_events")
    n = df.count()
    need(n == len(EVENTS), f"I expected {len(EVENTS)} events and found {n}.")
    q._columns(df, "event_id", "customer", "items")
    need("STREAMING UPDATE" in q._operations(2, "bronze_events"),
         "The rows are right, but they were not written by a stream. Use Auto Loader (format `cloudFiles`).")


def check_2_5(q):
    df = q._table(2, "silver_events")
    q._columns(df, "event_id", "customer_id", "sku", "qty")
    kind = dict(df.dtypes)["qty"]
    need(kind in ("int", "bigint"), f"`qty` is {kind}. It should be a whole number type.")
    rows = df.selectExpr("CAST(event_id AS INT)", "CAST(customer_id AS INT)", "sku", "CAST(qty AS INT)").limit(500).collect()
    need(len(rows) == len(FLAT_EVENTS), f"I expected {len(FLAT_EVENTS)} rows, one per item, and found {len(rows)}.")
    need({tuple(r) for r in rows} == set(FLAT_EVENTS), "The row count is right, but some values are not.")


def check_2_6(q):
    df = q._table(2, "bronze_returns")
    q._columns(df, "return_id", "amount", "_rescued_data")
    kind = dict(df.dtypes)["amount"]
    need(kind == "double" or kind.startswith("decimal"), f"`amount` is {kind}. It should be numeric.")
    n = df.count()
    need(n == RETURN_ROWS, f"I expected {RETURN_ROWS} rows and found {n}. Bad rows must be kept, not dropped.")
    got = sorted(int(r[0]) for r in df.where("_rescued_data IS NOT NULL").select("return_id").collect())
    need(got == sorted(BAD_RETURNS), f"Rescued rows should be returns {sorted(BAD_RETURNS)}. I found {got}.")


def check_2_7(q):
    df = q._table(2, "bronze_loyalty")
    first, second = (text.strip().count("\n") for text in LOYALTY.values())
    need("STREAMING UPDATE" in q._operations(2, "bronze_loyalty"), "The table was not written by a stream. Use Auto Loader (format `cloudFiles`).")
    arrived = os.path.exists(f"{q.landing(2)}/loyalty/week_2.csv")
    need(arrived, "The first file is in. Now run quest.deliver(\"coupons\") and load again.")
    n = df.count()
    need("coupon" in df.columns, "The new column is not in the table yet. Did the load stop with an error about an unknown field? "
         "That is Auto Loader learning the column. Run the same cell once more.")
    need(n == first + second, f"I expected {first + second} rows and found {n}."
         + (" Some were loaded twice." if n > first + second else " The second file is not in yet. Run the load again."))
    need(df.where("coupon IS NOT NULL").count() > 0, "The column `coupon` is there, but it is empty.")


def _whole(df, *names):
    kinds = dict(df.dtypes)
    for n in names:
        need(kinds[n] in ("int", "bigint"), f"`{n}` is {kinds[n]}. It should be a whole number type.")


def _is_number(kind):
    return kind == "double" or kind.startswith("decimal")


def check_3_1(q):
    df = q._table(3, "orders_typed")
    q._columns(df, "order_id", "store_id", "product", "price", "quantity", "sale_date", "updated_at")
    kinds = dict(df.dtypes)
    _whole(df, "order_id", "store_id", "quantity")
    need(_is_number(kinds["price"]), f"`price` is {kinds['price']}. Use DOUBLE or DECIMAL.")
    need(kinds["sale_date"] == "date", f"`sale_date` is {kinds['sale_date']}. It should be a DATE.")
    need(kinds["updated_at"].startswith("timestamp"), f"`updated_at` is {kinds['updated_at']}. It should be a TIMESTAMP.")
    rows = df.selectExpr("order_id", "product", "CAST(sale_date AS STRING) AS d", "price").collect()
    need(len(rows) == len(RAW_ORDERS), f"I expected all {len(RAW_ORDERS)} rows and found {len(rows)}. Duplicates are for the next mission.")
    names = {r["product"] for r in rows}
    need(names == set(CATALOG_PRICES) | {"gift card"},
         f"Product names should be lowercase, with no spaces around them. I found: {sorted(map(str, names))}.")
    wrong = [r["order_id"] for r in rows if r["d"] != FINAL_ORDERS[r["order_id"]][5]]
    need(not wrong, f"{len(wrong)} dates are wrong or empty, for example in order {wrong[0] if wrong else ''}. There are two date formats.")
    need(sum(r["price"] is None for r in rows) == sum(r[3] == "" for r in RAW_ORDERS), "A missing price should be NULL for now, not zero.")


def check_3_2(q):
    df = q._table(3, "orders_unique")
    q._columns(df, "order_id", "quantity")
    rows = df.select("order_id", "quantity").collect()
    need(len(rows) == len(FINAL_ORDERS), f"I expected {len(FINAL_ORDERS)} orders, one row each, and found {len(rows)} rows.")
    wrong = [r[0] for r in rows if r[1] != FINAL_ORDERS[int(r[0])][4]]
    need(not wrong, f"One row per order, but {len(wrong)} kept the old quantity, for example order {wrong[0] if wrong else ''}. The latest correction wins.")


def check_3_3(q):
    df = q._table(3, "orders_priced")
    q._columns(df, "order_id", "price", "amount")
    rows = df.select("order_id", "price", "amount").collect()
    need(len(rows) == len(FINAL_ORDERS), f"I expected {len(FINAL_ORDERS)} rows and found {len(rows)}. Did the join lose or repeat any orders?")
    need(all(r[1] is not None for r in rows), "Some prices are still missing.")
    for r in rows:
        order = FINAL_ORDERS[int(r[0])]
        need(abs(float(r[1]) - order[3]) < 0.005, f"Order {r[0]}: price is {r[1]}, I expected {order[3]}.")
        need(r[2] is not None and abs(float(r[2]) - order[3] * order[4]) < 0.005, f"Order {r[0]}: `amount` should be price times quantity.")


def check_3_4(q):
    df = q._table(3, "revenue_by_region")
    q._columns(df, "region", "orders", "revenue")
    got = {r["region"]: (r["orders"], r["revenue"]) for r in df.collect()}
    expected = _revenue_by_region()
    need(set(got) == set(expected) and df.count() == len(expected),
         f"I expected one row for each of these regions: {', '.join(sorted(expected))}. I found: {', '.join(sorted(map(str, got)))}.")
    for region, (orders, revenue) in expected.items():
        need(got[region][0] == orders, f"{region}: {got[region][0]} orders, I expected {orders}.")
        need(got[region][1] is not None, f"{region}: revenue is NULL. No sales means zero.")
        need(abs(float(got[region][1]) - revenue) < 0.01, f"{region}: revenue is {got[region][1]}, I expected {revenue}.")


def check_3_5(q):
    df = q._table(3, "top_products")
    q._columns(df, "month", "product", "position")
    rows = [(str(r[0]), r[1], int(r[2])) for r in df.select("month", "product", "position").collect()]
    need(len(rows) == 6, f"Three months, two products each: I expected 6 rows and found {len(rows)}.")
    need(all(len(r[0]) == 7 for r in rows), f"`month` should look like 2026-01. I found {rows[0][0]}.")
    need(set(rows) == _top_products(), "Six rows, but not the right products. Rank by revenue inside each month.")


def check_3_6(q):
    df = q._table(3, "live_prices")
    got = {r["product"]: r["list_price"] for r in df.collect()}
    need("MERGE" in q._operations(3, "live_prices"), "The history of `live_prices` shows no MERGE yet.")
    need("mug" not in got, "The mug was discontinued, but it is still in `live_prices`.")
    need("sofa" in got, "The sofa is new, but it is not in `live_prices`.")
    expected = {**CATALOG_PRICES, "lamp": 44.9, "sofa": 899.0}
    del expected["mug"]
    need(got == expected and df.count() == len(expected), f"Not quite. I expected {expected} and found {got}.")


def _bad_version(q):
    updates = sorted(r["version"] for r in q.sql(f"DESCRIBE HISTORY {q.full(4, 'inventory')}").collect() if r["operation"] == "UPDATE")
    return updates[1]


def _stock(df):
    return {r["product"]: r["stock"] for r in df.collect()}


def check_4_1(q):
    df = q._table(4, "culprit")
    q._columns(df, "version")
    rows = [r["version"] for r in df.select("version").collect()]
    need(len(rows) == 1, f"I expected one row and found {len(rows)}.")
    need(int(rows[0]) == _bad_version(q), f"Version {rows[0]} did not break the table. Compare what each version did.")


def check_4_2(q):
    df = q._table(4, "inventory_before")
    q._columns(df, "product", "stock")
    got = _stock(df)
    need(any(got.values()), "Everything is still zero. Go back one more version.")
    need(got == INVENTORY, f"That is too far back. Something is missing or different: {got}.")


def check_4_3(q):
    need(_stock(q._table(4, "inventory")) == INVENTORY, "`inventory` does not have the right numbers yet.")
    need("RESTORE" in q._operations(4, "inventory"), "The numbers are right, but the history shows no RESTORE. Let Delta do it for you.")


def check_4_4(q):
    df = q._table(4, "inventory_test")
    need("CLONE" in q._operations(4, "inventory_test"), "`inventory_test` exists, but it is not a clone.")
    need(set(_stock(df).values()) == {0}, "Good clone. Now set every stock to 0 in `inventory_test`, to prove it is safe.")
    need(_stock(q._table(4, "inventory")) == INVENTORY, "Careful! The real `inventory` changed. Restore it and try again.")


def check_4_5(q):
    q._table(4, "inventory")
    keys = {r["key"]: r["value"] for r in q.sql(f"SHOW TBLPROPERTIES {q.full(4, 'inventory')}").collect()}
    rules = [v for k, v in keys.items() if k.startswith("delta.constraints.")]
    need(rules, "`inventory` has no CHECK constraint yet.")
    need(any("stock" in v for v in rules), "There is a constraint, but it does not mention `stock`.")


def check_4_6(q):
    df = q._table(4, "clicks")
    detail = q.sql(f"DESCRIBE DETAIL {q.full(4, 'clicks')}").first()
    need("store_id" in (detail["clusteringColumns"] or []), "`clicks` is not clustered by `store_id` yet.")
    need("OPTIMIZE" in q._operations(4, "clicks"), "The clustering is set, but the files were not reorganised yet. Run OPTIMIZE.")
    need(df.count() == 100, "`clicks` should still have its 100 rows.")


def _grants(q, kind, name, level):
    rows = q.sql(f"SHOW GRANTS ON {kind} {name}").collect()
    return {r["ActionType"].replace("_", " ") for r in rows
            if r["Principal"] == "account users" and r["ObjectType"].upper() == level}


def check_7_1(q):
    need("SELECT" in _grants(q, "TABLE", q.full(7, "stores"), "TABLE"), "`account users` cannot read `stores` yet.")
    schema = f"`{q.catalog}`.`{q.schema(7)}`"
    need("USE SCHEMA" in _grants(q, "SCHEMA", schema, "SCHEMA"),
         "They may read the table, but they cannot enter the schema. They also need USE SCHEMA.")


def check_7_2(q):
    left = _grants(q, "TABLE", q.full(7, "customers"), "TABLE")
    need(not left & {"MODIFY", "ALL PRIVILEGES"}, "`account users` can still change `customers`.")


def check_7_3(q):
    df = q._table(7, "customers")
    q._columns(df, "email")
    got = [r["email"] for r in df.select("email").collect()]
    need(len(got) == len(CUSTOMERS), f"`customers` should still have {len(CUSTOMERS)} rows.")
    need(set(got) == {"***@example.com"}, f"People outside hr_team should see ***@example.com. I see {got[0]}.")
    need(df.where("name = 'Ana'").count() == 1, "The other columns should not change.")


def check_7_4(q):
    got = {r["region"] for r in q._table(7, "orders").select("region").distinct().collect()}
    need(got, "Now nobody sees anything. The south should still be visible.")
    need(got == {"south"}, f"I can still see these regions: {', '.join(sorted(got))}.")


def check_7_5(q):
    q._table(7, "customers")
    rows = q.sql(f"SELECT column_name, tag_name FROM `{q.catalog}`.information_schema.column_tags "
                 f"WHERE schema_name = '{q.schema(7)}' AND table_name = 'customers'").collect()
    need(any(r["column_name"] == "email" and r["tag_name"] == "pii" for r in rows), "The `email` column has no tag called `pii` yet.")


def check_7_6(q):
    df = q._table(7, "customers_by_region")
    views = {r["viewName"] for r in q.sql(f"SHOW VIEWS IN `{q.catalog}`.`{q.schema(7)}`").collect() if not r["isTemporary"]}
    need("customers_by_region" in views, "`customers_by_region` is a table. It should be a view, so it never goes stale.")
    need(set(df.columns) == {"region", "customers"}, f"The view should only show `region` and `customers`. It shows: {', '.join(df.columns)}.")
    need({r["region"]: r["customers"] for r in df.collect()} == {"south": 2, "north": 1, "northeast": 1}, "The counts are not right.")
    need("SELECT" in _grants(q, "TABLE", q.full(7, "customers_by_region"), "TABLE")
         | _grants(q, "TABLE", q.full(7, "customers_by_region"), "VIEW"), "The view is right. Now let `account users` read it.")
    need("SELECT" not in _grants(q, "TABLE", q.full(7, "customers"), "TABLE"), "They should read the view, not the `customers` table.")


def check_7_7(q):
    if not _governed(q):
        time.sleep(5)           # a tag created a moment ago may not be on the list yet
    need(_governed(q), f"There is no governed tag called `{PRIVATE_TAG}` yet. If you have just created it, wait half a minute.")
    for table in PHONES:
        q._table(7, table)
        rows = q.sql(f"SELECT column_name, tag_name FROM `{q.catalog}`.information_schema.column_tags "
                     f"WHERE schema_name = '{q.schema(7)}' AND table_name = '{table}'").collect()
        need(any(r["column_name"] == "phone" and r["tag_name"] == PRIVATE_TAG for r in rows), f"The column `phone` of `{table}` does not have the tag yet.")


def check_7_8(q):
    check_7_7(q)
    for table, real in PHONES.items():
        seen = {r["phone"] for r in q._table(7, table).select("phone").collect()}
        need(not seen & {r[2] for r in real}, f"I can still read the phone numbers in `{table}`.")
    # Tomorrow's table: only a policy covers a table that did not exist when it was written
    new = q.full(7, "tomorrow")
    try:
        q.sql(f"CREATE OR REPLACE TABLE {new} AS SELECT 'Ulisses' AS name, '11 95550-0301' AS phone")
        q.sql(f"ALTER TABLE {new} ALTER COLUMN phone SET TAGS ('{PRIVATE_TAG}' = '')")
        for attempt in range(6):
            hidden = q.spark.table(new).first()["phone"] != "11 95550-0301"
            if hidden:
                break
            time.sleep(5)
    finally:
        q.sql(f"DROP TABLE IF EXISTS {new}")
    need(hidden, "Those two tables are safe. Then I made a new one, with the same tag, and I could read everything in it. "
         "Use one policy on the schema, and not a mask on each table.")


def _made_by_pipeline(q, name, kind):
    df = q._table(5, name)
    rows = q.sql(f"DESCRIBE TABLE EXTENDED {q.full(5, name)}").collect()
    found = next((r["data_type"] for r in rows if r["col_name"] == "Type"), "")
    need(found == kind, f"`{name}` is a {found.lower().replace('_', ' ')}. It should be a {kind.lower().replace('_', ' ')} made by the pipeline.")
    return df


def _arrived(q):
    return DAYS["day_1"] + (DAYS["day_2"] if os.path.exists(f"{q.landing(5)}/orders/day_2.csv") else [])


def _day_2_pending(q, n, expected):
    need(not (n == len(expected(DAYS["day_1"])) != len(expected(_arrived(q)))), "Day 2 arrived, but the pipeline has not run since. Run quest.run_pipeline().")


def _good(rows):
    return [r for r in rows if r[2] > 0]


def check_5_1(q):
    n = _made_by_pipeline(q, "bronze_orders", "STREAMING_TABLE").count()
    _day_2_pending(q, n, list)
    need(n == len(_arrived(q)), f"I expected {len(_arrived(q))} rows and found {n}.")


def _expectations(q, table):
    """Quality rules that the pipeline log reports for a table."""
    events = q.sql(f"SELECT details FROM event_log('{q._pipeline_id()}') WHERE event_type = 'flow_progress'").collect()
    rules = []
    for e in events:
        quality = (json.loads(e["details"]).get("flow_progress") or {}).get("data_quality") or {}
        rules += [r for r in quality.get("expectations") or [] if table in r.get("dataset", "")]
    return rules


def check_5_2(q):
    df = _made_by_pipeline(q, "silver_orders", "MATERIALIZED_VIEW")
    q._columns(df, "order_id", "store_id", "price", "quantity")
    need(df.where("CAST(price AS DOUBLE) <= 0").count() == 0, "There are still prices of zero or less in `silver_orders`.")
    n = df.count()
    _day_2_pending(q, n, _good)
    need(n == len(_good(_arrived(q))), f"I expected {len(_good(_arrived(q)))} rows and found {n}.")
    rules = _expectations(q, "silver_orders")
    need(rules, "The rows are right, but the pipeline has no quality rule. Use CONSTRAINT ... EXPECT instead of WHERE, so the dropped rows are counted.")


def check_5_3(q):
    df = _made_by_pipeline(q, "quarantine_orders", "MATERIALIZED_VIEW")
    q._columns(df, "order_id")
    bad = lambda rows: [r for r in rows if r[2] <= 0]
    got = [int(r[0]) for r in df.select("order_id").collect()]
    _day_2_pending(q, len(got), bad)
    need(sorted(got) == sorted(r[0] for r in bad(_arrived(q))), f"I expected the {len(bad(_arrived(q)))} rejected orders and found {len(got)}.")


def check_5_4(q):
    df = _made_by_pipeline(q, "gold_revenue", "MATERIALIZED_VIEW")
    q._columns(df, "region", "revenue")
    region = {i: r for i, _, r in STORES}

    def total(rows):
        out = {}
        for _, store, price, qty in _good(rows):
            out[region[store]] = round(out.get(region[store], 0) + price * qty, 2)
        return out
    got = {r["region"]: round(float(r["revenue"]), 2) for r in df.collect()}
    need(got != total(DAYS["day_1"]) or total(_arrived(q)) == got, "Day 2 arrived, but the pipeline has not run since. Run quest.run_pipeline().")
    need(got == total(_arrived(q)), f"I expected {total(_arrived(q))} and found {got}.")


def check_5_5(q):
    need(len(_arrived(q)) > len(DAYS["day_1"]), "Day 2 has not arrived. Run quest.deliver('day_2') first.")
    for check in (check_5_1, check_5_2, check_5_3, check_5_4):
        check(q)


def _tasks(q):
    return {t.task_key: t for t in q._job().settings.tasks or []}


def check_6_1(q):
    tasks = _tasks(q)
    need("load" in tasks, f"The job exists, but it has no task called `load`. Tasks: {', '.join(tasks) or 'none'}.")
    task = tasks["load"].notebook_task
    need(task and task.notebook_path.endswith(f"{q.schema(6)}/load_sales"), "The task `load` should run the notebook load_sales, in the phase folder.")


def check_6_2(q):
    check_6_1(q)
    tasks = _tasks(q)
    need("report" in tasks, "The job has no task called `report`.")
    task = tasks["report"]
    need(task.notebook_task and task.notebook_task.notebook_path.endswith(f"{q.schema(6)}/build_report"),
         "The task `report` should run the notebook build_report.")
    need("load" in {d.task_key for d in task.depends_on or []}, "Both tasks exist, but `report` does not wait for `load`.")


def _runs(q):
    return list(q.client.jobs.list_runs(job_id=q._job().job_id))


def check_6_3(q):
    need(_runs(q), "The job has never run. Start it first.")
    df = q._table(6, "incident")
    q._columns(df, "task")
    rows = [r["task"] for r in df.select("task").collect()]
    need(len(rows) == 1, f"I expected one row and found {len(rows)}.")
    need(rows == ["load"], f"`{rows[0]}` is not where it started. Look for the task that FAILED, not the ones that were only blocked by it.")


def check_6_4(q):
    runs = [q.client.jobs.get_run(r.run_id, include_history=True) for r in _runs(q)[:10]]
    need(runs, "The job has never run.")
    repaired = [r for r in runs if any(h.type and h.type.value == "REPAIR" for h in r.repair_history or [])]
    good = lambda r: r.state and r.state.result_state and r.state.result_state.value == "SUCCESS"
    need(repaired or not any(good(r) for r in runs), "It works now, but you started a new run. Repair the one that failed instead.")
    need(repaired, "No run was repaired yet.")
    need(any(good(r) for r in repaired), "The repair has not finished, or it failed again. What table is missing?")
    q._table(6, "nightly_report")


def check_6_5(q):
    load = _tasks(q).get("load")
    need(load and (load.max_retries or 0) >= 1, "The task `load` does not retry yet.")
    need(load.max_retries <= 5, f"{load.max_retries} retries is too many: a real error would repeat all night. Use 5 or fewer.")
    check_6_2(q)


def check_6_6(q):
    schedule = q._job().settings.schedule
    need(schedule, "The job has no schedule.")
    cron = schedule.quartz_cron_expression.split()
    need(len(cron) >= 6 and cron[1:3] in (["0", "2"], ["00", "02"]) and cron[3] in ("*", "?") and cron[4] == "*" and cron[5] in ("*", "?"),
         f"`{schedule.quartz_cron_expression}` is not every day at 2:00.")
    need(schedule.pause_status and schedule.pause_status.value == "PAUSED",
         "Right time. Now pause the schedule, so the game does not use your free quota every night.")


def _smart_tasks(q):
    return {t.task_key: t for t in q._job(SMART_JOB).settings.tasks or []}


def _runs_notebook(q, task, name):
    need(task.notebook_task and task.notebook_task.notebook_path.endswith(f"{q.schema(11)}/{name}"),
         f"The task `{task.task_key}` should run the notebook {name}, in the phase folder.")


def _waits(task, key):
    return next((d for d in task.depends_on or [] if d.task_key == key), None)


def check_11_1(q):
    job = q._job(SMART_JOB)
    default = {p.name: p.default for p in job.settings.parameters or []}
    need("day" in default, "The job has no parameter called `day`. It belongs to the job, not to the task.")
    need(default["day"] == "day_1", f"The default of `day` is '{default['day']}'. It should be day_1.")
    tasks = _smart_tasks(q)
    need("count_new" in tasks, "The job has no task called `count_new`.")
    _runs_notebook(q, tasks["count_new"], "count_new")


def check_11_2(q):
    check_11_1(q)
    tasks = _smart_tasks(q)
    need("any_new" in tasks and tasks["any_new"].condition_task, "The job has no If/else task called `any_new`.")
    need(_waits(tasks["any_new"], "count_new"), "`any_new` does not wait for `count_new`, so there is no number to look at.")
    condition = tasks["any_new"].condition_task
    need("tasks.count_new.values.new_rows" in condition.left.replace(" ", ""),
         f"The left side of the condition is `{condition.left}`. It should read the task value new_rows of count_new.")
    need((condition.op.value, condition.right.strip()) in (("GREATER_THAN", "0"), ("GREATER_THAN_OR_EQUAL", "1"), ("NOT_EQUAL", "0")),
         f"The condition is `{condition.op.value} {condition.right}`. It should be true when there is at least one new row.")
    need("load_orders" in tasks, "The job has no task called `load_orders`.")
    _runs_notebook(q, tasks["load_orders"], "load_orders")
    after = _waits(tasks["load_orders"], "any_new")
    need(after, "`load_orders` does not wait for `any_new`.")
    need(after.outcome == "true", "`load_orders` waits for `any_new`, but it should run only when the answer is true.")


def check_11_3(q):
    check_11_2(q)
    tasks = _smart_tasks(q)
    need("each_region" in tasks and tasks["each_region"].for_each_task, "The job has no For each task called `each_region`.")
    need(_waits(tasks["each_region"], "load_orders"), "`each_region` does not wait for `load_orders`.")
    loop = tasks["each_region"].for_each_task
    need("tasks.count_new.values.regions" in loop.inputs.replace(" ", ""),
         f"The inputs are `{loop.inputs}`. Read them from the task value regions of count_new, so that a new region needs no change.")
    _runs_notebook(q, loop.task, "region_report")
    given = (loop.task.notebook_task.base_parameters or {}).get("region", "")
    need(given.replace(" ", "") == "{{input}}", "The notebook does not receive its region. Give it a parameter `region` with the value {{input}}.")
    need((loop.concurrency or 1) >= 2, "It works, but one region at a time. Let at least two run together.")


def check_11_4(q):
    check_11_3(q)
    tasks = _smart_tasks(q)
    need("clean_up" in tasks, "The job has no task called `clean_up`.")
    _runs_notebook(q, tasks["clean_up"], "clean_up")
    need(_waits(tasks["clean_up"], "each_region"), "`clean_up` does not wait for `each_region`.")
    rule = tasks["clean_up"].run_if
    need(rule and rule.value == "ALL_DONE", "If a report fails, `clean_up` will not run. Change its Run if.")


def check_11_5(q):
    check_11_4(q)
    results = []
    for r in list(q.client.jobs.list_runs(job_id=q._job(SMART_JOB).job_id))[:10]:
        run = q.client.jobs.get_run(r.run_id)
        results.append({t.task_key: t.state.result_state.value if t.state and t.state.result_state else None for t in run.tasks or []})
    need(results, "The job has never run.")
    need(any(all(r.get(k) == "SUCCESS" for k in ("load_orders", "each_region", "clean_up")) for r in results),
         "I did not find a run in which everything worked. Run it with day_1, and wait for the end.")
    need(any(r.get("count_new") == "SUCCESS" and r.get("load_orders") == "EXCLUDED" for r in results),
         "The busy day worked. Now run it with day_2, when nothing arrived, and wait for the end.")


def check_11_6(q):
    trigger = q._job(SMART_JOB).settings.trigger
    need(trigger and trigger.table_update, "The job has no table update trigger.")
    names = trigger.table_update.table_names or []
    need(any(n.replace("`", "").endswith(f"{q.schema(11)}.arrivals") for n in names), f"The trigger looks at {', '.join(names) or 'no table'}. It should look at `arrivals`.")
    need(trigger.pause_status and trigger.pause_status.value == "PAUSED", "Right trigger. Now pause it, so the game does not use your free quota.")
    check_11_4(q)


def check_8_1(q):
    ok, output = run_pytest({"discounts.py": q._read(8, "discounts.py"), "test_hidden.py": HIDDEN_TESTS})
    failed = re.findall(r"^(?:FAILED|ERROR) \S*?(?:::(\w+))?(?:\[.*?\])?(?: |$)", output, re.M)
    about = {"test_normal": "10% off 100 should be 90", "test_limits": "0% and 100% should work",
             "test_rounding": "15% off 9.99 should be 8.49", "test_invalid": "a percent below 0 or above 100 should raise ValueError"}
    reasons = [about[f] for f in dict.fromkeys(failed) if f in about]
    need(ok, "Not yet: " + ("; ".join(reasons) if reasons else "I could not import final_price from discounts.py. Check for typing errors") + ".")


def check_8_2(q):
    tests = q._read(8, "test_discounts.py")
    ok, output = run_pytest({"discounts.py": GOOD_DISCOUNT, "test_discounts.py": tests})
    need(ok, "Your tests fail even with a correct final_price:\n\n" + output[-600:])
    passed = re.search(r"(\d+) passed", output)
    need(passed and int(passed[1]) >= 3, "I expected at least 3 tests.")
    for bug, code in BROKEN_DISCOUNTS.items():
        survived, _ = run_pytest({"discounts.py": code, "test_discounts.py": tests})
        need(not survived, f"I broke final_price on purpose ({bug}) and your tests did not notice.")


def _bundle(q, phase=8):
    import yaml
    text = q._read(phase, "databricks.yml")
    try:
        config = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise NotYet(f"databricks.yml is not valid YAML: {e}")
    need(isinstance(config, dict), "databricks.yml is empty.")
    return config


def _dict(value):
    return value if isinstance(value, dict) else {}


def check_8_3(q):
    config = _bundle(q)
    need(_dict(config.get("bundle")).get("name"), "The bundle has no name (bundle > name).")
    targets = _dict(config.get("targets"))
    need({"dev", "prod"} <= set(targets), f"I expected the targets dev and prod. I found: {', '.join(map(str, targets)) or 'none'}.")
    dev, prod = _dict(targets["dev"]), _dict(targets["prod"])
    need(dev.get("mode") == "development", "`dev` should use mode: development.")
    need(prod.get("mode") == "production", "`prod` should use mode: production.")
    need(dev.get("default") is True and not prod.get("default"), "`dev` should be the default target, so nobody deploys to production by accident.")


def check_8_4(q):
    config = _bundle(q)
    jobs = _dict(_dict(config.get("resources")).get("jobs"))
    need(jobs, "There is no job in the bundle (resources > jobs).")
    paths = []
    for job in jobs.values():
        for task in _dict(job).get("tasks") or []:
            need(_dict(task).get("task_key"), "Every task needs a task_key.")
            paths.append(str(_dict(task.get("spark_python_task")).get("python_file", "")))
    need(any(paths), "No task runs a Python file (spark_python_task > python_file).")
    need(not any(p.startswith("/") for p in paths), "Use a relative path, like ./nightly_report.py. An absolute path only works on your machine.")
    need(any(os.path.normpath(p) == "nightly_report.py" for p in paths), "The job should run ./nightly_report.py.")
    check_8_3(q)


def check_9_1(q):
    df = q._table(9, "big_visits")
    q._columns(df, "visit_id", "member_id", "spent")
    need(len(df.columns) == 3, f"I expected only three columns. I found: {', '.join(df.columns)}.")
    got = sorted(tuple(r) for r in df.select("visit_id", "member_id", "spent").collect())
    expected = sorted((v, m, s) for v, m, _, s in VISITS_NORTH if s > 100)
    need(len(got) == len(expected), f"I expected {len(expected)} visits of more than 100, and found {len(got)} rows.")
    need(got == expected, "The number of rows is right, but these are not the visits of more than 100.")


def check_9_2(q):
    df = q._table(9, "members_clean")
    q._columns(df, "member_id", "full_name", "joined", "points")
    _whole(df, "member_id", "points")
    kind = dict(df.dtypes)["joined"]
    need(kind == "date", f"`joined` is {kind}. It should be a DATE.")
    rows = df.selectExpr("member_id", "full_name", "CAST(joined AS STRING) AS joined", "points").collect()
    need(len(rows) == len(SIGNUPS), f"I expected all {len(SIGNUPS)} rows and found {len(rows)}. Duplicates are for the next mission.")
    right = {m[0]: m for m in MEMBERS}
    for r in rows:
        need(r["member_id"] in right, f"There is no member {r['member_id']} in `signups`.")
        _, name, joined, points = right[r["member_id"]]
        need(r["full_name"] == name, f"Member {r['member_id']}: the name is '{r['full_name']}', I expected '{name}'.")
        need(r["joined"] == joined, f"Member {r['member_id']}: `joined` is {r['joined']}, I expected {joined}. The day comes first in the form.")
        need(r["points"] == points, f"Member {r['member_id']}: `points` is {r['points']}, I expected {points}."
             + (" When it is not a number, leave it NULL for now." if points is None else ""))


def check_9_3(q):
    df = q._table(9, "members")
    q._columns(df, "member_id", "full_name", "joined", "points")
    rows = df.select("member_id", "full_name", "points").collect()
    need(len(rows) == len(MEMBERS), f"I expected {len(MEMBERS)} members, one row each, and found {len(rows)} rows."
         + (" Did you start from `members_clean`? In `signups`, the repeated rows are not equal." if len(rows) > len(MEMBERS) else ""))
    need(all(r["points"] is not None for r in rows), "Some `points` are still NULL. They should be 0.")
    got, expected = sorted(tuple(r) for r in rows), sorted((n, name, p or 0) for n, name, _, p in MEMBERS)
    need(got == expected, "One row per member, but some values changed. Only the NULL points should be different.")


def check_9_4(q):
    df = q._table(9, "visits")
    q._columns(df, "visit_id", "member_id", "visit_date", "spent", "coupon", "region")
    rows = {r["visit_id"]: (r["member_id"], r["region"], r["spent"]) for r in df.collect()}
    need(None not in rows, "Some visits have no `visit_id`.")
    need(not any(v < 100 for v in rows), "Some visits have the number of a member as their `visit_id`. "
         "The two tables have the same columns in a different order, and `union` only looks at the order.")
    need(df.count() == len(ALL_VISITS) == len(rows), f"I expected {len(ALL_VISITS)} rows and found {df.count()}.")
    need({r[1] for r in rows.values()} == {"north", "south"}, "`region` should be 'north' or 'south'.")
    need(rows == {v: (m, r, s) for v, (m, _, s, r) in ALL_VISITS.items()}, "All the visits are there, but some are in the wrong region or have other values.")
    need(df.where("coupon IS NOT NULL").count() == sum(r[4] is not None for r in VISITS_SOUTH), "The coupons of the south were lost on the way.")


def _last_visits():
    last = {}
    for number, (member, date, spent, _) in ALL_VISITS.items():
        last[member] = max(last.get(member, ("",)), (date, number, spent))
    return last


def check_9_5(q):
    df = q._table(9, "unknown_visits")
    q._columns(df, "visit_id", "member_id")
    known = {m[0] for m in MEMBERS}
    got = sorted(tuple(r) for r in df.select("visit_id", "member_id").collect())
    expected = sorted((v, r[0]) for v, r in ALL_VISITS.items() if r[0] not in known)
    need(not any(m in known for _, m in got), "Some of these visits belong to people who are in `members`. I want the ones that do not match.")
    need(got == expected, f"I expected {len(expected)} visits without a member and found {len(got)}.")


def check_9_6(q):
    df = q._table(9, "region_report")
    q._columns(df, "region", "visits", "members", "average_spent")
    got = {r["region"]: r for r in df.collect()}
    need(set(got) == {"north", "south"} and df.count() == 2, "I expected two rows, one for each region.")
    for region, r in got.items():
        mine = [v for v in ALL_VISITS.values() if v[3] == region]
        need(r["visits"] == len(mine), f"{region}: {r['visits']} visits, I expected {len(mine)}.")
        people = len({v[0] for v in mine})
        need(r["members"] == people, f"{region}: {r['members']} members, I expected {people}. Someone who came twice is still one person.")
        average = round(sum(v[2] for v in mine) / len(mine), 2)
        need(r["average_spent"] is not None and abs(float(r["average_spent"]) - average) < 0.006, f"{region}: the average is {r['average_spent']}, I expected {average}.")


def check_9_7(q):
    df = q._table(9, "last_visits")
    q._columns(df, "member_id", "visit_date", "spent")
    rows = df.selectExpr("member_id", "CAST(visit_date AS STRING) AS d", "spent").collect()
    expected = _last_visits()
    need(len(rows) == len(expected), f"I expected {len(expected)} rows, one for each member_id in `visits`, and found {len(rows)}.")
    unknown = [r[0] for r in rows if r[0] not in expected]
    need(not unknown, f"There is no member {unknown[0] if unknown else ''} in `visits`.")
    wrong = [r[0] for r in rows if (r[1], r[2]) != (expected[r[0]][0], expected[r[0]][2])]
    need(not wrong, f"One row each, but member {wrong[0] if wrong else ''} has another visit that is more recent.")


def _one(q, name, column):
    df = q._table(10, name)
    q._columns(df, column)
    rows = [r[0] for r in df.select(column).collect()]
    need(len(rows) == 1, f"I expected one row in `{name}` and found {len(rows)}.")
    return rows[0]


def check_10_1(q):
    stage = str(_one(q, "skewed_stage", "stage_id"))
    need(stage != "4", "Stage 4 is slow, but all its tasks take about the same time. That is not skew.")
    need(stage != "3", "In stage 3, all the tasks have about the same amount of work. That is not skew.")
    need(stage == "2", f"Stage {stage}? Look again: in which stage is the slowest task far from the others?")


def check_10_2(q):
    stage = str(_one(q, "spilling_stage", "stage_id"))
    need(stage != "2", "In stage 2, only one task spills, because it has most of the data. That is the skew of the last mission.")
    need(stage == "3", f"Stage {stage} does not spill to disk.")


def check_10_3(q):
    df = q._table(10, "broadcast_list")
    q._columns(df, "join_id", "small_table")
    got = {r["join_id"]: r["small_table"] for r in df.collect()}
    expected = {j: l if lm < rm else r for j, l, lm, r, rm in JOINS if min(lm, rm) <= BROADCAST_LIMIT_MB}
    extra, missing = sorted(set(got) - set(expected)), sorted(set(expected) - set(got))
    need(not extra, f"In join {extra[0] if extra else ''}, neither table is under the limit of {BROADCAST_LIMIT_MB} MB.")
    need(not missing, f"I expected {len(expected)} joins and found {len(got)}. The small table can be on either side.")
    wrong = [j for j in got if got[j] != expected[j]]
    need(not wrong and df.count() == len(expected), f"Join {wrong[0] if wrong else ''}: copy the small table, not the large one.")


def check_10_4(q):
    df = q._table(10, "slowdown")
    q._columns(df, "task_key", "since")
    rows = [(r[0], str(r[1])[:10]) for r in df.select("task_key", "since").collect()]
    need(len(rows) == 1, f"I expected one row and found {len(rows)}.")
    task, since = rows[0]
    need(task != "load_files", "`load_files` takes the longest, but it always did. What changed?")
    need(task != "report", "`report` had one bad day, and was fine the next. What changed, and stayed?")
    need(task == "join_customers", f"`{task}` takes the same time as before.")
    need(since == "2026-03-12", f"Right task. But was {since} the first slow day?")


def _matches(q, name, key, value, expected, allowed):
    df = q._table(10, name)
    q._columns(df, key, value)
    rows = df.select(key, value).collect()
    got = {r[0]: r[1] for r in rows}
    need(set(got) == set(expected) and len(rows) == len(expected), f"I expected {len(expected)} rows, one for each `{key}`, and found {len(rows)}.")
    unknown = sorted({str(v) for v in got.values()} - {a[0] for a in allowed})
    need(not unknown, f"I do not know '{unknown[0] if unknown else ''}'. Use one of: {', '.join(a[0] for a in allowed)}.")
    right = sum(got[k] == v for k, v in expected.items())
    need(right == len(expected), f"{right} of {len(expected)} are right.")


def check_10_5(q):
    _matches(q, "cluster_causes", "cluster", "cause", CLUSTER_CAUSES, CAUSES)


def check_10_6(q):
    _matches(q, "prescriptions", "case_id", "treatment", PRESCRIPTIONS, TREATMENTS)


def _launch(q):
    """The bundle of phase 12, and its only Python task."""
    config = _bundle(q, 12)
    job = _dict(_dict(_dict(config.get("resources")).get("jobs")).get("launch"))
    need(job.get("name") == LAUNCH_JOB, f"Keep the job `launch`, with the name {LAUNCH_JOB}.")
    tasks = job.get("tasks") or []
    need(tasks and _dict(_dict(tasks[0]).get("spark_python_task")), "Keep the task that runs the Python file.")
    return config, job, tasks[0]["spark_python_task"]


def check_12_1(q):
    config, _, task = _launch(q)
    path = str(task.get("python_file", ""))
    need(os.path.normpath(path) == "greet.py", f"The bundle runs {path}, but there is no such file in the folder.")
    targets = _dict(config.get("targets"))
    need({"dev", "prod"} <= set(targets), "Keep both targets, dev and prod.")
    need(_dict(targets["dev"]).get("default") is True and not _dict(targets["prod"]).get("default"),
         "The path is right. But if nobody says which target, which one is it? Make `dev` the default.")


def check_12_2(q):
    check_12_1(q)
    config, _, task = _launch(q)
    variable = _dict(config.get("variables")).get("message")
    need(variable is not None, "The bundle has no variable called `message` (variables > message > default).")
    need(_dict(variable).get("default") == MESSAGES["dev"], f"The default of `message` should be: {MESSAGES['dev']}")
    need(task.get("parameters") == ["${var.message}"], "The task does not use the variable yet: parameters: [\"${var.message}\"]")
    special = _dict(_dict(config["targets"]["prod"]).get("variables")).get("message")
    need(special == MESSAGES["prod"], f"In the target prod, `message` should be: {MESSAGES['prod']}")


def _message(job):
    task = (job.settings.tasks or [None])[0]
    return (task.spark_python_task.parameters or [None])[0] if task and task.spark_python_task else None


def check_12_3(q):
    check_12_2(q)
    job = q._deployed("dev")
    need(job, "I can't find the job of the target dev. Its name should look like [dev your_name] horizon_quest_launch. Did the deployment finish without errors?")
    need(_message(job) == MESSAGES["dev"], f"The job is there, but its message is: {_message(job)}. Deploy again, with the file as it is now.")
    runs = list(q.client.jobs.list_runs(job_id=job.job_id))
    need(runs, "Deployed. Now run it once.")
    need(any(r.state and r.state.result_state and r.state.result_state.value == "SUCCESS" for r in runs), "It has started, but no run has ended well yet. Wait a minute, or look at the error.")


def check_12_4(q):
    need("meddled" in q.state["events"], "Nobody has touched your job yet. Run quest.meddle()")
    job = q._deployed("dev")
    need(job, "The job of the target dev is gone. Deploy it again.")
    need(job.settings.timeout_seconds == 600, f"The time limit is still {job.settings.timeout_seconds} seconds. In the bundle, it is 600.")


def check_12_5(q):
    check_12_2(q)
    job = q._deployed("prod")
    need(job, "I can't find the job of the target prod. Its name is horizon_quest_launch, with nothing in front.")
    need(_message(job) == MESSAGES["prod"], f"The production job says: {_message(job)}. It should say: {MESSAGES['prod']}")
    need(q._deployed("dev"), "Production is there, but the dev job is gone. They should live side by side.")


def check_13_1(q):
    df = q._table(13, "evidence")
    q._columns(df, "file_name", "times_loaded")
    got = {str(r["file_name"]).split("/")[-1]: r["times_loaded"] for r in df.collect()}
    expected = {"part_1.csv": 2, "part_2.csv": 1, "part_3.csv": 0}
    need(set(got) == set(expected) and df.count() == 3,
         f"I expected one row for each file in the folder. I found: {', '.join(sorted(got)) or 'none'}. A file that was never loaded is not in `bronze_sales`.")
    wrong = [f for f in expected if got[f] != expected[f]]
    need(not wrong, f"{wrong[0] if wrong else ''} was not loaded {got[wrong[0]] if wrong else ''} time(s).")


def check_13_2(q):
    df = q._table(13, "bronze_sales")
    q._columns(df, "order_id", "store_id", "product", "price", "quantity", "updated_at")
    got = sorted((int(r[0]), int(r[1]), r[2]) for r in df.selectExpr("order_id", "quantity", "CAST(updated_at AS STRING)").collect())
    expected = sorted((r[0], r[4], r[5]) for rows in FRIDAY_FILES.values() for r in rows)
    need(len(got) >= len(expected), f"The files have {len(expected)} rows, and the table has {len(got)}. Something is still missing."
         + (" Corrections are rows too: they stay in bronze." if len(got) == len(FRIDAY_ORDERS) else ""))
    need(len(got) == len(expected), f"The files have {len(expected)} rows, and the table has {len(got)}. Something was loaded more than once.")
    need(got == expected, "The number of rows is right, but they are not the ones in the files.")


def check_13_3(q):
    df = q._table(13, "products")
    q._columns(df, "product", "price")
    got = {r["product"]: r["price"] for r in df.select("product", "price").collect()}
    need(NEW_PRODUCT[0] in got, f"The prices are back, but the {NEW_PRODUCT[0]} is gone. It was added after the accident, and the restore took it away."
         if got.get("lamp") else f"The {NEW_PRODUCT[0]} is gone.")
    need(all(got.values()), "Some prices are still zero.")
    need(got.get("lamp") != 39.9, "The lamp has an old price. It was changed, on purpose, shortly before the accident.")
    need(got == FRIDAY_PRICES | dict([NEW_PRODUCT]) and df.count() == len(got), f"Not quite. I found {got}.")


def check_13_4(q):
    df = q._table(13, "friday_report")
    q._columns(df, "region", "orders", "revenue")
    got = {r["region"]: (r["orders"], r["revenue"]) for r in df.collect()}
    expected = _friday_report(FRIDAY_ORDERS)
    need(None not in got, "One region has no name. Those are the orders of the website: call it `online`.")
    need("online" in got, "Where are the orders of the website? Store 9 is not in `stores`, and they were lost on the way.")
    need(set(got) == set(expected) and df.count() == len(expected), f"I expected these regions, one row each: {', '.join(sorted(expected))}. I found: {', '.join(sorted(got))}.")
    for region, (orders, revenue) in expected.items():
        need(got[region][0] == orders, f"{region}: {got[region][0]} orders, I expected {orders}."
             + (" An order that was corrected is still one order." if got[region][0] > orders else ""))
    for region, (orders, revenue) in expected.items():
        need(got[region][1] is not None and abs(float(got[region][1]) - revenue) < 0.01,
             f"{region}: the number of orders is right, but the revenue is {got[region][1]}, and I expected {revenue}. "
             "Look at the orders without a price, and at which version of a corrected order you kept.")


def check_13_5(q):
    tasks = {t.task_key: t for t in q._job(FRIDAY_JOB).settings.tasks or []}
    need({"load", "report"} <= set(tasks), f"The job should still have the tasks load and report. I found: {', '.join(tasks) or 'none'}.")
    need(all(tasks[k].notebook_task for k in ("load", "report")), "Both tasks should still run their notebooks.")
    need(_waits(tasks["report"], "load"), "`report` can still start before `load` has finished.")
    need(1 <= (tasks["load"].max_retries or 0) <= 5, "When the network blinks, `load` still gives up at once. Let it try again, between 1 and 5 times.")


def check_13_6(q):
    schema = f"`{q.catalog}`.`{q.schema(13)}`"
    need("SELECT" not in _grants(q, "TABLE", q.full(13, "vip_customers"), "TABLE"), "`account users` can still read `vip_customers`: there is a grant on the table.")
    need("SELECT" not in _grants(q, "SCHEMA", schema, "SCHEMA"),
         "`account users` can still read `vip_customers`. The permission is not on the table. It comes from above.")
    df = q._table(13, "vip_by_region")
    q._columns(df, "region", "customers")
    views = {r["viewName"] for r in q.sql(f"SHOW VIEWS IN {schema}").collect() if not r["isTemporary"]}
    need("vip_by_region" in views, "`vip_by_region` should be a view.")
    need(set(df.columns) == {"region", "customers"}, "The view should show only `region` and `customers`.")
    need({r["region"]: r["customers"] for r in df.collect()} == {"south": 2, "north": 1}, "The counts are not right.")
    view = q.full(13, "vip_by_region")
    need("SELECT" in _grants(q, "TABLE", view, "TABLE") | _grants(q, "TABLE", view, "VIEW"), "The view is right. Now marketing has to be able to read it.")


# ---------------------------------------------------------------- missions
PYSPARK = "from pyspark.sql import functions as F\n"
BRONZE = """CREATE OR REFRESH STREAMING TABLE bronze_orders AS
SELECT * FROM STREAM read_files('<LANDING>/orders', format => 'csv', header => true);
"""
SILVER = """
CREATE OR REFRESH MATERIALIZED VIEW silver_orders (
  CONSTRAINT valid_price EXPECT (price > 0) ON VIOLATION DROP ROW
) AS SELECT order_id, store_id, price, quantity FROM bronze_orders;
"""
QUARANTINE = """
CREATE OR REFRESH MATERIALIZED VIEW quarantine_orders AS
SELECT * FROM bronze_orders WHERE NOT (price > 0);
"""
GOLD = """
CREATE OR REFRESH MATERIALIZED VIEW gold_revenue AS
SELECT s.region, sum(o.price * o.quantity) AS revenue
FROM silver_orders o JOIN stores s ON o.store_id = s.store_id
GROUP BY s.region;
"""


def _pipeline_solution(*parts):
    return 'quest.pipeline("""\n' + "".join(parts) + '""")'


SDK = """from databricks.sdk import WorkspaceClient
from databricks.sdk.service import jobs

w = WorkspaceClient()
"""
TASKS = """load = jobs.Task(task_key="load", {retry}notebook_task=jobs.NotebookTask(notebook_path="<FOLDER>/load_sales"))
report = jobs.Task(task_key="report", depends_on=[jobs.TaskDependency(task_key="load")],
                   notebook_task=jobs.NotebookTask(notebook_path="<FOLDER>/build_report"))
"""
FIND_JOB = 'job_id = next(iter(w.jobs.list(name="horizon_quest_nightly"))).job_id\n'
WAIT = """while True:
    run = w.jobs.get_run(run_id)
    if run.state.life_cycle_state.value in ("TERMINATED", "INTERNAL_ERROR"):
        break
    time.sleep(5)
"""
BUNDLE = """bundle:
  name: horizon_quest

targets:
  dev:
    mode: development
    default: true
  prod:
    mode: production
"""


COUNT = """count_new = jobs.Task(task_key="count_new", notebook_task=jobs.NotebookTask(notebook_path="<FOLDER>/count_new"))
"""
CONDITION = """any_new = jobs.Task(
    task_key="any_new", depends_on=[jobs.TaskDependency(task_key="count_new")],
    condition_task=jobs.ConditionTask(left="{{tasks.count_new.values.new_rows}}", op=jobs.ConditionTaskOp.GREATER_THAN, right="0"))
load_orders = jobs.Task(
    task_key="load_orders", depends_on=[jobs.TaskDependency(task_key="any_new", outcome="true")],
    notebook_task=jobs.NotebookTask(notebook_path="<FOLDER>/load_orders"))
"""
LOOP = """one_region = jobs.Task(
    task_key="one_region",
    notebook_task=jobs.NotebookTask(notebook_path="<FOLDER>/region_report", base_parameters={"region": "{{input}}"}))
each_region = jobs.Task(
    task_key="each_region", depends_on=[jobs.TaskDependency(task_key="load_orders")],
    for_each_task=jobs.ForEachTask(inputs="{{tasks.count_new.values.regions}}", concurrency=2, task=one_region))
"""
CLEAN = """clean_up = jobs.Task(
    task_key="clean_up", depends_on=[jobs.TaskDependency(task_key="each_region")], run_if=jobs.RunIf.ALL_DONE,
    notebook_task=jobs.NotebookTask(notebook_path="<FOLDER>/clean_up"))
"""
FIND_SMART = 'job_id = next(iter(w.jobs.list(name="horizon_quest_smart"))).job_id\n'


FIXED_BUNDLE = LAUNCH_BUNDLE.replace("./greeting.py", "./greet.py").replace("mode: development", "mode: development\n    default: true")
FINAL_BUNDLE = (FIXED_BUNDLE.replace('["Hello"]', '["${var.message}"]')
                .replace("targets:", "variables:\n  message:\n    default: This is a test\n\ntargets:")
                .replace("    mode: production\n", "    mode: production\n    variables:\n      message: Good morning, director\n"))


def _smart_update(tasks):
    return FIND_SMART + f"w.jobs.update(job_id=job_id, new_settings=jobs.JobSettings(tasks=[{tasks}]))\n"


LOYALTY_LOAD = """(spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "csv")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("cloudFiles.schemaLocation", "<LANDING>/_state/loyalty_schema")
        .load("<LANDING>/loyalty")
        .writeStream
        .option("checkpointLocation", "<LANDING>/_state/loyalty_checkpoint")
        .option("mergeSchema", "true")
        .trigger(availableNow=True)
        .toTable("bronze_loyalty")
        .awaitTermination())
"""


def M(title, check, hints, solution, lesson, **extra):
    return dict(title=title, check=check, hints=hints, solution=solution, lesson=lesson, **extra)


MISSIONS = {
    "0.1": M("Sign the crew list", check_0_1,
        ["CREATE TABLE ... AS SELECT builds a table from a query.",
         "The query can be a single constant: SELECT 'some text' AS some_column"],
        """
        %sql
        CREATE OR REPLACE TABLE crew AS SELECT 'Ana' AS name
        """,
        "The game never reads your code. It looks at the tables you built, so any solution that works is valid."),
    "0.2": M("The locked door", check_0_2,
        ["The code is 7421. That is all hints are: help, one step at a time.",
         "Create the table `door` with a column `code` holding that value."],
        """
        %sql
        CREATE OR REPLACE TABLE door AS SELECT '7421' AS code
        """,
        "The first hint is free. The second and the third cost one star each."),
    "0.3": M("Where am I?", check_0_3,
        ["SQL has functions that tell you the current catalog and schema.",
         "They are current_catalog() and current_schema()."],
        """
        %sql
        CREATE OR REPLACE TABLE coordinates AS
        SELECT current_catalog() AS catalog_name, current_schema() AS schema_name
        """,
        "When you write a short table name, Databricks completes it with the current catalog and schema."),
    "0.4": M("Save and load", check_0_4,
        ["Run quest.export_save() and copy the line it prints.",
         "Paste it between the quotes: quest.load_save(\"...\")"],
        """
        import io, contextlib
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            quest.export_save()
        quest.load_save(buffer.getvalue().strip().splitlines()[-1])
        """,
        "The game also saves by itself after every mission. The code is for moving to another account."),

    "1.1": M("Open a drawer", check_1_1,
        ["A schema is created with one short SQL statement.",
         "CREATE SCHEMA takes the name of the new schema."],
        """
        %sql
        CREATE SCHEMA IF NOT EXISTS <CATALOG>.<SCHEMA>
        """,
        "Unity Catalog names have three parts: catalog.schema.object."),
    "1.2": M("A place for files", check_1_2,
        ["Tables hold rows. Volumes hold files.",
         "CREATE VOLUME works just like CREATE SCHEMA. Name it `landing`."],
        """
        %sql
        CREATE VOLUME IF NOT EXISTS <CATALOG>.<SCHEMA>.landing
        """,
        "A volume gives files a governed path: /Volumes/catalog/schema/volume/..."),
    "1.3": M("The first delivery", check_1_3,
        ["A volume path works like a normal folder in Python.",
         "with open('/Volumes/.../landing/stores.csv', 'w') as f: f.write(...)"],
        """
        text = '''store_id,city,region
        1,Porto Alegre,south
        2,Curitiba,south
        3,Recife,northeast
        4,Manaus,north
        '''
        with open("<LANDING>/stores.csv", "w") as f:
            f.write(text)
        """,
        "Files in a volume survive the end of your session. Python variables do not."),
    "1.4": M("From file to table", check_1_4,
        ["Declare the column types yourself: CREATE TABLE stores (store_id INT, ...).",
         "Then INSERT INTO stores VALUES (1, 'Porto Alegre', 'south'), ..."],
        """
        %sql
        CREATE OR REPLACE TABLE stores (store_id INT, city STRING, region STRING);
        INSERT INTO stores VALUES
          (1, 'Porto Alegre', 'south'), (2, 'Curitiba', 'south'),
          (3, 'Recife', 'northeast'), (4, 'Manaus', 'north')
        """,
        "This is a managed Delta table: Databricks looks after both the metadata and the files."),
    "1.5": M("Leave a note", check_1_5,
        ["There is one statement for the table and another for the column.",
         "COMMENT ON TABLE stores IS '...' and ALTER TABLE stores ALTER COLUMN region COMMENT '...'"],
        """
        %sql
        COMMENT ON TABLE stores IS 'Horizon Retail stores, one row per store';
        ALTER TABLE stores ALTER COLUMN region COMMENT 'Sales region'
        """,
        "Comments show up in Catalog Explorer, where other people decide whether to trust your table."),
    "1.6": M("A window that stays open", check_1_6,
        ["A view stores a query, not data.",
         "Check the kind of view: a TEMPORARY view ends with your session."],
        """
        %sql
        CREATE OR REPLACE VIEW south_stores AS
        SELECT * FROM stores WHERE region = 'south'
        """,
        "Temporary views live in your session. Permanent views live in Unity Catalog."),
    "1.7": M("Before somebody cleans up", check_1_7,
        ["dbutils.fs.cp(from, to) copies a file. Run it in a Python cell.",
         "The second path is '<LANDING>/backup/stores.csv'. Make the folder first, with dbutils.fs.mkdirs."],
        """
        dbutils.fs.mkdirs("<LANDING>/backup")
        dbutils.fs.cp("<LANDING>/stores.csv", "<LANDING>/backup/stores.csv")
        """,
        "In SQL, LIST '/Volumes/...' shows the files of a folder. To copy or move, use dbutils.fs.",
        # after a rebuild, dbutils still remembers the volume that was dropped. Plain Python does not have this problem
        replay="""
        import os, shutil
        os.makedirs("<LANDING>/backup", exist_ok=True)
        shutil.copyfile("<LANDING>/stores.csv", "<LANDING>/backup/stores.csv")
        """),

    "2.1": M("Load it all, even the mess", check_2_1,
        ["read_files('path', format => 'csv', header => true) can be queried like a table.",
         "Every file row has a hidden column: _metadata.file_path. Add it as `source_file`."],
        """
        %sql
        CREATE OR REPLACE TABLE bronze_sales AS
        SELECT *, _metadata.file_path AS source_file
        FROM read_files('<LANDING>/sales', format => 'csv', header => true)
        """,
        "Bronze keeps data as it arrived. Cleaning comes later, so you can always go back and check."),
    "2.2": M("COPY INTO", check_2_2,
        ["Create an empty table first: CREATE TABLE sales_copy. No columns needed.",
         "COPY INTO sales_copy FROM 'path' FILEFORMAT = CSV, plus FORMAT_OPTIONS for the header "
         "and COPY_OPTIONS ('mergeSchema' = 'true') so the columns are created."],
        """
        %sql
        CREATE TABLE IF NOT EXISTS sales_copy;
        COPY INTO sales_copy FROM '<LANDING>/sales'
        FILEFORMAT = CSV
        FORMAT_OPTIONS ('header' = 'true')
        COPY_OPTIONS ('mergeSchema' = 'true')
        """,
        "COPY INTO remembers which files it has already loaded."),
    "2.3": M("February arrives", check_2_3,
        ["First run quest.deliver('february'). Then think: what do you need to change in your COPY INTO?",
         "Nothing. Run exactly the same COPY INTO again."],
        """
        quest.deliver("february")
        spark.sql(\"\"\"
            COPY INTO sales_copy FROM '<LANDING>/sales'
            FILEFORMAT = CSV
            FORMAT_OPTIONS ('header' = 'true')
            COPY_OPTIONS ('mergeSchema' = 'true')
        \"\"\")
        """,
        "Running it twice is safe: that is called idempotent. A plain INSERT would have duplicated January."),
    "2.4": M("Auto Loader", check_2_4,
        ["Auto Loader is a stream: spark.readStream.format('cloudFiles') ... .writeStream ... .toTable(...)",
         "You need cloudFiles.format, cloudFiles.schemaLocation, cloudFiles.inferColumnTypes = true, "
         "a checkpointLocation, and .trigger(availableNow=True), because serverless does not run endless streams."],
        """
        (spark.readStream.format("cloudFiles")
            .option("cloudFiles.format", "json")
            .option("cloudFiles.inferColumnTypes", "true")
            .option("cloudFiles.schemaLocation", "<LANDING>/_state/events_schema")
            .load("<LANDING>/events")
            .writeStream
            .option("checkpointLocation", "<LANDING>/_state/events_checkpoint")
            .trigger(availableNow=True)
            .toTable("bronze_events")
            .awaitTermination())
        """,
        "The checkpoint is the memory of the stream. Delete it and the stream starts again from zero."),
    "2.5": M("Unpack the boxes", check_2_5,
        ["Reach inside a struct with a dot: customer.id",
         "explode(items) gives one row per item. Do it in a subquery, then read item.sku and item.qty."],
        """
        %sql
        CREATE OR REPLACE TABLE silver_events AS
        SELECT event_id, customer_id, item.sku AS sku, CAST(item.qty AS INT) AS qty
        FROM (SELECT event_id, customer.id AS customer_id, explode(items) AS item FROM bronze_events)
        """,
        "Nested data has a hidden level of detail. Decide what one row means before you flatten it."),
    "2.6": M("Rescue mission", check_2_6,
        ["Give read_files a schema, so `amount` is forced to be numeric: schema => 'return_id INT, ...'",
         "Add rescuedDataColumn => '_rescued_data' and see what lands there."],
        """
        %sql
        CREATE OR REPLACE TABLE bronze_returns AS
        SELECT * FROM read_files('<LANDING>/returns', format => 'csv', header => true,
          schema => 'return_id INT, order_id INT, amount DOUBLE',
          rescuedDataColumn => '_rescued_data')
        """,
        "Values that do not fit the schema are kept in _rescued_data instead of vanishing silently."),
    "2.7": M("A column nobody announced", check_2_7,
        ["Start from your Auto Loader of mission 2.4. Change the format, the folder, the table and the two `_state` paths, and add .option('mergeSchema', 'true') after writeStream.",
         "Run the load. Then quest.deliver('coupons'). Then the load again: it stops with UNKNOWN_FIELD_EXCEPTION. Then once more: it works."],
        "def load():\n    " + LOYALTY_LOAD + """
load()
quest.deliver("coupons")
try:
    load()                      # stops, because it found a new column
except Exception as e:
    print("It stopped:", str(e)[:80])
load()                          # now it knows the column
""",
        "It stops on purpose, so that a new column never enters without anybody noticing. In a job with one retry, it would have solved this by itself.",
        # rebuilding a phase should not end with an error on the screen: both files are there from the start
        replay='quest._put(2, "loyalty/week_2.csv", _file)\n' + LOYALTY_LOAD),

    "3.1": M("One language, please", check_3_1,
        ["lower(trim(product)) tidies the names. try_cast(price AS DOUBLE) turns empty text into NULL.",
         "Dates with a slash are day first: CASE WHEN sale_date LIKE '%/%' THEN to_date(sale_date, 'dd/MM/yyyy') ELSE to_date(sale_date) END"],
        """
        %sql
        CREATE OR REPLACE TABLE orders_typed AS
        SELECT CAST(order_id AS INT) AS order_id,
               CAST(store_id AS INT) AS store_id,
               lower(trim(product)) AS product,
               try_cast(price AS DOUBLE) AS price,
               CAST(quantity AS INT) AS quantity,
               CASE WHEN sale_date LIKE '%/%' THEN to_date(sale_date, 'dd/MM/yyyy') ELSE to_date(sale_date) END AS sale_date,
               CAST(updated_at AS TIMESTAMP) AS updated_at
        FROM raw_orders
        """,
        "This layer is called silver: same facts as bronze, but typed and tidy."),
    "3.2": M("Seeing double", check_3_2,
        ["DISTINCT will not help: the repeated rows are not identical. Which one is newer?",
         "Number the rows of each order with row_number() OVER (PARTITION BY order_id ORDER BY updated_at DESC) and keep number 1."],
        """
        %sql
        CREATE OR REPLACE TABLE orders_unique AS
        SELECT * FROM orders_typed
        QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY updated_at DESC) = 1
        """,
        "QUALIFY filters on a window function, so you do not need a subquery."),
    "3.3": M("Missing price tags", check_3_3,
        ["Join with `price_list`, but check what happens to products that are not in it.",
         "LEFT JOIN keeps every order. coalesce(o.price, p.list_price) uses the list price only when the order has none."],
        """
        %sql
        CREATE OR REPLACE TABLE orders_priced AS
        SELECT o.order_id, o.store_id, o.product, o.quantity, o.sale_date,
               coalesce(o.price, p.list_price) AS price,
               coalesce(o.price, p.list_price) * o.quantity AS amount
        FROM orders_unique o LEFT JOIN price_list p ON o.product = p.product
        """,
        "Gift cards are not in the price list. An inner join would have dropped them without a word."),
    "3.4": M("The Monday report", check_3_4,
        ["Which table has every region, even the ones without sales? Start from that one.",
         "FROM stores s LEFT JOIN orders_priced o. Count o.order_id, not *, and wrap the sum in coalesce(..., 0)."],
        """
        %sql
        CREATE OR REPLACE TABLE revenue_by_region AS
        SELECT s.region, count(o.order_id) AS orders, coalesce(sum(o.amount), 0) AS revenue
        FROM stores s LEFT JOIN orders_priced o ON s.store_id = o.store_id
        GROUP BY s.region
        """,
        "This is gold: a small table that answers one business question. A region that sold nothing is also an answer."),
    "3.5": M("Best of the month", check_3_5,
        ["First get the revenue per month and product. date_format(sale_date, 'yyyy-MM') gives the month.",
         "Then rank inside each month: row_number() OVER (PARTITION BY month ORDER BY revenue DESC), and keep 1 and 2."],
        """
        %sql
        CREATE OR REPLACE TABLE top_products AS
        WITH monthly AS (
          SELECT date_format(sale_date, 'yyyy-MM') AS month, product, sum(amount) AS revenue
          FROM orders_priced GROUP BY 1, 2
        )
        SELECT month, product, row_number() OVER (PARTITION BY month ORDER BY revenue DESC) AS position
        FROM monthly
        QUALIFY position <= 2
        """,
        "GROUP BY collapses rows. A window function compares them without collapsing."),
    "3.6": M("New prices, all at once", check_3_6,
        ["MERGE INTO live_prices t USING price_updates u ON t.product = u.product, followed by WHEN clauses.",
         "You need three: WHEN MATCHED AND u.action = 'discontinued' THEN DELETE, WHEN MATCHED THEN UPDATE ..., WHEN NOT MATCHED THEN INSERT ..."],
        """
        %sql
        MERGE INTO live_prices t
        USING price_updates u ON t.product = u.product
        WHEN MATCHED AND u.action = 'discontinued' THEN DELETE
        WHEN MATCHED THEN UPDATE SET t.list_price = u.new_price
        WHEN NOT MATCHED THEN INSERT (product, list_price) VALUES (u.product, u.new_price)
        """,
        "One statement, one transaction: nobody ever sees the table half updated."),

    "4.1": M("Read the logbook", check_4_1,
        ["Every Delta table keeps a diary: DESCRIBE HISTORY inventory",
         "Look at operationParameters. One UPDATE has a condition. The other has none, so it hit every row."],
        """
        updates = [r["version"] for r in spark.sql("DESCRIBE HISTORY inventory").collect()
                   if r["operation"] == "UPDATE"]
        spark.sql(f"CREATE OR REPLACE TABLE culprit AS SELECT {max(updates)} AS version")
        """,
        "Every write creates a new version. The history says what happened, when, and who did it."),
    "4.2": M("One minute earlier", check_4_2,
        ["You can query an old version of a table: SELECT * FROM inventory VERSION AS OF n",
         "You want the version right before the culprit."],
        """
        bad = spark.table("culprit").first()["version"]
        spark.sql(f"CREATE OR REPLACE TABLE inventory_before AS SELECT * FROM inventory VERSION AS OF {bad - 1}")
        """,
        "This is time travel. It works until old files are removed by VACUUM."),
    "4.3": M("Undo", check_4_3,
        ["Do not copy the rows back by hand. There is a command that brings a whole version back.",
         "RESTORE TABLE inventory TO VERSION AS OF n"],
        """
        bad = spark.table("culprit").first()["version"]
        spark.sql(f"RESTORE TABLE inventory TO VERSION AS OF {bad - 1}")
        """,
        "RESTORE does not erase the mistake. It adds a new version on top, so the diary stays complete."),
    "4.4": M("Practise on a copy", check_4_4,
        ["CREATE TABLE ... DEEP CLONE ... makes an independent copy.",
         "Create inventory_test that way, then UPDATE inventory_test SET stock = 0."],
        """
        %sql
        CREATE OR REPLACE TABLE inventory_test DEEP CLONE inventory;
        UPDATE inventory_test SET stock = 0
        """,
        "Changes to a clone never reach the original. Test risky things there first."),
    "4.5": M("Never again", check_4_5,
        ["A table can refuse bad data. Look for CHECK constraints.",
         "ALTER TABLE inventory ADD CONSTRAINT some_name CHECK (condition)"],
        """
        %sql
        ALTER TABLE inventory ADD CONSTRAINT stock_not_negative CHECK (stock >= 0)
        """,
        "From now on, a write with a negative stock fails as a whole. It would not have stopped the zeros, though: rules only catch what you thought of."),
    "4.6": M("Tidy shelves", check_4_6,
        ["ALTER TABLE clicks CLUSTER BY (...) says how rows should be grouped inside the files.",
         "That only sets the rule. OPTIMIZE clicks does the work."],
        """
        %sql
        ALTER TABLE clicks CLUSTER BY (store_id);
        OPTIMIZE clicks
        """,
        "Queries that filter by store_id can now skip files. On 100 rows you will not feel it; on a billion you will."),

    "7.1": M("Two locks, one door", check_7_1,
        ["GRANT SELECT ON TABLE ... TO `account users`. Mind the backticks around the group name.",
         "They also need to enter the schema: GRANT USE SCHEMA ON SCHEMA ... TO `account users`"],
        """
        %sql
        GRANT SELECT ON TABLE stores TO `account users`;
        GRANT USE SCHEMA ON SCHEMA <CATALOG>.<SCHEMA> TO `account users`
        """,
        "To read a table, people need permission on the table and on the path to it: catalog and schema."),
    "7.2": M("Too generous", check_7_2,
        ["Look first: SHOW GRANTS ON TABLE customers",
         "The opposite of GRANT ... TO is REVOKE ... FROM."],
        """
        %sql
        REVOKE MODIFY ON TABLE customers FROM `account users`
        """,
        "Least privilege: give people what they need today, not what they might need one day."),
    "7.3": M("Behind the mask", check_7_3,
        ["Write a function that receives the email and returns what the reader may see. is_account_group_member('hr_team') tells you who is asking.",
         "CASE WHEN is_account_group_member('hr_team') THEN email ELSE concat('***@', split_part(email, '@', 2)) END. "
         "Then ALTER TABLE customers ALTER COLUMN email SET MASK your_function"],
        """
        %sql
        CREATE OR REPLACE FUNCTION mask_email(email STRING) RETURNS STRING
        RETURN CASE WHEN is_account_group_member('hr_team') THEN email ELSE concat('***@', split_part(email, '@', 2)) END;
        ALTER TABLE customers ALTER COLUMN email SET MASK mask_email
        """,
        "The data did not change. The mask is applied when somebody reads it, in every tool."),
    "7.4": M("Mind your own region", check_7_4,
        ["A row filter is a function that returns true for the rows a person may see.",
         "ALTER TABLE orders SET ROW FILTER your_function ON (region)"],
        """
        %sql
        CREATE OR REPLACE FUNCTION only_south(region STRING) RETURNS BOOLEAN
        RETURN is_account_group_member('head_office') OR region = 'south';
        ALTER TABLE orders SET ROW FILTER only_south ON (region)
        """,
        "One table, many audiences. Without this you would keep one copy per region, and they would drift apart."),
    "7.5": M("Label it", check_7_5,
        ["Tags are set on a column much like comments are.",
         "ALTER TABLE customers ALTER COLUMN email SET TAGS ('pii' = 'true')"],
        """
        %sql
        ALTER TABLE customers ALTER COLUMN email SET TAGS ('pii' = 'true')
        """,
        "PII means personally identifiable information. With tags, an auditor can find all of it with one query."),
    "7.6": M("Share the answer, not the data", check_7_6,
        ["Marketing needs numbers, not people. A view can hold only the numbers.",
         "Create the view with region and count(*) AS customers, then GRANT SELECT ON VIEW customers_by_region."],
        """
        %sql
        CREATE OR REPLACE VIEW customers_by_region AS
        SELECT region, count(*) AS customers FROM customers GROUP BY region;
        GRANT SELECT ON VIEW customers_by_region TO `account users`
        """,
        "People can read a view without having access to the tables behind it."),
    "7.7": M("The official label", check_7_7,
        ["A governed tag is created once, for the whole account: Catalog > Govern > Governed Tags, or w.tag_policies.create_tag_policy in Python.",
         "After it exists, put it on both columns: ALTER TABLE suppliers ALTER COLUMN phone SET TAGS ('horizon_quest_private' = ''), and the same for employees."],
        """
        from databricks.sdk import WorkspaceClient
        from databricks.sdk.service import tags

        w = WorkspaceClient()
        name = "horizon_quest_private"
        if name not in [t.tag_key for t in w.tag_policies.list_tag_policies()]:
            w.tag_policies.create_tag_policy(tags.TagPolicy(tag_key=name))
        for table in ("suppliers", "employees"):
            spark.sql(f"ALTER TABLE {table} ALTER COLUMN phone SET TAGS ('{name}' = '')")
        """,
        "Anybody can write 'pii', 'PII' or 'personal' in a normal tag. A governed tag is the same word for everybody, and that is why a rule can trust it."),
    "7.8": M("One rule for all of them", check_7_8,
        ["First a function that receives the phone and returns something safe, like in mission 7.3. Then one policy on the schema.",
         "CREATE POLICY a_name ON SCHEMA <CATALOG>.<SCHEMA> COLUMN MASK <CATALOG>.<SCHEMA>.your_function TO `account users` "
         "FOR TABLES MATCH COLUMNS has_tag('horizon_quest_private') AS c ON COLUMN c. If it says 'Unknown tag policy key', the tag is too new: wait half a minute."],
        """
        import time

        spark.sql("CREATE OR REPLACE FUNCTION hide_phone(phone STRING) RETURNS STRING RETURN concat('***', right(phone, 2))")
        policy = '''
            CREATE OR REPLACE POLICY hide_private ON SCHEMA <CATALOG>.<SCHEMA>
            COLUMN MASK <CATALOG>.<SCHEMA>.hide_phone TO `account users`
            FOR TABLES MATCH COLUMNS has_tag('horizon_quest_private') AS c ON COLUMN c'''
        for attempt in range(15):
            try:
                spark.sql(policy)
                break
            except Exception as error:          # a new governed tag takes a moment to be known
                if "Unknown tag policy key" not in str(error) or attempt == 14:
                    raise
                time.sleep(10)
        """,
        "This is attribute-based access control, ABAC. The game made a new table with the tag, and your rule protected it before anybody thought about it."),

    "5.1": M("The first belt", check_5_1,
        ["A pipeline is a list of tables and the queries that fill them. Pass it as text to quest.pipeline(...).",
         "CREATE OR REFRESH STREAMING TABLE bronze_orders AS SELECT * FROM STREAM read_files('path', format => 'csv', header => true)"],
        _pipeline_solution(BRONZE),
        "You said what the table should contain. The pipeline decides how to keep it up to date."),
    "5.2": M("Quality gate", check_5_2,
        ["A WHERE would hide the problem. A rule in the table definition counts what it drops.",
         "CREATE OR REFRESH MATERIALIZED VIEW silver_orders (CONSTRAINT some_name EXPECT (condition) ON VIOLATION DROP ROW) AS SELECT ..."],
        _pipeline_solution(BRONZE, SILVER),
        "These rules are called expectations. Open the pipeline page and click the table to see how many rows were dropped."),
    "5.3": M("The reject box", check_5_3,
        ["Write one more materialized view, reading from bronze_orders.",
         "It is the same rule, turned around: WHERE NOT (price > 0)"],
        _pipeline_solution(BRONZE, SILVER, QUARANTINE),
        "This is a quarantine table. Somebody can look at the bad rows, fix them at the source and send them again."),
    "5.4": M("End of the line", check_5_4,
        ["The table `stores` tells you the region of each store. It is a normal table, and the pipeline can read it.",
         "Join silver_orders with stores, group by region, and sum price * quantity AS revenue."],
        _pipeline_solution(BRONZE, SILVER, QUARANTINE, GOLD),
        "You never said which table comes first. The pipeline worked it out from the queries."),
    "5.5": M("Day two", check_5_5,
        ["Run quest.deliver('day_2'). What do you have to change in the pipeline?",
         "Nothing. Just run it again: quest.run_pipeline()"],
        'quest.deliver("day_2")\n' + _pipeline_solution(BRONZE, SILVER, QUARANTINE, GOLD),
        "Bronze read only the new file, and everything after it was brought up to date. That is why nobody does this by hand."),

    "6.1": M("The night shift", check_6_1,
        ["You can use the screen (Jobs & Pipelines > Create > Job) or Python. The game accepts both.",
         "w.jobs.create(name='horizon_quest_nightly', tasks=[jobs.Task(task_key='load', notebook_task=jobs.NotebookTask(notebook_path='...'))])"],
        SDK + TASKS.format(retry="").split("report =")[0] + 'w.jobs.create(name="horizon_quest_nightly", tasks=[load])\n',
        "A job is a list of tasks plus the rules for running them."),
    "6.2": M("One after the other", check_6_2,
        ["Change the job you have. Do not create a second one.",
         "In Python: depends_on=[jobs.TaskDependency(task_key='load')] in the new task, and w.jobs.update(job_id=..., new_settings=jobs.JobSettings(tasks=[...]))"],
        SDK + TASKS.format(retry="") + FIND_JOB + "w.jobs.update(job_id=job_id, new_settings=jobs.JobSettings(tasks=[load, report]))\n",
        "Without the dependency, both would start together, and the report would use yesterday's data."),
    "6.3": M("It broke", check_6_3,
        ["Run it: w.jobs.run_now(job_id=...), or the Run now button. Then look at the state of each task.",
         "One task FAILED. The other is UPSTREAM_FAILED: it never started, because it was waiting. Write the name of the first one in `incident`."],
        "import time\n" + SDK + FIND_JOB + "run_id = w.jobs.run_now(job_id=job_id).run_id\n" + WAIT +
        'failed = [t.task_key for t in run.tasks if t.state.result_state.value == "FAILED"]\n'
        'spark.sql(f"CREATE OR REPLACE TABLE incident AS SELECT \'{failed[0]}\' AS task")\n',
        "Start with the first task that failed. The others are usually just victims."),
    "6.4": M("Repair, do not repeat", check_6_4,
        ["Read the error of the task `load`: which table is missing? Create it with one column, `rate`, and one row. Any rate will do.",
         "Then repair the same run: the Repair run button, or w.jobs.repair_run(run_id=..., rerun_all_failed_tasks=True)"],
        "import time\n" + SDK + FIND_JOB + 'spark.sql("CREATE OR REPLACE TABLE exchange_rate AS SELECT 0.18 AS rate")\n'
        "run_id = next(iter(w.jobs.list_runs(job_id=job_id))).run_id\n"
        "w.jobs.repair_run(run_id=run_id, rerun_all_failed_tasks=True)\ntime.sleep(10)\n" + WAIT,
        "A repair runs only what failed. When the first tasks take three hours, that matters."),
    "6.5": M("Try again before you wake me", check_6_5,
        ["Networks fail for a minute and come back. A task can try again by itself.",
         "Set Retries on the task `load`. In Python: max_retries=2 in jobs.Task(...), then w.jobs.update again with both tasks."],
        SDK + TASKS.format(retry="max_retries=2, ") + FIND_JOB + "w.jobs.update(job_id=job_id, new_settings=jobs.JobSettings(tasks=[load, report]))\n",
        "Retries help with problems that go away. They do not fix a missing table."),
    "6.6": M("Two in the morning", check_6_6,
        ["Databricks uses Quartz cron, which starts with the seconds: second minute hour day month weekday",
         "'0 0 2 * * ?' is every day at 2:00. Use jobs.CronSchedule(...) with pause_status=jobs.PauseStatus.PAUSED"],
        SDK + FIND_JOB + 'schedule = jobs.CronSchedule(quartz_cron_expression="0 0 2 * * ?", timezone_id="America/Sao_Paulo",\n'
        "                             pause_status=jobs.PauseStatus.PAUSED)\n"
        "w.jobs.update(job_id=job_id, new_settings=jobs.JobSettings(schedule=schedule))\n",
        "Always check the time zone. In UTC, two in the morning is eleven at night in Sao Paulo."),

    "8.1": M("Out of the notebook", check_8_1,
        ["Write the file with Python: with open('<FOLDER>/discounts.py', 'w') as f: f.write(...)",
         "Check the percent first and raise ValueError if it is not between 0 and 100. Then return round(..., 2)."],
        "code = \'\'\'\n" + GOOD_DISCOUNT + "\'\'\'\nwith open(\"<FOLDER>/discounts.py\", \"w\") as f:\n    f.write(code)\n",
        "Code in a file can be reviewed, tested and reused. Code in a notebook cell mostly gets copied."),
    "8.2": M("Prove it", check_8_2,
        ["Each test is a function whose name starts with test_, with an assert inside. Import final_price from discounts.",
         "Test a normal discount, a result that needs rounding (15% of 9.99), and an invalid percent with pytest.raises(ValueError)."],
        "code = \'\'\'\n" + """import pytest
from discounts import final_price

def test_normal_discount():
    assert final_price(100, 10) == 90

def test_rounds_to_cents():
    assert final_price(9.99, 15) == 8.49

def test_rejects_impossible_discount():
    with pytest.raises(ValueError):
        final_price(100, 150)
""" + "\'\'\'\nwith open(\"<FOLDER>/test_discounts.py\", \"w\") as f:\n    f.write(code)\n",
        "A test that never fails proves nothing. The game broke your function three times to see if your tests would notice."),
    "8.3": M("Two worlds", check_8_3,
        ["The file has two parts: bundle, with a name, and targets, with dev and prod.",
         "Each target has a mode: development or production. Add default: true to dev."],
        "code = \'\'\'\n" + BUNDLE + "\'\'\'\nwith open(\"<FOLDER>/databricks.yml\", \"w\") as f:\n    f.write(code)\n",
        "In development mode, Databricks puts your name on everything you deploy and pauses the schedules, so you cannot hurt production."),
    "8.4": M("The job as code", check_8_4,
        ["Keep what you have and add resources > jobs > (a name of your choice) > tasks.",
         "Each task needs a task_key and, here, spark_python_task > python_file: ./nightly_report.py. On serverless it also needs environment_key: default, "
         "and the job needs a list called environments with that key: it says which version and libraries the task runs with."],
        "code = \'\'\'\n" + BUNDLE + """
resources:
  jobs:
    nightly:
      name: horizon_quest_bundle_nightly
      tasks:
        - task_key: report
          environment_key: default
          spark_python_task:
            python_file: ./nightly_report.py
      environments:
        - environment_key: default
          spec:
            environment_version: "2"
""" + "\'\'\'\nwith open(\"<FOLDER>/databricks.yml\", \"w\") as f:\n    f.write(code)\n",
        "Now the job lives in Git next to the code. Changing it means a pull request, not a click nobody remembers."),

    "9.1": M("Same question, other words", check_9_1,
        ["spark.table('visits_north') gives you a DataFrame. Then use filter and select, one after the other.",
         "filter('spent > 100') accepts the condition as text. End with .write.mode('overwrite').saveAsTable('big_visits')"],
        """
        (spark.table("visits_north")
            .filter("spent > 100")
            .select("visit_id", "member_id", "spent")
            .write.mode("overwrite").saveAsTable("big_visits"))
        """,
        "SQL and PySpark end up as the same plan. Neither is faster, so use the one your team reads more easily."),
    "9.2": M("Handwriting", check_9_2,
        ["Use withColumn once for each column. For the names, F.initcap(F.trim(...)) removes the spaces and fixes the capitals.",
         "F.to_date(F.col('joined'), 'dd/MM/yyyy') reads the date. For points, F.expr('try_cast(points AS INT)') gives NULL when it is not a number."],
        PYSPARK + """
(spark.table("signups")
    .withColumn("member_id", F.col("member_id").cast("int"))
    .withColumn("full_name", F.initcap(F.trim("full_name")))
    .withColumn("joined", F.to_date("joined", "dd/MM/yyyy"))
    .withColumn("points", F.expr("try_cast(points AS INT)"))
    .write.mode("overwrite").saveAsTable("members_clean"))
""",
        "withColumn with a name that exists replaces the column. With a new name, it adds one."),
    "9.3": M("Signed up twice", check_9_3,
        ["dropDuplicates takes a list with the columns that identify a row.",
         "dropDuplicates(['member_id']) keeps one row for each member. Then fillna({'points': 0})."],
        """
        (spark.table("members_clean")
            .dropDuplicates(["member_id"])
            .fillna({"points": 0})
            .write.mode("overwrite").saveAsTable("members"))
        """,
        "Clean first, then remove duplicates. In the raw table, 'ana' and ' ANA ' are two different people."),
    "9.4": M("Two shops, one table", check_9_4,
        ["Add the region to each table first, with withColumn('region', F.lit('north')). Then put one under the other, by name.",
         "north.unionByName(south, allowMissingColumns=True) fills the missing coupon with NULL."],
        PYSPARK + """
north = spark.table("visits_north").withColumn("region", F.lit("north"))
south = spark.table("visits_south").withColumn("region", F.lit("south"))
(north.unionByName(south, allowMissingColumns=True)
    .write.mode("overwrite").saveAsTable("visits"))
""",
        "union puts the first column under the first column, whatever their names are. No error, just wrong data."),
    "9.5": M("Who are these people?", check_9_5,
        ["There is a kind of join that keeps only the rows with no match.",
         "visits.join(members, 'member_id', 'left_anti')"],
        """
        visits, members = spark.table("visits"), spark.table("members")
        (visits.join(members, "member_id", "left_anti")
            .write.mode("overwrite").saveAsTable("unknown_visits"))
        """,
        "An anti join is the quickest way to find what is missing on the other side. In SQL, it is LEFT ANTI JOIN."),
    "9.6": M("Three numbers per region", check_9_6,
        ["groupBy('region').agg(...) takes as many calculations as you want. Each one gets a name with alias.",
         "F.count('*'), F.countDistinct('member_id') and F.round(F.avg('spent'), 2)"],
        PYSPARK + """
(spark.table("visits")
    .groupBy("region")
    .agg(F.count("*").alias("visits"),
         F.countDistinct("member_id").alias("members"),
         F.round(F.avg("spent"), 2).alias("average_spent"))
    .write.mode("overwrite").saveAsTable("region_report"))
""",
        "Counting visits and counting people are different questions. On huge tables, approx_count_distinct answers the second one much faster."),
    "9.7": M("Last seen", check_9_7,
        ["It is mission 3.2 again, in Python: number the visits of each member, the most recent first, and keep number 1.",
         "Window.partitionBy('member_id').orderBy(F.col('visit_date').desc()), and then F.row_number().over(...)"],
        PYSPARK + """from pyspark.sql.window import Window

newest_first = Window.partitionBy("member_id").orderBy(F.col("visit_date").desc())
(spark.table("visits")
    .withColumn("place", F.row_number().over(newest_first))
    .filter("place = 1")
    .drop("place")
    .write.mode("overwrite").saveAsTable("last_visits"))
""",
        "dropDuplicates would also give one row per member, but you would not choose which."),

    "10.1": M("The one that never ends", check_10_1,
        ["For each stage, compare the slowest task with a normal one. GROUP BY stage_id.",
         "Compare max(seconds) with percentile_approx(seconds, 0.75). In one stage, the first is many times the second."],
        """
        %sql
        CREATE OR REPLACE TABLE skewed_stage AS
        SELECT stage_id FROM stage_tasks
        GROUP BY stage_id
        HAVING max(seconds) > 5 * percentile_approx(seconds, 0.75)
        """,
        "More machines would not help here. 39 of them would wait for the one with all the work."),
    "10.2": M("No room on the desk", check_10_2,
        ["Look at spill_disk_mb. One stage does it in every task, and another in only one.",
         "count_if(spill_disk_mb > 0) counts the tasks that spill. Keep the stage where it is most of them."],
        """
        %sql
        CREATE OR REPLACE TABLE spilling_stage AS
        SELECT stage_id FROM stage_tasks
        GROUP BY stage_id
        HAVING count_if(spill_disk_mb > 0) > count(*) / 2
        """,
        "Spill in every task: the pieces are too large, so make more of them. Spill in one task: that is skew."),
    "10.3": M("Send the small one", check_10_3,
        ["For each join, find the smaller side. Keep the join if that side has 10 MB or less.",
         "least(left_mb, right_mb) <= 10 is the filter. CASE WHEN left_mb < right_mb THEN left_table ELSE right_table END is the name."],
        """
        %sql
        CREATE OR REPLACE TABLE broadcast_list AS
        SELECT join_id, CASE WHEN left_mb < right_mb THEN left_table ELSE right_table END AS small_table
        FROM joins
        WHERE least(left_mb, right_mb) <= 10
        """,
        "Spark does this by itself when it knows the sizes. In PySpark, you can ask for it: big.join(F.broadcast(small), 'key')."),
    "10.4": M("It used to take 40 minutes", check_10_4,
        ["Compare the first week with the last week, task by task. Only one of them changed and stayed that way.",
         "First, SELECT task_key, avg(minutes) for run_date up to March 7, and then from March 14 on. After you have the task, look for its first slow day."],
        """
        %sql
        CREATE OR REPLACE TABLE slowdown AS
        WITH weeks AS (
          SELECT task_key,
                 avg(CASE WHEN run_date <= '2026-03-07' THEN minutes END) AS first_week,
                 avg(CASE WHEN run_date >= '2026-03-14' THEN minutes END) AS last_week
          FROM job_history GROUP BY task_key
        )
        SELECT h.task_key, min(h.run_date) AS since
        FROM job_history h JOIN weeks w ON h.task_key = w.task_key
        WHERE w.last_week > 2 * w.first_week AND h.minutes > 2 * w.first_week
        GROUP BY h.task_key
        """,
        "With the task and the date, the next question is easy: what changed on March 12?"),
    "10.5": M("It will not start", check_10_5,
        ["Read the messages of each cluster in order: SELECT * FROM cluster_events ORDER BY cluster, step. The cause is just before the end.",
         "One of them asked for too many machines, one had a script that failed, and one was asked for by somebody who may not do it."],
        """
        %sql
        CREATE OR REPLACE TABLE cluster_causes AS
        SELECT * FROM VALUES ('marketing', 'cloud_limit'), ('finance', 'init_script'), ('research', 'permission')
        AS answers(cluster, cause)
        """,
        "Read the event log before you change anything. Bigger machines would have solved none of these three."),
    "10.6": M("The right medicine", check_10_6,
        ["Ask first where it hurts: in the driver, in one task, in all the tasks, in the files or in the libraries?",
         "Case 1 is the driver, 2 is skew, 3 is pieces that are too large, 4 is a library, 5 is small files, and 6 is a small table that could be copied."],
        """
        %sql
        CREATE OR REPLACE TABLE prescriptions AS
        SELECT * FROM VALUES (1, 'summarise_first'), (2, 'split_skew'), (3, 'more_partitions'),
                             (4, 'pin_version'), (5, 'optimize'), (6, 'broadcast')
        AS answers(case_id, treatment)
        """,
        "A bigger machine hides most of these problems for a while, and sends you the bill."),

    "11.1": M("One job, any day", check_11_1,
        ["The parameter belongs to the job: Job parameters, on the right side of the screen, or parameters=[...] in Python.",
         "w.jobs.create(name='horizon_quest_smart', parameters=[jobs.JobParameterDefinition(name='day', default='day_1')], tasks=[count_new])"],
        SDK + COUNT + 'w.jobs.create(name="horizon_quest_smart", tasks=[count_new],\n'
        '              parameters=[jobs.JobParameterDefinition(name="day", default="day_1")])\n',
        "Every notebook of the job can read a job parameter. You choose another value when you start a run, and the job stays the same."),
    "11.2": M("Is there anything to do?", check_11_2,
        ["You need two more tasks: any_new, of the type If/else condition, and load_orders, which depends on its true side.",
         "The left side is {{tasks.count_new.values.new_rows}}, the operator is >, and the right side is 0. In Python, the dependency is jobs.TaskDependency(task_key='any_new', outcome='true')"],
        SDK + COUNT + CONDITION + _smart_update("count_new, any_new, load_orders"),
        "On a day without orders, load_orders is Excluded. That is not a failure: the run ends well, and nobody gets a call."),
    "11.3": M("One task, many regions", check_11_3,
        ["For each has two parts: the inputs, which are a list, and the task to repeat.",
         "The inputs are {{tasks.count_new.values.regions}}. The notebook region_report gets the parameter region with the value {{input}}. Set concurrency to 2 or more."],
        SDK + COUNT + CONDITION + LOOP + _smart_update("count_new, any_new, load_orders, each_region"),
        "When a fourth region opens, nobody has to touch the job."),
    "11.4": M("Whatever happens", check_11_4,
        ["Every task has a rule called Run if. By default, all the tasks before it must have worked.",
         "Choose All done. In Python: run_if=jobs.RunIf.ALL_DONE"],
        SDK + COUNT + CONDITION + LOOP + CLEAN + _smart_update("count_new, any_new, load_orders, each_region, clean_up"),
        "All done is for cleaning up, and At least one failed is for alerts."),
    "11.5": M("Dress rehearsal", check_11_5,
        ["Start it twice. On the screen, use the arrow next to Run now, and Run now with different settings.",
         "w.jobs.run_now(job_id=job_id, job_parameters={'day': 'day_2'})"],
        "import time\n" + SDK + FIND_SMART + 'for day in ("day_1", "day_2"):\n'
        '    run_id = w.jobs.run_now(job_id=job_id, job_parameters={"day": day}).run_id\n'
        + "".join("    " + line + "\n" for line in WAIT.strip().splitlines()),
        "Look at both runs on the screen, side by side. The same job took two different paths."),
    "11.6": M("Do not look at the clock", check_11_6,
        ["This is not a schedule. In Schedules & Triggers, choose Table update.",
         "jobs.TriggerSettings(pause_status=jobs.PauseStatus.PAUSED, table_update=jobs.TableUpdateTriggerConfiguration(table_names=['<CATALOG>.<SCHEMA>.arrivals']))"],
        SDK + FIND_SMART + 'trigger = jobs.TriggerSettings(\n    pause_status=jobs.PauseStatus.PAUSED,\n'
        '    table_update=jobs.TableUpdateTriggerConfiguration(table_names=["<CATALOG>.<SCHEMA>.arrivals"]))\n'
        "w.jobs.update(job_id=job_id, new_settings=jobs.JobSettings(trigger=trigger))\n",
        "If the data decides when the work starts, let the data start it. A schedule would be too early or too late."),

    "12.1": M("Before it leaves the harbour", check_12_1,
        ["There are two problems: a file that does not exist, and a target that nobody chose.",
         "Look at python_file, and compare it with the files in the folder. Then add default: true to the target dev."],
        "code = '''\n" + FIXED_BUNDLE + "'''\nwith open(\"<FOLDER>/databricks.yml\", \"w\") as f:\n    f.write(code)\n",
        "validate finds problems like these in seconds, and changes nothing. Make it the first step, every time."),
    "12.2": M("One file, two voices", check_12_2,
        ["A variable has three parts: you declare it, you use it, and a target can change it.",
         "Declare it under variables > message > default. Use it with ${var.message}. Then add variables > message inside the target prod."],
        "code = '''\n" + FINAL_BUNDLE + "'''\nwith open(\"<FOLDER>/databricks.yml\", \"w\") as f:\n    f.write(code)\n",
        "Two copies of a file are never equal for long. One file with a variable cannot disagree with itself."),
    "12.3": M("Launch", check_12_3,
        ["The game cannot do this one for you. Use the Deployments icon next to databricks.yml, or the web terminal.",
         "In the web terminal: cd to the folder, and then databricks bundle validate, databricks bundle deploy, and databricks bundle run launch"],
        """
        In the web terminal:

            cd "<FOLDER>"
            databricks bundle validate
            databricks bundle deploy
            databricks bundle run launch

        On the screen: open databricks.yml, click the Deployments icon, choose dev, press Deploy, and then run the job from the list.
        """,
        "Without -t, the default target is used. That is why dev should be the default.", manual=True),
    "12.4": M("Somebody clicked", check_12_4,
        ["Run quest.meddle() first. Then think: which one is right, the job on the screen or the file?",
         "Do not repair the job on the screen. Deploy the bundle again, to dev."],
        """
        Run quest.meddle() and then deploy again, just as in mission 12.3:

            databricks bundle deploy
        """,
        "The files are the truth. A change by hand lasts until the next deployment, and nobody can see who made it or why.", manual=True),
    "12.5": M("The real thing", check_12_5,
        ["The same file, the other target.",
         "In the web terminal: databricks bundle deploy -t prod. On the screen, choose prod in the Deployments panel."],
        """
        In the web terminal:

            cd "<FOLDER>"
            databricks bundle deploy -t prod

        On the screen: choose prod in the Deployments panel, and press Deploy.
        """,
        "In a company, a person would not do this. A pull request is approved, and an automatic process deploys with a service principal.", manual=True),

    "13.1": M("Three files", check_13_1,
        ["Compare two lists: the files that are in the folder, and the `source_file` of the rows in `bronze_sales`.",
         "An order can appear twice for a good reason, if it was corrected. But the same order with the same updated_at, twice in one file, means that the file was loaded twice."],
        """
        files = [f.name for f in dbutils.fs.ls("<LANDING>/friday")]
        rows = spark.sql('''
            SELECT source_file, CAST(count(*) / count(DISTINCT order_id, updated_at) AS INT) AS times
            FROM bronze_sales GROUP BY source_file''').collect()
        times = {r["source_file"]: r["times"] for r in rows}
        spark.createDataFrame([(f, times.get(f, 0)) for f in files], "file_name string, times_loaded int") \\
            .write.mode("overwrite").saveAsTable("evidence")
        """,
        "What is missing never shows up in a query on the table itself. You have to compare it with something else."),
    "13.2": M("Once, and only once", check_13_2,
        ["You could remove some rows and add others. Or you could remember that bronze can always be made again from the files.",
         "CREATE OR REPLACE TABLE bronze_sales AS SELECT ... FROM read_files('<LANDING>/friday', format => 'csv', header => true)"],
        """
        %sql
        CREATE OR REPLACE TABLE bronze_sales AS
        SELECT *, _metadata.file_name AS source_file
        FROM read_files('<LANDING>/friday', format => 'csv', header => true)
        """,
        "This is why the files stay in the landing folder, and why bronze has no clever rules: you can throw it away and start again."),
    "13.3": M("Everything is free", check_13_3,
        ["DESCRIBE HISTORY products. When did the prices become zero? And what happened after that?",
         "RESTORE would bring the prices back and lose the new product. Read the good version with VERSION AS OF, and use it to correct only the prices, with MERGE."],
        """
        %sql
        CREATE OR REPLACE TABLE good_prices AS SELECT * FROM products VERSION AS OF 1;
        MERGE INTO products t USING good_prices g ON t.product = g.product
        WHEN MATCHED THEN UPDATE SET t.price = g.price
        """,
        "RESTORE takes back everything, the good changes too. Look at what happened after the accident before you use it."),
    "13.4": M("The only number she wants", check_13_4,
        ["Three things to remember: a corrected order counts once, in its latest version. Some orders have no price. And the website is not in `stores`.",
         "Number the rows of each order_id by updated_at, from the newest, and keep 1. LEFT JOIN stores, with coalesce(region, 'online'). For the price, coalesce the one in the order with the one in `products`."],
        """
        %sql
        CREATE OR REPLACE TABLE friday_report AS
        WITH latest AS (
          SELECT * FROM bronze_sales
          QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY updated_at DESC) = 1
        )
        SELECT coalesce(s.region, 'online') AS region,
               count(*) AS orders,
               round(sum(coalesce(try_cast(l.price AS DOUBLE), p.price) * l.quantity), 2) AS revenue
        FROM latest l
        LEFT JOIN stores s ON l.store_id = s.store_id
        LEFT JOIN products p ON l.product = p.product
        GROUP BY coalesce(s.region, 'online')
        """,
        "One number, and it was wrong for four different reasons. None of them gave an error."),
    "13.5": M("It happened at two in the morning", check_13_5,
        ["Look at the job horizon_quest_friday in Jobs & Pipelines. What is the order of the tasks?",
         "`report` should depend on `load`, and `load` should have retries. In Python, send both tasks again with w.jobs.update."],
        SDK + """load = jobs.Task(task_key="load", max_retries=2, notebook_task=jobs.NotebookTask(notebook_path="<FOLDER>/load_friday"))
report = jobs.Task(task_key="report", depends_on=[jobs.TaskDependency(task_key="load")],
                   notebook_task=jobs.NotebookTask(notebook_path="<FOLDER>/build_report"))
job_id = next(iter(w.jobs.list(name="horizon_quest_friday"))).job_id
w.jobs.update(job_id=job_id, new_settings=jobs.JobSettings(tasks=[load, report]))
""",
        "Two tasks with no line between them start together. On a quiet night, it even works."),
    "13.6": M("One more thing", check_13_6,
        ["Take away the permission first. SHOW GRANTS on the table, and then on the schema: where does it come from?",
         "REVOKE SELECT ON SCHEMA ... FROM `account users`. Then a view with region and count(*) AS customers, and GRANT SELECT on the view only."],
        """
        %sql
        REVOKE SELECT ON SCHEMA <CATALOG>.<SCHEMA> FROM `account users`;
        CREATE OR REPLACE VIEW vip_by_region AS
        SELECT region, count(*) AS customers FROM vip_customers GROUP BY region;
        GRANT SELECT ON VIEW vip_by_region TO `account users`
        """,
        "A permission on a schema covers everything in it, now and in the future. That is handy, until somebody puts the wrong table there."),
}

PHASES = {
    0: {"title": "Boarding", "setup": setup_0},
    1: {"title": "Territory", "setup": setup_1},
    2: {"title": "Ingestion", "setup": setup_2},
    3: {"title": "Transformation", "setup": setup_3},
    4: {"title": "Time machine", "setup": setup_4},
    5: {"title": "Assembly line", "setup": setup_5, "clear": clear_5},
    6: {"title": "Autopilot", "setup": setup_6, "clear": clear_6},
    7: {"title": "The vault", "setup": setup_7, "clear": clear_7},
    8: {"title": "Delivery", "setup": setup_8, "clear": clear_8},
    9: {"title": "Second language", "setup": setup_9},
    10: {"title": "Cold cases", "setup": setup_10},
    11: {"title": "Crossroads", "setup": setup_11, "clear": clear_11},
    12: {"title": "Launch", "setup": setup_12, "clear": clear_12},
    13: {"title": "Black Friday", "setup": setup_13, "clear": clear_13},
}
for _n, _info in PHASES.items():
    _info["missions"] = [m for m in MISSIONS if m.startswith(f"{_n}.")]
