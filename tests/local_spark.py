"""Stand-in for Databricks: real Spark for the queries, small shims for Databricks-only commands.

It covers game logic. It does NOT prove that COPY INTO, Auto Loader, read_files or volumes
behave this way on Databricks: tests/autoplay.ipynb does that on a real workspace.

Some behaviours seen on a real workspace are reproduced on purpose:
- dropping the current schema sends the session back to `default`
- a volume dropped and created again under the same name cannot be read by Spark in that session
- deleting a pipeline leaves its tables behind, unless cascade is requested, and another
  pipeline cannot take them over (see fake_client.py)
"""
import os
import re
import shutil
from pathlib import Path

from pyspark.sql import functions as F

NAME = r"([\w`.]+)"


class Reader:
    def __init__(self, local):
        self.local, self.opts = local, {}

    def format(self, name):
        assert name == "cloudFiles"
        return self

    def option(self, key, value):
        self.opts[key] = value
        return self

    def load(self, path):
        assert "cloudFiles.schemaLocation" in self.opts
        self.local.readable(path)
        spark = self.local.spark
        if self.opts["cloudFiles.format"] == "csv":
            return Evolving(self.local, self.opts, path)
        schema = spark.read.json(path).schema
        return Frame(self.local, spark.readStream.schema(schema).json(path))


class Evolving:
    """Auto Loader with CSV files: it stops when a new column appears, and knows it the next time."""

    def __init__(self, local, options, path):
        self.local, self.options, self.path, self.writeStream = local, options, path, self

    def option(self, k, v):
        self.options[k] = v
        return self

    def trigger(self, availableNow):
        return self

    def toTable(self, name):
        def memory(option, file):
            os.makedirs(self.options[option], exist_ok=True)
            return Path(self.options[option]) / file
        schema, done = memory("cloudFiles.schemaLocation", "columns"), memory("checkpointLocation", "files")
        seen = done.read_text().split() if done.exists() else []
        new = [f for f in sorted(os.listdir(self.path)) if f not in seen]
        read = lambda f: self.local.spark.read.csv(f"{self.path}/{f}", header=True, inferSchema=True)
        columns = {c for f in new for c in read(f).columns}
        known = set(schema.read_text().split()) if schema.exists() else columns
        schema.write_text(" ".join(known | columns))
        if columns - known:
            raise RuntimeError(f"[UNKNOWN_FIELD_EXCEPTION.NEW_FIELDS_IN_FILE] {columns - known}")
        frames = [self.local.spark.table(name)] if self.local.spark.catalog.tableExists(name) else []
        whole = None
        for df in frames + [read(f) for f in new]:
            whole = df if whole is None else whole.unionByName(df, allowMissingColumns=True)
        if new:
            assert not frames or set(whole.columns) == set(frames[0].columns) or self.options.get("mergeSchema") == "true"
            self.local._rewrite(name, whole.schema, whole.collect(), "STREAMING UPDATE")
        done.write_text(" ".join(seen + new))
        return self

    def awaitTermination(self):
        pass


class Frame:
    def __init__(self, local, df):
        self.local, self.writeStream = local, self
        self.writer = df.writeStream.format("parquet")

    def option(self, k, v):
        self.writer = self.writer.option(k, v)
        return self

    def trigger(self, availableNow):
        self.writer = self.writer.trigger(availableNow=availableNow)
        return self

    def toTable(self, name):
        self.local.log(name, "STREAMING UPDATE")
        return self.writer.toTable(name)


