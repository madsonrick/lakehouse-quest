import json
import os
import re
import shutil
import sys
from pathlib import Path

import pytest
from pyspark.sql import SparkSession

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "engine"), str(ROOT / "tests"), str(ROOT / "tools")]
import databricks.sdk
import databricks.sdk.service.jobs
import lessons
import quest as engine
from fake_client import FakeClient
from local_spark import LocalSpark


@pytest.fixture(scope="session")
def spark(tmp_path_factory):
    s = (SparkSession.builder.master("local[2]")
         .config("spark.sql.warehouse.dir", str(tmp_path_factory.mktemp("wh")))
         .config("spark.sql.shuffle.partitions", 2).config("spark.ui.enabled", False)
         .config("spark.sql.legacy.createHiveTableByDefault", False).getOrCreate())
    yield s
    s.stop()


@pytest.fixture
def quest(spark, tmp_path, monkeypatch):
    local = LocalSpark(spark)
    client = FakeClient(local, tmp_path)
    monkeypatch.setattr(databricks.sdk, "WorkspaceClient", lambda: client)
    monkeypatch.setattr(engine.time, "sleep", lambda seconds: None)
    shutil.rmtree("/Volumes/spark_catalog", ignore_errors=True)
    for name in ("south_stores", "stores"):
        kind = "VIEW" if name == "south_stores" else "TABLE"
        spark.sql(f"DROP {kind} IF EXISTS default.{name}")
    for s in ["horizon_quest"] + [f"horizon_quest_p{p}" for p in engine.PHASES]:
        local.sql(f"DROP SCHEMA IF EXISTS `spark_catalog`.`{s}` CASCADE")
    local.dropped.clear()
    game = engine.Quest(local)
    game.users_root, game.repo = str(tmp_path), tmp_path

    def by_hand(mission):
        if mission == "12.4":
            game.meddle()
        job = client.deploy(game.folder(12), "prod" if mission == "12.5" else "dev")
        if mission == "12.3":
            client.jobs.run_now(job_id=job.job_id)

    game.by_hand = by_hand
    return game


def solve(quest, *missions):
    for m in missions:
        quest.play_solution(m)
        assert quest.check(m), m


def test_every_mission_fails_before_and_passes_after(quest):
    for phase, info in engine.PHASES.items():
        quest.start(phase)
        for m in info["missions"]:
            assert not quest.check(m), f"{m} passes without solving it"
            quest.play_solution(m)
            assert quest.check(m), m
    assert quest.score() == 3 * len(engine.MISSIONS)
    assert quest.rank() == "Lakehouse Keeper"


@pytest.mark.parametrize("phase", list(engine.PHASES))
def test_rebuild_and_restart_in_the_same_session(quest, phase):
    missions = engine.PHASES[phase]["missions"]
    quest.start(phase)
    solve(quest, *missions)
    quest.rebuild(phase)
    assert all(quest.check(m) for m in missions)
    quest.restart(phase)
    assert not any(quest.is_done(m) for m in missions)
    if phase == 1:
        quest.spark.dropped.clear()                      # the game asks for a new session here
    solve(quest, *missions)
    leaked = [t.name for t in quest.spark.spark.catalog.listTables("default") if not t.isTemporary]
    assert not leaked   # nothing leaks out of the game


def test_new_session_and_new_account(quest, spark, capsys):
    quest.start(2)
    solve(quest, "2.1", "2.2", "2.3")
    again = engine.Quest(quest.spark)                    # same workspace, new session
    assert again.is_done("2.3")
    again.start(2)
    assert again.check("2.3")
    code = engine.encode_save(again.state)
    again.uninstall(confirm=True)                        # new, empty account
    fresh = engine.Quest(LocalSpark(spark))
    assert not fresh.is_done("2.1")
    fresh.load_save(code)
    fresh.start(2)
    assert all(fresh.check(m) for m in ("2.1", "2.2", "2.3"))
    solve(fresh, "2.4")


