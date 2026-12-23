# Lakehouse Quest

Learn Databricks by playing. You are the new data engineer at **Horizon Retail**, a fictional company with messy files and no handover.

Real code, automatic checking, short phases, and it is designed for the **free** Databricks Free Edition.

## Start playing

1. Create a [Databricks Free Edition](https://www.databricks.com/learn/free-edition) account.
2. In **Workspace**, choose **Create > Git folder** and paste `https://github.com/madsonrick/lakehouse-quest`.
3. Open `phases/phase_0_boarding` and run the cells one at a time.

You need basic SQL. Phases 1 and 2 also use a little Python.

## Phases

| Phase | You practise | Status |
|---|---|---|
| 0. Boarding | How the game works, saves, where you are | Ready |
| 1. Territory | Schemas, volumes, tables, comments, views | Ready |
| 2. Ingestion | `read_files`, `COPY INTO`, Auto Loader, nested JSON, rescued data | Ready |
| 3. Transformation | Cleaning, joins, windows, `MERGE` | Planned |
| 4. Time machine | Delta history, restore, optimization | Planned |
| 5. Assembly line | Declarative pipelines and data quality | Planned |
| 6. Autopilot | Jobs | Planned |
| 7. The vault | Permissions, masks, row filters | Planned |
| 8. Delivery | Git, tests, bundles | Planned |

## Commands

| Command | What it does |
|---|---|
| `quest.check("1.1")` | Checks a mission by looking at what you built, not at your code |
| `quest.hint("1.1")` | Next hint. The first is free, the third is the solution |
| `quest.progress()` | Stars and rank |
| `quest.export_save()` / `quest.load_save("...")` | Moves your progress to another account |
| `quest.rebuild(2)` / `quest.restart(2)` | Resets a phase, keeping or erasing its progress |
| `quest.uninstall()` | Removes the game |

Session expired? Run the first code cell again. Your tables and progress are saved in your workspace.

The game only creates schemas whose names start with `horizon_quest`. All data is made up. Nothing is sent anywhere.

## Development

- `engine/quest.py`: engine, game data, checks, hints and reference solutions
- `tools/build_notebooks.py`: source of the notebooks. Edit it and run it; do not edit the `.ipynb` files by hand
- `tests/test_quest.py`: runs on local Spark. Databricks-only commands are simulated
- `tests/autoplay.ipynb`: plays the whole game on a real workspace. Run it before a release

```
pip install -r requirements-dev.txt
sudo mkdir -p /Volumes && sudo chown "$USER" /Volumes
pytest
```

## Disclaimer

Independent project, not affiliated with or endorsed by Databricks. MIT license.
