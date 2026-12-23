"""Lakehouse Quest engine: saves, hints, checks and phase set-up."""
import base64
import hashlib
import json
import os
import shutil

from textwrap import dedent

SAVE_VERSION = 1
GAME_SCHEMA = "horizon_quest"
RANKS = [(0, "Visitor"), (10, "Apprentice"), (25, "Data Engineer"), (42, "Lakehouse Keeper")]


class NotYet(Exception):
    """The mission is not solved. The message tells the player why."""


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
    return {"version": SAVE_VERSION, "missions": clean, "events": [str(e) for e in events]}


def new_save():
    return {"version": SAVE_VERSION, "missions": {}, "events": []}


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
        self.state = self._read_save()

    # ---- helpers
    def sql(self, query):
        return self.spark.sql(query)

    def schema(self, phase):
        return f"horizon_quest_p{phase}"

    def landing(self, phase):
        return f"/Volumes/{self.catalog}/{self.schema(phase)}/landing"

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
        code = encode_save(self.state)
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
        print(f"  Catalog: {self.catalog}\n  Schema:  {self.schema(phase)}\n  Files:   {self.landing(phase)}\n")
        self._missions(phase)

    def restart(self, phase):
        """Delete everything in one phase and play it again."""
        self._known(phase)
        self._clear(phase)
        for m in PHASES[phase]["missions"]:
            self.state["missions"].pop(m, None)
        if phase == 0:
            self.state["events"] = []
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
        where = f"`{self.catalog}`.`{self.schema(phase)}`"
        if phase == 1:
            self.sql(f"DROP SCHEMA IF EXISTS {where} CASCADE")
            return
        views = {r["viewName"] for r in self.sql(f"SHOW VIEWS IN {where}").collect() if not r["isTemporary"]}
        tables = {r["tableName"] for r in self.sql(f"SHOW TABLES IN {where}").collect() if not r["isTemporary"]}
        for name in views:
            self.sql(f"DROP VIEW IF EXISTS {self.full(phase, name)}")
        for name in tables - views:
            self.sql(f"DROP TABLE IF EXISTS {self.full(phase, name)}")
        if os.path.isdir(self.landing(phase)):
            for item in os.listdir(self.landing(phase)):
                path = f"{self.landing(phase)}/{item}"
                shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)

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
        for m in done:
            self._use(phase)     # each time: the schema may have been created by the previous mission
            self.play_solution(m)

    def _put(self, phase, path, text):
        target = f"{self.landing(phase)}/{path}"
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w") as f:
            f.write(text)

    def deliver(self, what):
        """New files arrive in the landing volume."""
        if what != "february":
            raise ValueError("Unknown delivery. Try quest.deliver('february').")
        need(self._schema_exists(2), "Start phase 2 first: quest.start(2)")
        self._put(2, "sales/sales_2026_02.csv", FEB_CSV)
        print("A new file arrived: sales/sales_2026_02.csv")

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
            return False
        entry = self._entry(mission)
        first_time = not entry["done"]
        entry["done"] = True
        self._write_save()
        self._use(int(mission.split(".")[0]))
        print(f"DONE  {mission} {m['title']}  {self._stars(mission)}")
        if first_time:
            print(f"\n{m['lesson']}")
        phase = int(mission.split(".")[0])
        if first_time and all(self.is_done(x) for x in PHASES[phase]["missions"]):
            print(f"\n=== Phase {phase} complete: {PHASES[phase]['title']} ===")
            print(f"Rank: {self.rank()}. Run quest.export_save() to keep a copy of your progress.")
        return True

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
            print(f"HINT {level} of 3\n\n{m['hints'][level - 1]}")
        else:
            print(f"HINT 3 of 3: one possible solution\n\n{self.solution(mission)}\n\nWhy: {m['lesson']}")

    def solution(self, mission):
        mission, m = self._mission(mission)
        phase = int(mission.split(".")[0])
        text = dedent(m["solution"]).strip()
        for token, value in (("<LANDING>", self.landing(phase)), ("<CATALOG>", self.catalog),
                             ("<SCHEMA>", self.schema(phase))):
            text = text.replace(token, value)
        return text

    def play_solution(self, mission):
        """Run the reference solution (used to rebuild a phase and by the autoplay test)."""
        text = self.solution(mission)
        if text.startswith("%sql"):
            for statement in text[4:].split(";"):
                if statement.strip():
                    self.sql(statement.strip())
        else:
            exec(compile(text, f"mission {mission}", "exec"), {"spark": self.spark, "quest": self})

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
                  + "\n  ".join(names) + "\n\nTo go ahead, run quest.uninstall(confirm=True)")
            return
        for name in names:
            self.sql(f"DROP SCHEMA IF EXISTS `{self.catalog}`.`{name}` CASCADE")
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


# ---------------------------------------------------------------- missions
def M(title, check, hints, solution, lesson):
    return dict(title=title, check=check, hints=hints, solution=solution, lesson=lesson)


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
}

PHASES = {
    0: {"title": "Boarding", "setup": setup_0},
    1: {"title": "Territory", "setup": setup_1},
    2: {"title": "Ingestion", "setup": setup_2},
}
for _n, _info in PHASES.items():
    _info["missions"] = [m for m in MISSIONS if m.startswith(f"{_n}.")]