def test_common_mistakes_are_rejected(quest):
    s = quest.spark
    quest.start(1)
    solve(quest, "1.1", "1.2", "1.3")
    s.sql("CREATE TABLE stores (store_id STRING, city STRING, region STRING)")
    assert not quest.check("1.4")
    solve(quest, "1.4")
    s.sql("CREATE TEMPORARY VIEW south_stores AS SELECT * FROM stores WHERE region = 'south'")
    assert not quest.check("1.6")
    s.sql("DROP VIEW south_stores")
    quest.start(2)
    s.sql(f"CREATE TABLE sales_copy AS SELECT * FROM read_files('{quest.landing(2)}/sales', header => true)")
    assert not quest.check("2.2")                        # right rows, wrong tool
    quest.deliver("february")
    assert not quest.check("2.3")


def test_transformation_traps(quest):
    s = quest.spark
    quest.start(3)
    solve(quest, "3.1")
    s.sql("CREATE OR REPLACE TABLE orders_unique AS SELECT * FROM orders_typed "
          "QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY updated_at) = 1")
    assert not quest.check("3.2")                        # kept the old version
    solve(quest, "3.2")
    s.sql("CREATE OR REPLACE TABLE orders_priced AS SELECT o.order_id, o.store_id, coalesce(o.price, p.list_price) AS price, "
          "coalesce(o.price, p.list_price) * quantity AS amount FROM orders_unique o JOIN price_list p ON o.product = p.product")
    assert not quest.check("3.3")                        # an inner join loses the gift cards
    solve(quest, "3.3")
    s.sql("CREATE OR REPLACE TABLE revenue_by_region AS SELECT region, count(*) AS orders, sum(amount) AS revenue "
          "FROM orders_priced JOIN stores USING (store_id) GROUP BY region")
    assert not quest.check("3.4")                        # the region without sales is missing


def test_time_machine_traps(quest):
    s = quest.spark
    quest.start(4)
    s.sql("CREATE OR REPLACE TABLE culprit AS SELECT 1 AS version")
    assert not quest.check("4.1")                        # the harmless update
    solve(quest, "4.1", "4.2")
    s.sql("CREATE OR REPLACE TABLE inventory AS SELECT * FROM inventory_before")
    assert not quest.check("4.3")                        # right numbers, but no RESTORE
    quest.rebuild(4)
    solve(quest, "4.3")


def test_pipeline_traps(quest, capsys):
    quest.start(5)
    assert not quest.pipeline("CREATE OR REFRESH MATERIALIZED VIEW x AS SELECT * FROM missing_table")
    assert "missing_table" in capsys.readouterr().out                       # the player sees the real error
    where = "CREATE OR REFRESH MATERIALIZED VIEW silver_orders AS SELECT * FROM bronze_orders WHERE price > 0;"
    quest.pipeline(quest._fill("5.1", engine.BRONZE + where))
    assert quest.check("5.1") and not quest.check("5.2")                    # WHERE is not a quality rule
    solve(quest, "5.2", "5.3", "5.4")
    quest.deliver("day_2")
    assert not any(quest.check(m) for m in ("5.1", "5.4", "5.5"))
    assert "quest.run_pipeline()" in capsys.readouterr().out
    assert quest.run_pipeline() and quest.check("5.5")


def test_tables_left_by_a_deleted_pipeline(quest):
    quest.start(5)
    solve(quest, "5.1", "5.2", "5.3", "5.4", "5.5")
    quest.client.delete_pipeline(quest._pipeline_id())       # deleted by hand on the screen: the tables stay
    assert quest.spark.kinds
    quest.restart(5)
    assert not quest.spark.kinds
    solve(quest, "5.1")


def test_uninstall_removes_everything(quest):
    for phase in (5, 6, 8, 12, 13):
        quest.start(phase)
    solve(quest, "5.1", "6.1", "8.1")
    client = quest.client
    quest.uninstall(confirm=True)
    assert not client.pipes and not client.job_list
    assert not client.folders and not os.path.exists(quest.folder(8)) and not os.path.exists(quest.folder(12))
    assert not any(quest._schema_exists(p) for p in engine.PHASES)


def test_job_traps(quest):
    quest.start(6)
    solve(quest, "6.1", "6.2", "6.3")
    quest.spark.sql("CREATE OR REPLACE TABLE incident AS SELECT 'report' AS task")
    assert not quest.check("6.3")                                           # the victim, not the cause
    quest.spark.sql("CREATE TABLE exchange_rate AS SELECT 0.2 AS rate")
    quest.client.jobs.run_now(job_id=quest._job().job_id)
    assert not quest.check("6.4")                                           # a new run is not a repair


