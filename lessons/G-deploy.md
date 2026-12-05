# G Deploy

So far everything runs on your laptop, started by you. In real life it runs on servers, started by a
scheduler, configured by environment variables, updated by releases, and killed without warning. In
this phase you build a small copy of that on your own machine with Docker Compose. It behaves much
like a hosting platform such as Railway: each service is a container, some run forever, some run on
a schedule and exit. All lessons here are mentor-checked.

Run the world inside Compose too, so containers can reach it:
`uv run world serve --host 0.0.0.0`, or a `world` service in your compose file.

---

## G01 Put it in a box

**The need.** "It works on my machine" is not a deployment.

**Build.** A `Dockerfile` for your project (use `uv` inside it). The image takes every setting from
environment variables and writes the warehouse to a mounted volume.

**Done when.** `docker run --env-file .env.docker -v ./data:/data my-pipeline load` loads, and
`check a` still passes on your laptop.

**Explain back.** What is in the image, and what is not (and must never be)?

---

## G02 A small Railway on your laptop

**The need.** Several jobs must run on a schedule, and the webhook receiver must always be up.

**Build.** A `compose.yaml` with:
- `pos-load`, `backoffice-load`, `south-load`, `build`: jobs that run and **exit**
- `south-receiver`: a service that stays up and restarts if it crashes (`restart: unless-stopped`)
- a scheduler service that starts the jobs on a timetable, for example every 10 minutes
  ([supercronic](https://github.com/aptible/supercronic) or a small loop of your own)

**Done when.** You leave it running for 30 minutes while advancing the world's clock, and show your
mentor the control tables: every job ran on time, none overlapped, every run finished.

**Explain back.**
1. Why must a scheduled job exit? What happens on a platform if it does not?
2. Why does the receiver restart on its own, but the jobs do not?

---

## G03 Staging and production

**The need.** You want to try a change somewhere that is not the real thing.

**Build.** Two copies of the stack: `docker compose -p staging` and `docker compose -p prod`, with
their own env files (`.env.staging`, `.env.prod`), their own volumes and their own world. Commit a
`.env.example` with every variable and no values; never commit the real ones.

**Done when.** You show the two stacks running side by side with different data.

**Explain back.** What would happen if staging's env file pointed at production's warehouse?

---

## G04 Containers do not share disks

**The need.** Your jobs share SQLite and DuckDB files through a volume. On a hosting platform, each
service has its own disk, or none.

**Build.** Move the control plane to a Postgres container. Rewrite the lease to use Postgres (an
update inside a transaction, or an advisory lock). Note what happens to the warehouse: it still needs
one shared place, which is why phase H exists.

**Done when.** Two `pos-load` containers started together: one loads, one stops at once, as in A06.

**Explain back.** Why was SQLite fine on a laptop and wrong on a platform?

---

## G05 Releases

**The need.** A change must reach production in a way you can undo.

**Build.** Tag every image with its git commit (`my-pipeline:3f9c2a1`). Deploy means: build, run on
staging, check, then set `IMAGE_TAG` for prod and `docker compose up -d`. Keep a `RELEASES.md` with
one line per release: tag, date, what changed.

**Done when.** You release twice, then roll production back to the first tag in one command.

**Explain back.** Why tag with the commit and not `latest`?

---

## G06 A bad release

**The need.** Your mentor makes a release that breaks production (you do not know how).

**Build.** Find it from logs and control tables, roll back first, then fix forward with a new release.
Write three lines in `RELEASES.md` about what happened.

**Done when.** Production is green again and your note names the cause.

**Explain back.** Why roll back before fixing?

---

## G07 Stopping politely

**The need.** Platforms stop containers to deploy them. `docker stop` sends `SIGTERM` and waits ten
seconds before `SIGKILL`.

**Build.** On `SIGTERM`, your load stops between store-days, records its run as `failed` with the
reason "stopped", and releases its lease. Compare with A06, where the run was killed and marked `died`
by the next run.

**Done when.** `docker stop` during a run leaves a `failed` run with reason "stopped" and no live
lease; the next run starts at once.

**Explain back.** Why stop between store-days and not in the middle of one?

---

## G08 Changing a table that is in use

**The need.** You want a new column in bronze (the payment mode), while the scheduled jobs keep running.

**Build.** A migration step that adds the column, run before the new code is deployed. Show that
the old code still works against the new table, so the order of deploys does not matter.

**Done when.** You deploy the migration, then the code, with no failed run in between.

**Explain back.** What would go wrong if the new code went out before the migration?

---

## G09 The empty-database trap

**The need.** A typo in `WAREHOUSE_PATH` (`/data/warehuose.duckdb`) makes DuckDB create a new, empty
database. Every load succeeds. Every report is empty or, worse, half-empty.

**Build.** Make every job refuse to write unless the warehouse already exists and has the schemas it
expects. Creating a warehouse is a separate, explicit command.

**Done when.** With the typo, the job fails loudly at start; without it, it runs.

**Explain back.** Why is "it ran without errors" not proof that it did the right thing?

---

## G10 The real thing (optional)

**The need.** See what changes on a real platform.

**Build.** With your mentor, deploy one job to Railway (or a similar host) on a free plan: its
schedule, its environment variables, its logs. The world must be reachable from it, so run the world
there too.

**Done when.** The job runs on its schedule and you can show its logs.

**Explain back.** What did the platform give you that Compose did not, and what did you lose?
