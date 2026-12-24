"""A small imitation of the Databricks SDK client: pipelines, jobs and workspace files.

Like local_spark.py, it only proves the logic of the game. tests/autoplay.ipynb proves the rest.
"""
import base64
import json
import os
import re
import shutil
from pathlib import Path
from types import SimpleNamespace as Obj

import yaml

from databricks.sdk.errors import NotFound, ResourceConflict
from databricks.sdk.service import jobs


def enum(value):
    return Obj(value=value)


class FakeClient:
    def __init__(self, local, root):
        self.local, self.root, self.ids = local, root, iter(range(1, 10_000))
        # Folders made through the API may stay invisible to open() for a while, so here they always are.
        self.folders = set()
        self.owners = {}
        self.notebooks, self.pipes, self.job_list, self.run_list = {}, {}, {}, {}
        self.current_user = Obj(me=lambda: Obj(user_name="ana@example.com"))
        self.dbutils = Obj(fs=Obj(mkdirs=lambda p: os.makedirs(p, exist_ok=True), cp=self.copy, mv=shutil.move,
                                  ls=lambda p: [Obj(name=f.name, size=f.stat().st_size) for f in Path(p).iterdir()]))
        self.tag_policies = Obj(
            list_tag_policies=lambda: [Obj(tag_key=k) for k in local.governed],
            create_tag_policy=lambda t: local.governed.add(t.tag_key), delete_tag_policy=local.governed.remove)
        self.policies = Obj(
            list_policies=lambda kind, name, include_inherited: [Obj(name=n) for s, n in local.policies if s == name.split(".")[-1]],
            delete_policy=lambda kind, schema, name: local.policies.pop((schema.split(".")[-1], name)))
        self.workspace = Obj(mkdirs=self.folders.add, import_=self.upload, delete=self.delete_folder)
        self.pipelines = Obj(list_pipelines=lambda filter: list(self.pipes.values()), create=self.create_pipeline,
                             delete=self.delete_pipeline, start_update=self.start_update,
                             get_update=lambda p, u: Obj(update=Obj(state=enum(self.pipes[p].state))),
                             list_pipeline_events=lambda p, max_results: self.pipes[p].errors)
        self.api_client = Obj(do=lambda method, path, query: self.delete_pipeline(path.split("/")[-1], query["cascade"] == "true"))
        self.jobs = Obj(list=lambda name=None: [j for j in self.job_list.values() if name in (None, j.settings.name)],
                        get=lambda i: self.job_list[i], create=self.create_job, update=self.update_job,
                        delete=lambda job_id: self.job_list.pop(job_id), run_now=self.run_now,
                        list_runs=lambda job_id: [r for r in reversed(self.run_list.values()) if r.job_id == job_id],
                        get_run=lambda run_id, include_history=False: self.run_list[run_id], repair_run=self.repair)

    def copy(self, first, second):
        self.local.readable(first)          # like Spark, dbutils cannot read a volume that was dropped and created again
        shutil.copyfile(first, second)

    def upload(self, path, content, **_):
        self.notebooks[path] = base64.b64decode(content).decode()

    def delete_folder(self, path, recursive):
        # Files written with open() arrive a little later, and fail if their folder is gone.
        if os.path.isdir(path) and os.listdir(path):
            raise RuntimeError(f"AsyncFlushFailedException: The parent folder ({path}) does not exist")
        if path not in self.folders:
            raise NotFound(path)
        self.folders.remove(path)

    # ---- pipelines
    def create_pipeline(self, name, libraries, development=False, **_):
        pipeline = Obj(name=name, pipeline_id=f"p{next(self.ids)}", path=libraries[0].notebook.path, state=None, errors=[],
                       development=development, retrying=False)
        self.pipes[pipeline.pipeline_id] = pipeline
        return pipeline

    def delete_pipeline(self, pipeline_id, cascade=False):
        if cascade:
            for name, kind in list(self.local.kinds.items()):
                self.local.sql(f"DROP {kind.replace('_', ' ').replace('STREAMING ', '')} IF EXISTS horizon_quest_p5.{name}")
        self.owners = {name: "a deleted pipeline" for name in self.local.kinds}
        self.local.events.clear()
        del self.pipes[pipeline_id]

    def start_update(self, pipeline_id):
        pipeline, spark = self.pipes[pipeline_id], self.local
        update = f"u{next(self.ids)}"
        if pipeline.retrying:
            raise ResourceConflict("An active update already exists")
        try:
            code = self.notebooks[pipeline.path].split("\n", 1)[1]
            for text in code.split(";"):
                m = re.match(r"\s*CREATE OR REFRESH (STREAMING TABLE|MATERIALIZED VIEW) (\w+)\s*(\(.*?ROW\s*\))?\s*AS\s+(.*)", text, re.S)
                if not m:
                    assert not text.strip(), text
                    continue
                kind, name, rule, query = m.groups()
                owner = self.owners.get(name) if name in spark.kinds else None
                assert owner in (None, pipeline_id), f"Table {name} is already managed by {owner}"
                if rule:
                    condition = re.search(r"EXPECT \((.+?)\) ON VIOLATION DROP ROW", rule)[1]
                    query = f"SELECT * FROM ({query}) WHERE {condition}"
                    spark.events.append(json.dumps({"flow_progress": {"data_quality": {"expectations": [{"dataset": f"c.s.{name}"}]}}}))
                spark.kinds.pop(name, None)
                spark.sql(f"CREATE OR REPLACE TABLE horizon_quest_p5.{name} AS {query.strip().replace('FROM STREAM read_files', 'FROM read_files')}")
                spark.kinds[name] = kind.replace(" ", "_")
                self.owners[name] = pipeline_id
            pipeline.state = "COMPLETED"
        except Exception as e:
            pipeline.state = "FAILED"
            pipeline.retrying = not pipeline.development        # outside development mode, it tries again by itself
            pipeline.errors = [Obj(message=str(e), level=enum("ERROR"), origin=Obj(update_id=update))]
        return Obj(update_id=update)

    # ---- bundles: what `databricks bundle deploy -t target` does, for the bundle of phase 12
    def deploy(self, folder, target="dev"):
        with open(f"{folder}/databricks.yml") as f:
            config = yaml.safe_load(f)
        chosen = config["targets"][target]
        text = json.dumps(config["resources"]["jobs"]["launch"])
        for name, variable in config.get("variables", {}).items():
            text = text.replace(f"${{var.{name}}}", chosen.get("variables", {}).get(name, variable["default"]))
        settings = jobs.JobSettings.from_dict(json.loads(text))
        if chosen["mode"] == "development":
            settings.name = f"[dev ana] {settings.name}"
        self.folders.add("/Workspace/Users/ana@example.com/.bundle/horizon_quest_bundle")
        old = next((j for j in self.job_list.values() if j.settings.name == settings.name), None)
        if old:
            old.settings = settings
            return old
        job = Obj(job_id=next(self.ids), settings=settings)
        self.job_list[job.job_id] = job
        return job

    # ---- jobs
    def create_job(self, name, tasks=None, **rest):
        job = Obj(job_id=next(self.ids), settings=jobs.JobSettings(name=name, tasks=tasks, **rest))
        self.job_list[job.job_id] = job
        return job

    def update_job(self, job_id, new_settings):
        for field in ("tasks", "schedule", "trigger", "parameters", "timeout_seconds"):
            if getattr(new_settings, field) is not None:
                setattr(self.job_list[job_id].settings, field, getattr(new_settings, field))

    def run_now(self, job_id, job_parameters=None):
        run = Obj(run_id=next(self.ids), job_id=job_id, parameters=job_parameters or {}, repair_history=[Obj(type=enum("ORIGINAL"))], tasks=[], state=None)
        self.run_list[run.run_id] = run
        self.execute(run)
        return run

    def repair(self, run_id, rerun_all_failed_tasks):
        self.run_list[run_id].repair_history.append(Obj(type=enum("REPAIR")))
        self.execute(self.run_list[run_id])

    def execute(self, run):
        settings = self.job_list[run.job_id].settings
        parameters = {p.name: p.default for p in settings.parameters or []} | run.parameters
        results, answers, values = {}, {}, {}

        def fill(text):
            return re.sub(r"\{\{tasks\.(\w+)\.values\.(\w+)\}\}", lambda m: json.dumps(values[m[1], m[2]]), text)

        def notebook(task, more):
            given = parameters | (task.notebook_task.base_parameters or {}) | more
            dbutils = Obj(widgets=Obj(text=lambda name, default: given.setdefault(name, default), get=given.__getitem__),
                          jobs=Obj(taskValues=Obj(set=lambda key, value: values.update({(task.task_key, key): value}))))
            code = self.notebooks[task.notebook_task.notebook_path].replace("spark_catalog.", "")
            exec(code, {"spark": self.local, "dbutils": dbutils})

        for task in settings.tasks:
            before = [(results[d.task_key], d.outcome in (None, answers.get(d.task_key))) for d in task.depends_on or []]
            if before and all(r == "EXCLUDED" or not chosen for r, chosen in before):
                results[task.task_key] = "EXCLUDED"
                continue
            always = task.run_if == jobs.RunIf.ALL_DONE
            if task.condition_task:
                assert task.condition_task.op == jobs.ConditionTaskOp.GREATER_THAN
                answers[task.task_key] = str(int(fill(task.condition_task.left)) > int(task.condition_task.right)).lower()
                results[task.task_key] = "SUCCESS"
                continue
            if not always and any(results[d.task_key] != "SUCCESS" for d in task.depends_on or []):
                results[task.task_key] = "UPSTREAM_FAILED"
                continue
            try:
                if task.spark_python_task:
                    results[task.task_key] = "SUCCESS"
                    continue
                if task.for_each_task:
                    for item in json.loads(fill(task.for_each_task.inputs)):
                        given = task.for_each_task.task.notebook_task.base_parameters
                        notebook(task.for_each_task.task, {k: v.replace("{{input}}", item) for k, v in given.items()})
                else:
                    notebook(task, {})
                results[task.task_key] = "SUCCESS"
            except Exception:
                results[task.task_key] = "FAILED"
        run.tasks = [Obj(task_key=k, state=Obj(result_state=enum(v))) for k, v in results.items()]
        final = "SUCCESS" if set(results.values()) <= {"SUCCESS", "EXCLUDED"} else "FAILED"
        run.state = Obj(life_cycle_state=enum("TERMINATED"), result_state=enum(final))
