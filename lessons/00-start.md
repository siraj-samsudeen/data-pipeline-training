# 00 Start

## The need

You are joining a grocery chain's data team. The chain's tills, back office and spreadsheets all hold
pieces of the truth. Your job, over the next weeks, is to bring them together so that someone can
ask "how much did Karama sell last week?" and get one right answer.

Today you only look around.

## Set up

```bash
cd data-pipeline-training
uv sync
uv run academy
```

The academy opens in your browser. It holds the lessons, and on the right: the world's clock and
dials, the checker, every call made to the till API, and your explain-back notes. Each button shows
the command it runs; you can type any of them in a terminal instead.

In the academy, create the world, then start the Shop POS (World tab).

Make your own project folder next to the kit, put it under git, and start Claude Code there:

```bash
mkdir ../my-pipeline && cd ../my-pipeline
git init
claude
```

Tell the academy where it is ("Change" next to *Your project*, at the top).

## Build with Claude Code

1. Ask Claude Code to read `../data-pipeline-training/toyworld/api.py` and tell you, in plain words,
   what the Shop POS API offers. Do not let it change anything.
2. Ask it to call `/today` and `/stores` with curl, and watch the calls arrive in the academy's
   *API calls* tab. The key is `toy-pos-key-2026`, sent as the
   `X-Api-Key` header. Then ask for one page of bills of store S01 for 1-Feb.
3. Ask it what happens when you ask for today's bills. Try it.
4. Ask it to open `../data-pipeline-training/.world/out/backoffice.db` and list the tables and a row of each.
5. Write `CLAUDE.md` in your project **yourself**, five lines at most: what this project is, how to
   run it, and one rule you want Claude Code to follow (for example: "explain a plan before
   writing code").

## Done when (mentor-checked)

- You show your mentor one bill from the API and say what each field means.
- Your `CLAUDE.md` is committed.

## Explain back, without AI

1. What does "a closed day" mean for the Shop POS, and why will it not give you today's bills?
2. A bill has `billed_at` in UTC. What time was it in the shop?
3. What is in the back office that the tills do not know?

## In real life

Every warehouse starts with someone reading API docs and poking at endpoints. The habit to keep:
look at real rows before you design anything.