def test_file_traps(quest):
    quest.start(1)
    solve(quest, "1.1", "1.2", "1.3")
    folder = quest.landing(1)
    os.makedirs(f"{folder}/backup")
    shutil.move(f"{folder}/stores.csv", f"{folder}/backup/stores.csv")
    assert not quest.check("1.7")                                           # moved, not copied
    solve(quest, "1.3", "1.7")


def test_pyspark_traps(quest):
    from pyspark.sql import functions as F
    s = quest.spark
    quest.start(9)

    def save(df, name):
        df.write.mode("overwrite").saveAsTable(name)

    solve(quest, "9.2")
    save(s.table("signups").dropDuplicates(["member_id", "full_name"]).withColumn("points", F.lit(0)), "members")
    assert not quest.check("9.3")                                           # duplicates removed before cleaning
    north = s.table("visits_north").withColumn("coupon", F.lit(None).cast("string"))
    save(north.withColumn("region", F.lit("north")).union(s.table("visits_south").withColumn("region", F.lit("south"))), "visits")
    assert not quest.check("9.4")                                           # by position: the ids change places
    solve(quest, "9.3", "9.4")
    visits = s.table("visits")
    save(visits.join(s.table("members"), "member_id", "left_semi"), "unknown_visits")
    assert not quest.check("9.5")
    save(visits.groupBy("region").agg(F.count("*").alias("visits"), F.count("member_id").alias("members"),
                                      F.avg("spent").alias("average_spent")), "region_report")
    assert not quest.check("9.6")
    save(visits.groupBy("member_id").agg(F.max("visit_date").alias("visit_date"), F.max("spent").alias("spent")), "last_visits")
    assert not quest.check("9.7")                                           # the largest amount, not the last one


def test_cold_case_traps(quest):
    s = quest.spark
    quest.start(10)
    for stage in (1, 3, 4, "'two'"):
        s.sql(f"CREATE OR REPLACE TABLE skewed_stage AS SELECT {stage} AS stage_id")
        assert not quest.check("10.1")
    for stage in (1, 2, 4):
        s.sql(f"CREATE OR REPLACE TABLE spilling_stage AS SELECT {stage} AS stage_id")
        assert not quest.check("10.2")
    s.sql("CREATE OR REPLACE TABLE broadcast_list AS SELECT join_id, right_table AS small_table FROM joins WHERE right_mb <= 10")
    assert not quest.check("10.3")                                          # the small one can be on the left
    for task, day in (("load_files", "2026-03-01"), ("report", "2026-03-05"), ("join_customers", "2026-03-13")):
        s.sql(f"CREATE OR REPLACE TABLE slowdown AS SELECT '{task}' AS task_key, DATE'{day}' AS since")
        assert not quest.check("10.4")
    s.sql("CREATE OR REPLACE TABLE prescriptions AS SELECT case_id, 'bigger_warehouse' AS treatment FROM cases")
    assert not quest.check("10.6")
    s.sql("CREATE OR REPLACE TABLE prescriptions AS SELECT case_id, 'magic' AS treatment FROM cases")
    assert not quest.check("10.6")


def test_boss_traps(quest, capsys):
    s = quest.spark
    quest.start(13)
    s.sql("CREATE OR REPLACE TABLE evidence AS SELECT source_file AS file_name, 2 AS times_loaded FROM bronze_sales GROUP BY source_file")
    assert not quest.check("13.1")                                          # part 3 is not in the table
    s.sql("CREATE OR REPLACE TABLE clean AS SELECT DISTINCT * FROM bronze_sales")
    s.sql("CREATE OR REPLACE TABLE bronze_sales AS SELECT * FROM clean")
    assert not quest.check("13.2") and "still missing" in capsys.readouterr().out
    solve(quest, "13.2")
    good = quest._fill("13.4", engine.dedent(engine.MISSIONS["13.4"]["solution"])).strip()[4:]
    s.sql(good)
    assert not quest.check("13.4") and "the revenue is" in capsys.readouterr().out      # the prices are still zero
    s.sql("RESTORE TABLE products TO VERSION AS OF 1")
    assert not quest.check("13.3") and "restore took it away" in capsys.readouterr().out
    quest.rebuild(13)
    solve(quest, "13.2", "13.3")
    s.sql(good.replace("LEFT JOIN stores", "JOIN stores"))
    assert not quest.check("13.4") and "website" in capsys.readouterr().out
    s.sql(good.replace("updated_at DESC", "updated_at"))
    assert not quest.check("13.4") and "corrected order" in capsys.readouterr().out
    s.sql(f"REVOKE SELECT ON TABLE {quest.full(13, 'vip_customers')} FROM `account users`")
    assert not quest.check("13.6") and "from above" in capsys.readouterr().out


