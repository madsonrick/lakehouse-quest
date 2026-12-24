# Lakehouse Quest

**A game that teaches Databricks by putting you to work.** You get a job, a pile of messy files and a series of missions. You write real SQL and Python, and the game checks what you built.

It is free, open source and made for [Databricks Free Edition](https://www.databricks.com/learn/free-edition), so you need no credit card and no company account.

## The story

It is Monday, your first day as a data engineer at **Horizon Retail**, a chain of stores in Brazil. The last data engineer left on Friday, without a handover.

There is no documentation. Sales arrive as CSV files with missing prices and repeated rows. The website sends nested JSON. Somebody has been typing text into a column that should hold numbers. And the sales manager wants to see her stores tomorrow morning.

You start by finding out where you are. Phase by phase, you turn the mess into a working lakehouse.

## Why a game?

I made this because I find it hard to stay focused on long video courses, and because watching someone else type is not the same as knowing how to do it.

So here:

- **You write the code.** The missions have no multiple-choice questions and no buttons to click.
- **You see why it matters.** Each mission starts with a problem, not with a command to memorise.
- **You learn one idea at a time.** Before each mission there is a short explanation, about a minute long, with an example.
- **You can be wrong safely.** The game tells you what is off, and any phase can be reset.
- **You can stop any time.** Phases are short, and your progress is saved.

## What a mission looks like

Each one has the same three parts, except in the final boss, where nobody explains anything:

1. **The story:** what went wrong at Horizon Retail today.
2. **Learn:** one idea, explained in about a minute, with an example from another business. Already know it? Skip it.
3. **Your turn:** you solve the problem, and the game checks the result.

For example, in phase 2, the February sales file arrives and you have to load it without loading January again. A common first try is to insert everything once more. The game notices:

```
NOT YET  2.3 February arrives

332 rows: January was loaded twice.

Stuck? Run quest.hint("2.3")
```

You fix it and check again:

```
DONE  2.3 February arrives  ***

Good to know: Running it twice is safe: that is called idempotent. A plain INSERT would have duplicated January.
```

The game looks at the **tables you built**, not at your code. If your solution works, it counts, even if it is not the one I had in mind.

Each mission is worth up to three stars. There are three hints: the first is free, the other two cost one star each, and the last one shows a full solution. Stars raise your rank, from *Visitor* to *Lakehouse Keeper*.

## Who it is for

**Level: beginner to intermediate.** The phases get harder as you go.

- People starting with Databricks who already know some SQL
- Analysts and developers moving into data engineering
- Anyone studying for the Databricks Certified Data Engineer Associate exam who wants hands-on practice, and a [practice exam](#studying-for-the-certification) to go with it

**What you should know before you start**

| Phases | SQL | Python |
|---|---|---|
| 0 to 2 | `SELECT`, `WHERE`, `CREATE TABLE` | A little, in two missions: writing a file and Auto Loader |
| 3 to 5 | `JOIN` (inner and left) and `GROUP BY` | None |
| 6 to 8 | Same as before | Functions and simple scripts, in phases 6 and 8 |
| 9 | Same as before | You will write PySpark. Phase 3 first helps a lot |
| 10 | `GROUP BY` | None |
| 11 | None | The same as phase 6, which you should play first. You can also use the screen |
| 12 | None | None, but you edit a YAML file. Phase 8 first |
| 13 | Everything up to phase 7 | Optional |

You do not need to know window functions, `MERGE`, nested data or anything specific to Databricks. That is what the game is for, and the hints show you how.

## The phases

| Phase | What happens | What you practise | Status |
|---|---|---|---|
| 0. Boarding | You sign in, open a locked door and find out where you are | How the game works, catalogs and schemas, saves | Playable |
| 1. Territory | You give the store data a proper home | Schemas, volumes, files, tables, comments, views | Playable |
| 2. Ingestion | Files pile up, and none of them are clean | `read_files`, `COPY INTO`, Auto Loader, nested JSON, rescued data, new columns | Playable |
| 3. Transformation | The numbers do not add up | Cleaning, joins, window functions, `MERGE` | Playable |
| 4. Time machine | Somebody broke a table | Delta history, restore, optimization | Playable |
| 5. Assembly line | Doing it by hand no longer scales | Declarative pipelines, data quality rules | Playable |
| 6. Autopilot | It has to run while you sleep | Jobs, dependencies, repairing failures | Playable |
| 7. The vault | Not everyone should see everything | Permissions, column masks, row filters, tags and policies | Playable |
| 8. Delivery | Your work goes to production | Tests and bundles | Playable |
| 9. Second language | You inherit a team that only speaks Python | PySpark: cleaning, joins, unions, windows | Playable |
| 10. Cold cases | Six problems that nobody solved | Skew, spill, broadcast, slow jobs, clusters that do not start | Playable |
| 11. Crossroads | One job has to handle every kind of day | Parameters, conditions, loops, run if, triggers | Playable |
| 12. Launch | Your work leaves the notebook | Deploying a bundle: validate, variables, dev and prod | In testing |
| 13. Black Friday | The final boss: everything at once, and no lessons | All of the above | Playable |

Everything was tested on Free Edition, except the three missions of phase 12 in which you deploy a bundle yourself. Those have only been tested with a simulated deployment.

This is an early version. If something breaks or a mission is confusing, please [open an issue](https://github.com/madsonrick/lakehouse-quest/issues).

## Studying for the certification

Open `exam/practice_exam` at any time. You do not need to finish the game first.

- **Practice exam:** 45 multiple-choice questions in 90 minutes, with the sections and weights of the real one. At the end you see your score in each section, what to review, and an explanation of every mistake. Each exam picks 45 out of 135 questions, so the first three do not repeat any. After that, the ones you got wrong come back first.
- **For the exam:** near the end of each phase, short comparisons of what the exam asks and the missions do not show: which compute to use, which trigger, how to read the Spark UI, and so on.
- **Quizzes:** five questions at the end of phases 1 to 12.
- **[Study map](exam/study_map.md):** every topic of the exam guide, and where the game explains it.

All questions were written for this game, from the topics in the [official exam guide](https://www.databricks.com/learn/certification/data-engineer-associate). They are **not** real exam questions, this is not an official or complete course, and a good score does not promise that you will pass. Found a mistake in a question? Please [open an issue](https://github.com/madsonrick/lakehouse-quest/issues).

## Start playing

1. Create a [Databricks Free Edition](https://www.databricks.com/learn/free-edition) account.
2. In **Workspace**, choose **Create > Git folder** and paste `https://github.com/madsonrick/lakehouse-quest`.
3. Open `phases/phase_0_boarding` and run the cells one at a time. *Run all* skips the game.

**Session expired?** Run the first code cell again and carry on. Your tables and progress are saved in your workspace.

**Changing accounts?** Export a save code, load it in the new account, and the game rebuilds the missions you had finished.

## Commands

| Command | What it does |
|---|---|
| `quest.check("1.1")` | Checks a mission by looking at what you built, not at your code |
| `quest.hint("1.1")` | Next hint. The first is free, the third is the solution |
| `quest.progress()` | Stars and rank |
| `quest.deliver("...")` | Receives a new file, when a mission asks for it |
| `quest.pipeline("...")` / `quest.run_pipeline()` | Saves and runs your pipeline in phase 5 |
| `quest.meddle()` | Somebody changes your job by hand, in phase 12 |
| `quest.quiz(3)` | Five questions about a phase |
| `quest.exam()` | Starts the practice exam, or goes back to it |
| `quest.answer("1b 2c")` / `quest.finish()` | Answers questions / ends the exam and shows the result |
| `quest.export_save()` / `quest.load_save("...")` | Moves your progress to another account |
| `quest.rebuild(2)` / `quest.restart(2)` | Resets a phase, keeping or erasing its progress |
| `quest.uninstall()` | Removes the game |

## What it does in your workspace

The game only creates things whose names start with `horizon_quest`: schemas and, in phases 5, 6, 8, 11, 12 and 13, one pipeline, workspace folders and a few jobs. In phase 7, you create one governed tag, which belongs to the whole account. In phase 12, there is also a folder called `my_bundle`, inside the folder of the game, and the jobs that you deploy from it. No schedule or trigger is left running. All data is made up and generated by the game itself, and nothing is sent anywhere. To remove everything, run `quest.uninstall()`.

## Development

- `engine/quest.py`: engine, game data, checks, hints and reference solutions
- `engine/questions.py`: questions of the practice exam and the quizzes
- `tools/lessons.py`: the lesson before each mission, and the notes for the exam
- `tools/build_notebooks.py`: source of the notebooks. Edit it and run it; do not edit the `.ipynb` files by hand
- `tests/test_quest.py`: runs on local Spark. Databricks-only commands, pipelines and jobs are simulated
- `tests/autoplay.ipynb`: plays the game on a real workspace, except the missions of phase 12 that need a person. Run it before a release

```
pip install -r requirements-dev.txt
sudo mkdir -p /Volumes && sudo chown "$USER" /Volumes
pytest
```

## Disclaimer

Independent project, not affiliated with or endorsed by Databricks. MIT license.
