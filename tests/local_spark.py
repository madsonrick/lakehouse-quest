"""Stand-in for Databricks: real Spark for the queries, small shims for Databricks-only commands.

It covers game logic. It does NOT prove that COPY INTO, Auto Loader, read_files or volumes
behave this way on Databricks: tests/autoplay.ipynb does that on a real workspace.

Two behaviours seen on a real workspace are reproduced on purpose:
- dropping the current schema sends the session back to `default`
- a volume dropped and created again under the same name cannot be read by Spark in that session
"""
import os
import re
import shutil

from pyspark.sql import functions as F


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
        schema = spark.read.json(path).schema
        return Frame(self.local, spark.readStream.schema(schema).json(path))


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
        self.spark, self.catalog, self.table = spark, spark.catalog, spark.table
        self.volumes, self.history, self.copied = set(), {}, {}
        self.dropped = set()

    def readable(self, path):
        schema, volume = path.split("/")[3:5]
        if (schema, volume) in self.dropped:
            raise RuntimeError(f"[PATH_NOT_FOUND] stale volume: {path}")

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
            return self.rows("operation", self.history.get(self._key(m[1]), ["WRITE"]))
        if m := re.match(r"DROP SCHEMA IF EXISTS (\S+) CASCADE", q):
            c, s = m[1].replace("`", "").split(".")
            shutil.rmtree(f"/Volumes/{c}/{s}", ignore_errors=True)
            self.dropped |= {x for x in self.volumes if x[0] == s}
            if self.spark.catalog.currentDatabase() == s:
                self.spark.sql("USE default")
            self.volumes = {x for x in self.volumes if x[0] != s}
            for log in (self.history, self.copied):
                for k in [k for k in log if k[0] == s]:
                    del log[k]
        if m := re.match(r"DROP TABLE IF EXISTS (\S+)", q):
            self.history.pop(self._key(m[1]), None)
            self.copied.pop(self._key(m[1]), None)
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
                df = reader.csv(m[1]).select("*", F.col("_metadata"))
                q = q.replace("SELECT *", "SELECT * EXCEPT (_metadata)")
            df.createOrReplaceTempView("read_files_result")
            q = re.sub(r"read_files\(.*\)\s*$", "read_files_result", q, flags=re.S)
        if m := re.match(r"CREATE OR REPLACE TABLE (\S+)", q):
            self.spark.sql(f"DROP TABLE IF EXISTS {m[1]}")
            q = q.replace("CREATE OR REPLACE TABLE", "CREATE TABLE", 1)
        return self.spark.sql(q)