def test_policy_traps(quest):
    s = quest.spark
    quest.start(7)
    s.sql("ALTER TABLE suppliers ALTER COLUMN phone SET TAGS ('horizon_quest_private' = '')")
    assert not quest.check("7.7")                                           # a normal tag is not a governed one
    solve(quest, "7.7")
    s.sql("CREATE OR REPLACE FUNCTION hide(phone STRING) RETURNS STRING RETURN '***'")
    for table in ("suppliers", "employees"):
        s.sql(f"ALTER TABLE {table} ALTER COLUMN phone SET MASK hide")
    assert not quest.check("7.8")                                           # masks do not cover tomorrow's table
    assert not s.spark.catalog.tableExists("tomorrow")
    quest.rebuild(7)
    assert quest.check("7.7") and not quest.check("7.8")
    solve(quest, "7.8")
    quest.uninstall(confirm=True)
    assert not s.governed and not s.policies


def test_new_column_traps(quest):
    quest.start(2)
    with pytest.raises(ValueError):
        quest.deliver("coupons")                                            # first load what is there
    quest.spark.sql(f"CREATE TABLE bronze_loyalty AS SELECT * FROM read_files('{quest.landing(2)}/loyalty', header => true)")
    quest.deliver("coupons")
    assert not quest.check("2.7")                                           # not a stream


def test_smart_job_traps(quest):
    jobs = databricks.sdk.service.jobs
    quest.start(11)
    solve(quest, "11.1", "11.2", "11.3", "11.4")
    job = quest._job(engine.SMART_JOB)
    tasks = {t.task_key: t for t in job.settings.tasks}
    quest.client.jobs.run_now(job_id=job.job_id)
    assert not quest.check("11.5")                                          # the quiet day was not tried
    tasks["clean_up"].run_if = None
    assert not quest.check("11.4") and quest.check("11.3")
    tasks["each_region"].for_each_task.concurrency = None
    assert not quest.check("11.3") and quest.check("11.2")
    tasks["load_orders"].depends_on[0].outcome = "false"
    assert not quest.check("11.2") and quest.check("11.1")
    job.settings.parameters = [jobs.JobParameterDefinition(name="day", default="")]
    assert not quest.check("11.1")


def test_bundle_traps(quest, capsys):
    quest.start(12)
    file = f"{quest.folder(12)}/databricks.yml"
    solve(quest, "12.1")
    with pytest.raises(ValueError):
        quest.meddle()                                                      # nothing is deployed yet
    copied = engine.FINAL_BUNDLE.replace("    variables:\n      message: Good morning, director\n", "")
    with open(file, "w") as f:
        f.write(copied)
    assert not quest.check("12.2")                                          # prod says the same as dev
    solve(quest, "12.2")
    job = quest.client.deploy(quest.folder(12))
    assert not quest.check("12.3")                                          # deployed, but never run
    solve(quest, "12.3")
    assert not quest.check("12.4")
    quest.meddle()
    assert not quest.check("12.4") and job.settings.timeout_seconds == 60
    solve(quest, "12.4", "12.5")
    quest.by_hand = None                                                    # a real player
    quest.rebuild(12)
    assert "cannot deploy for you" in capsys.readouterr().out
    assert quest.check("12.2") and not quest.check("12.3") and quest.is_done("12.3")
    assert not quest.client.job_list


def test_weak_tests_are_caught(quest):
    quest.start(8)
    solve(quest, "8.1")
    weak = "from discounts import final_price\n" + "".join(f"def test_{i}():\n    assert final_price(100, 10) == 90\n" for i in range(3))
    with open(f"{quest.folder(8)}/test_discounts.py", "w") as f:
        f.write(weak)
    assert not quest.check("8.2")
    with open(f"{quest.folder(8)}/databricks.yml", "w") as f:
        f.write("bundle: [not, a, mapping]")
    assert not quest.check("8.3") and not quest.check("8.4")