class LocalSpark:
    def __init__(self, spark):
        self.spark, self.catalog = spark, spark.catalog
        self.volumes, self.history, self.copied = set(), {}, {}
        self.dropped = set()
        self.versions = {}      # table -> [(schema, rows)], one per write
        self.grants, self.tags = set(), set()
        self.kinds, self.events = {}, []     # tables made by a pipeline, and its event log
        self.governed, self.policies, self.new_tag = set(), {}, True      # ABAC: (schema, name) -> (function, tag)
        self.masks, self.filters, self.functions, self.props, self.clustered = {}, {}, {}, {}, {}

    def _forget(self, key):
        """A table was dropped or replaced."""
        for state in (self.history, self.copied, self.versions, self.masks, self.filters, self.props, self.clustered):
            state.pop(key, None)
        self.grants = {g for g in self.grants if g[0] != key}
        self.tags = {t for t in self.tags if t[0] != key[1]}

    # ---- Delta stand-in: every write keeps a snapshot
    def _snapshot(self, name, operation):
        df = self.spark.table(name)
        self.versions.setdefault(self._key(name), []).append((df.schema, df.collect()))
        self.log(name, operation)

    def _rewrite(self, name, schema, rows, operation):
        self.spark.sql(f"DROP TABLE IF EXISTS {name}")
        self.spark.createDataFrame(rows, schema).write.saveAsTable(name)
        self._snapshot(name, operation)

    def _call(self, function, column):
        argument, body = self.functions[self._key(function)]
        return re.sub(rf"\b{argument}\b", column, body)

    def table(self, name):
        df, key = self.spark.table(name), self._key(name)
        if key in self.filters:
            df = df.where(self._call(*self.filters[key]))
        if key in self.masks:
            column, function = self.masks[key]
            df = df.withColumn(column, F.expr(self._call(function, column)))
        for (schema, _), (function, tag) in self.policies.items():
            for table, column, name in self.tags:
                if (schema, table) == key and name == tag:
                    df = df.withColumn(column, F.expr(self._call(function, column)))
        return df

    def databricks_only(self, q):
        """Commands plain Spark does not have. Returns NotImplemented when q is not one of them."""
        make = self.spark.createDataFrame
        if m := re.match(rf"DROP MATERIALIZED VIEW IF EXISTS {NAME}", q):
            if self.kinds.get(self._key(m[1])[1]) != "MATERIALIZED_VIEW":
                raise RuntimeError(f"{m[1]} is not a materialized view")
            self.kinds.pop(self._key(m[1])[1])
            return self.sql(f"DROP TABLE IF EXISTS {m[1]}")
        if (m := re.match(rf"DROP TABLE IF EXISTS {NAME}", q)) and self._key(m[1])[0] == "horizon_quest_p5":
            if self.kinds.get(self._key(m[1])[1]) == "MATERIALIZED_VIEW":
                raise RuntimeError(f"{m[1]} is a materialized view, use DROP MATERIALIZED VIEW")
            self.kinds.pop(self._key(m[1])[1], None)
        if "event_log(" in q:
            return make([(e,) for e in self.events], "details string")
        if (m := re.match(rf"DESCRIBE TABLE EXTENDED {NAME}", q)) and self._key(m[1])[1] in self.kinds:
            return make([("Type", self.kinds[self._key(m[1])[1]])], "col_name string, data_type string")
        if m := re.match(rf"SHOW GRANTS ON (?:TABLE|SCHEMA) {NAME}", q):
            rows = [(who, what, kind) for key, what, who, kind in self.grants if key == self._key(m[1])]
            return make(rows, "Principal string, ActionType string, ObjectType string")
        if m := re.match(rf"(GRANT|REVOKE) (.+?) ON (TABLE|VIEW|SCHEMA) {NAME} (?:TO|FROM) `(.+?)`", q):
            item = (self._key(m[4]), m[2], m[5], m[3])
            return self.grants.add(item) if m[1] == "GRANT" else self.grants.discard(item)
        if m := re.match(rf"CREATE OR REPLACE FUNCTION {NAME}\((\w+) STRING\) RETURNS \w+\s+RETURN (.*)", q, re.S):
            self.functions[self._key(m[1])] = (m[2], re.sub(r"is_account_group_member\('\w+'\)", "false", m[3]))
            return None
        if m := re.match(rf"ALTER TABLE {NAME} ALTER COLUMN (\w+) SET MASK {NAME}", q):
            self.masks[self._key(m[1])] = (m[2], m[3])
            return None
        if m := re.match(rf"ALTER TABLE {NAME} SET ROW FILTER {NAME} ON \((\w+)\)", q):
            self.filters[self._key(m[1])] = (m[2], m[3])
            return None
        if m := re.match(rf"ALTER TABLE {NAME} ALTER COLUMN (\w+) SET TAGS \('(\w+)'", q):
            return self.tags.add((self._key(m[1])[1], m[2], m[3]))
        if m := re.match(rf"CREATE OR REPLACE POLICY (\w+) ON SCHEMA {NAME}\s+COLUMN MASK {NAME} TO `account users`\s+"
                         rf"FOR TABLES MATCH COLUMNS has_tag\('(\w+)'\) AS (\w+) ON COLUMN \5$", q):
            if m[4] not in self.governed or self.new_tag:
                self.new_tag = False                    # the first try after creating a tag fails, as on Databricks
                raise RuntimeError(f"Compilation error with message 'Unknown tag policy key `{m[4]}`'")
            self.policies[(self._key(m[2])[1], m[1])] = (m[3], m[4])
            return None
        if m := re.search(r"information_schema.column_tags .*table_name = '(\w+)'", q):
            return make([t[1:] for t in self.tags if t[0] == m[1]], "column_name string, tag_name string")
        if m := re.match(rf"ALTER TABLE {NAME} ADD CONSTRAINT (\w+) CHECK \((.+)\)", q):
            self.props[self._key(m[1])] = [(f"delta.constraints.{m[2]}", m[3])]
            return None
        if m := re.match(rf"SHOW TBLPROPERTIES {NAME}", q):
            return make(self.props.get(self._key(m[1]), []), "key string, value string")
        if m := re.match(rf"ALTER TABLE {NAME} CLUSTER BY \((\w+)\)", q):
            self.clustered[self._key(m[1])] = [m[2]]
            return None
        if m := re.match(rf"DESCRIBE DETAIL {NAME}", q):
            return make([(self.clustered.get(self._key(m[1]), []),)], "clusteringColumns array<string>")
        if m := re.match(rf"OPTIMIZE {NAME}", q):
            return self._snapshot(m[1], "OPTIMIZE")
        if m := re.match(rf"UPDATE {NAME} SET (\w+) = ([\w.]+)(?: WHERE (.+))?$", q):
            df = self.spark.table(m[1])
            kind = dict(df.dtypes)[m[2]]
            df = df.withColumn(m[2], F.expr(f"CAST(CASE WHEN {m[4] or 'true'} THEN {m[3]} ELSE {m[2]} END AS {kind})"))
            return self._rewrite(m[1], df.schema, df.collect(), "UPDATE")
        if m := re.match(rf"RESTORE TABLE {NAME} TO VERSION AS OF (\d+)", q):
            return self._rewrite(m[1], *self.versions[self._key(m[1])][int(m[2])], "RESTORE")
        if m := re.match(rf"CREATE OR REPLACE TABLE {NAME} DEEP CLONE {NAME}", q):
            df = self.spark.table(m[2])
            return self._rewrite(m[1], df.schema, df.collect(), "CLONE")
        if m := re.match(rf"MERGE INTO {NAME} t USING good_prices g", q):     # only the case of mission 13.3
            df, good = self.spark.table(m[1]), dict(map(tuple, self.spark.table("good_prices").collect()))
            return self._rewrite(m[1], df.schema, [(p, good.get(p, price)) for p, price in df.collect()], "MERGE")
        if m := re.match(rf"MERGE INTO {NAME} t", q):          # only the case of mission 3.6
            df = self.spark.table(m[1])
            rows = dict(tuple(r) for r in df.collect())
            for product, price, action in self.spark.table("price_updates").collect():
                rows.pop(product, None) if action == "discontinued" else rows.update({product: price})
            return self._rewrite(m[1], df.schema, list(rows.items()), "MERGE")
        return NotImplemented

    def readable(self, path):
        schema, volume = path.split("/")[3:5]
        if (schema, volume) in self.dropped:
            raise RuntimeError(f"[PATH_NOT_FOUND] stale volume: {path}")

    def createDataFrame(self, rows, schema):
        return self.spark.createDataFrame(rows, schema)

    @property
    def readStream(self):
        return Reader(self)

    def _key(self, name):
        parts = name.replace("`", "").split(".")
        return parts[-2] if len(parts) > 1 else self.spark.catalog.currentDatabase(), parts[-1]

    def log(self, name, operation):
        self.history.setdefault(self._key(name), []).append(operation)

    def rows(self, column, values):
        return self.spark.createDataFrame([(v,) for v in values], f"{column} string")

    def sql(self, query):
        q = query.strip()
        if q.startswith("USE CATALOG"):
            return
        if m := re.match(r"CREATE VOLUME IF NOT EXISTS (\S+)", q):
            c, s, v = m[1].replace("`", "").split(".")
            os.makedirs(f"/Volumes/{c}/{s}/{v}", exist_ok=True)
            self.volumes.add((s, v))
            return
        if m := re.match(r"SHOW VOLUMES IN (\S+)", q):
            return self.rows("volume_name", [v for s, v in self.volumes if s == m[1].replace("`", "").split(".")[-1]])
        if m := re.match(r"DESCRIBE HISTORY (\S+)", q):
            log = self.history.get(self._key(m[1]), ["WRITE"])
            return self.spark.createDataFrame(list(enumerate(log)), "version int, operation string")
        if (result := self.databricks_only(q)) is not NotImplemented:
            return result
        if m := re.search(rf"{NAME} VERSION AS OF (\d+)", q):
            schema, rows = self.versions[self._key(m[1])][int(m[2])]
            self.spark.createDataFrame(rows, schema).createOrReplaceTempView("old_version")
            q = q.replace(m[0], "old_version")
        if m := re.match(r"DROP SCHEMA IF EXISTS (\S+) CASCADE", q):
            c, s = m[1].replace("`", "").split(".")
            shutil.rmtree(f"/Volumes/{c}/{s}", ignore_errors=True)
            self.dropped |= {x for x in self.volumes if x[0] == s}
            if self.spark.catalog.currentDatabase() == s:
                self.spark.sql("USE default")
            self.volumes = {x for x in self.volumes if x[0] != s}
            for key in {k for k in [*self.history, *self.versions] if k[0] == s}:
                self._forget(key)
            self.grants = {g for g in self.grants if s not in g[0]}
            self.policies = {k: v for k, v in self.policies.items() if k[0] != s}
        if m := re.match(r"DROP TABLE IF EXISTS (\S+)", q):
            self._forget(self._key(m[1]))
        if q == "CREATE TABLE IF NOT EXISTS sales_copy":
            return
        if m := re.match(r"COPY INTO (\S+) FROM '([^']+)'", q):
            self.readable(m[2])
            seen = self.copied.setdefault(self._key(m[1]), set())
            new = sorted(set(f"{m[2]}/{f}" for f in os.listdir(m[2])) - seen)
            if new:
                self.spark.read.option("header", True).csv(new).write.mode("append").saveAsTable(m[1])
                seen.update(new)
                self.log(m[1], "COPY INTO")
            return
        if m := re.search(r"read_files\('([^']+)'(.*?)\)\s*$", q, re.S):
            self.readable(m[1])
            reader = self.spark.read.option("header", True)
            if s := re.search(r"schema => '([^']+)'", m[2]):
                df = reader.schema(s[1] + ", _bad STRING").option("columnNameOfCorruptRecord", "_bad").csv(m[1])
                df = df.withColumnRenamed("_bad", "_rescued_data")
            else:
                df = reader.option("inferSchema", True).csv(m[1]).select("*", F.col("_metadata"))
                q = q.replace("SELECT *", "SELECT * EXCEPT (_metadata)")
            df.createOrReplaceTempView("read_files_result")
            q = re.sub(r"read_files\(.*\)\s*$", "read_files_result", q, flags=re.S)
        if m := re.match(r"CREATE OR REPLACE TABLE (\S+)", q):
            self.spark.sql(f"DROP TABLE IF EXISTS {m[1]}")
            self._forget(self._key(m[1]))
            self.spark.sql(q.replace("CREATE OR REPLACE TABLE", "CREATE TABLE", 1))
            return self._snapshot(m[1], "CREATE TABLE AS SELECT")
        if m := re.match(rf"INSERT INTO {NAME}", q):
            self.spark.sql(q)
            return self._snapshot(m[1], "WRITE")
        return self.spark.sql(q)