def right_letters(quest, wrong=()):
    test = quest.state["test"]
    letters = []
    for n, i in enumerate(test["ids"], 1):
        good = "abcd"[engine.options(i, test["seed"]).index(engine.bank().by_id[i][3])]
        letters.append(f"{n}{good if n not in wrong else 'abcd'[('abcd'.index(good) + 1) % 4]}")
    return letters


def test_question_bank():
    bank = engine.bank()
    assert sum(s[1] for s in bank.SECTIONS.values()) == 45
    for section, (_, amount, _, _) in bank.SECTIONS.items():
        assert sum(q[1] == section for q in bank.EXAM) == 3 * amount        # three exams without repeats
    assert len(bank.by_id) == len(bank.EXAM) + len(bank.QUIZ)
    for q in bank.EXAM + bank.QUIZ:
        assert len(q) == 6 and len(q[4]) == 3 and len({q[3], *q[4]}) == 4, q[0]
        assert not re.search(r"\b(option|answer) [a-dA-D]\b", q[5]), q[0]     # the options are shuffled
    for name, group in (("exam", bank.EXAM), ("quiz", bank.QUIZ)):          # the length must not give it away
        assert sum(len(q[3]) > max(map(len, q[4])) for q in group) / len(group) < 0.35, name
        assert sum(len(q[3]) < min(map(len, q[4])) for q in group) / len(group) < 0.35, name


def test_exam_from_start_to_finish(quest, capsys):
    quest.exam()
    first = list(quest.state["test"]["ids"])
    assert len(set(first)) == 45
    letters = right_letters(quest, wrong={3, 40})
    assert "\n1. " in capsys.readouterr().out
    quest.answer(" ".join(letters[:9]))
    assert "\n10. " in capsys.readouterr().out
    again = engine.Quest(quest.spark)                    # the session ended: nothing is lost
    again.exam()
    assert "Answered: 9 of 45" in capsys.readouterr().out
    again.finish()
    assert "test" in again.state and "36 question(s) without an answer" in capsys.readouterr().out
    again.answer("\n".join(letters[9:]))
    again.finish()
    out = capsys.readouterr().out
    assert "RESULT: 43 of 45" in out and out.count("Why:") == 2
    again.exam()
    assert not set(first) & set(again.state["test"]["ids"])                 # the second one is all new
    again.finish(anyway=True)
    assert [r["right"] for r in again.state["results"]] == [43, 0]
    again.exam()
    assert len(set(again.state["seen"]) | set(again.state["test"]["ids"])) == 135       # and so is the third
    again.answer(" ".join(right_letters(again)))
    again.finish()
    missed = set(again.state["missed"])
    assert len(missed) == 47                                                # 2 in the first and all 45 of the second
    capsys.readouterr()
    again.exam()                                         # nothing new is left: mistakes come back first
    assert "(0 new to you)" in capsys.readouterr().out
    assert len(missed & set(again.state["test"]["ids"])) == 45
    again.answer(" ".join(right_letters(again)))
    again.finish()
    assert len(again.state["missed"]) == 2


def test_exam_time_is_up(quest, capsys):
    quest.exam()
    letters = right_letters(quest)
    quest.answer(letters[0])
    quest.state["test"]["started"] -= 91 * 60
    quest.answer(letters[1])
    assert "Time is up" in (out := capsys.readouterr().out) and "RESULT: 1 of 45" in out


def test_quiz(quest, capsys):
    for phase in sorted({q[1] for q in engine.bank().QUIZ}):
        quest.quiz(phase)
        quest.answer(" ".join(right_letters(quest)))
        assert "RESULT: 5 of 5" in capsys.readouterr().out
    assert quest.score() == 0 and "test" not in quest.state
    quest.exam()
    quest.quiz(1)
    assert quest.state["test"]["kind"] == "exam"         # a quiz never replaces an exam


def test_answer_formats():
    assert engine.read_answers("1b 2C, 3) a\n4. d 5-b 6:c 10 a", 45) == {1: "b", 2: "c", 3: "a", 4: "d", 5: "b", 6: "c", 10: "a"}
    for bad in ("", "b c d", "1e", "46a", "0a", "1b banana", "12"):
        with pytest.raises(ValueError):
            engine.read_answers(bad, 45)


def test_saves_and_the_exam(quest):
    old = {"version": 1, "missions": {"0.1": {"done": True, "hints": 0}}, "events": ["exported"]}
    quest.load_save(engine.encode_save(old))             # a code made before the exam existed
    assert quest.is_done("0.1") and quest.state["results"] == []
    quest.exam()
    quest.finish(anyway=True)
    quest.exam()
    kept = engine.validate_save(json.loads(json.dumps(quest.state)))
    assert kept["test"]["ids"] == quest.state["test"]["ids"] and len(kept["seen"]) == 45
    assert quest.export_save() is None


def test_nothing_extra_on_the_screen(quest):
    quest.start(0)
    result = quest.check("0.1")
    assert not result and repr(result) == ""


def blocks(text, language):
    return re.findall(rf"```{language}\n(.*?)```", text, re.S)


@pytest.mark.parametrize("mission", list(engine.MISSIONS))
def test_every_mission_has_a_short_lesson(mission):
    text = lessons.LESSONS[mission]
    prose = re.sub(r"```.*?```", "", text, flags=re.S)
    least = 5 if mission.startswith("13.") else 20                          # the boss only says where to look
    assert least <= len(re.findall(r"[A-Za-z']+", prose)) <= 130, "too short or too long"
    for code in blocks(text, "python"):
        compile(code, mission, "exec")
    built = set(re.findall(r"(?:TABLE|VIEW|INTO|(?:toTable|saveAsTable)\(\")\s*(?:IF NOT EXISTS )?(\w+)", engine.MISSIONS[mission]["solution"])) - {"IF"}
    for name in {n for n in built if "_" in n and n not in ("price_updates",)}:
        assert name not in text, f"the example uses {name}, which is the answer"


def test_notes_and_study_map():
    assert set(lessons.EXAM_NOTES) == {q[1] for q in engine.bank().QUIZ}
    for phase, notes in lessons.EXAM_NOTES.items():
        for note in notes:
            assert note.strip().startswith("### ") and len(re.findall(r"[A-Za-z']+", note)) < 260, (phase, note[:40])
            for code in blocks(note, "python"):
                compile(code, "note", "exec")
    where = " " + " ".join(w for _, topics in lessons.STUDY_MAP for _, w in topics)
    assert {m for m in re.findall(r"\d+\.\d", where)} <= set(engine.MISSIONS)
    assert len(lessons.STUDY_MAP) == len(engine.bank().SECTIONS)


def test_yaml_examples():
    import yaml
    for text in [*lessons.LESSONS.values(), *(n for notes in lessons.EXAM_NOTES.values() for n in notes)]:
        for code in blocks(text, "yaml"):
            assert isinstance(yaml.safe_load(code), dict)


def test_hints_cost_stars_and_do_not_drop_after_solving(quest, capsys):
    quest.start(0)
    quest.hint("0.1"); quest.hint("0.1")
    solve(quest, "0.1")
    assert quest.score() == 2
    quest.hint("0.1")
    assert quest.score() == 2
    assert "CREATE OR REPLACE TABLE crew" in capsys.readouterr().out


def test_restart_only_touches_one_phase(quest):
    quest.start(0); solve(quest, "0.1")
    quest.start(1); solve(quest, "1.1")
    quest.restart(1)
    assert quest.is_done("0.1") and not quest.is_done("1.1")


def test_broken_saves(quest):
    code = engine.encode_save(quest.state)
    for bad in ("", "abc", code[:-6], "0" * 8 + code[8:]):
        with pytest.raises(ValueError):
            quest.load_save(bad)
    with open(quest.save_path, "w") as f:
        f.write("{not json")
    assert engine.Quest(quest.spark).state == engine.new_save()
    assert os.path.exists(quest.save_path + ".broken")


def test_uninstall_asks_first(quest):
    quest.uninstall()
    assert os.path.exists(os.path.dirname(quest.save_path))


@pytest.mark.parametrize("path", sorted(ROOT.glob("*/*.ipynb")), ids=lambda p: p.stem)
def test_notebooks(path):
    cells = json.loads(path.read_text())["cells"]
    source = ["".join(c["source"]) for c in cells if c["cell_type"] == "code"]
    for text in source:
        if not text.startswith("%"):
            compile(text, path.name, "exec")
    if path.stem.startswith("phase_"):
        n = int(path.stem.split("_")[1])
        assert [f'quest.check("{m}")' for m in engine.PHASES[n]["missions"]] == [t for t in source if t.startswith("quest.check")]
