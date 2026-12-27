# How should a music recommender be tested?

By vishalyl

**[Open the live site](https://vishalyl.github.io/recommender-ab-test/)**

![The opening screen: a record made of points of light, one for each recommendation](docs/screenshot.png)

A music service wants to replace its recommender. Before it does, it has to decide what "better" means and how to prove it. This project works out both, using a public log of 46 million plays by 9,238 anonymous listeners.

## What I found

**The usual score is misleading.** On one recorded day, 99.3% of the "correct" recommendations were songs the listener already knew. Replaying old favourites scores almost as well as the full recommender, 0.211 against 0.233, even though it never introduces anything new.

**Songs people choose themselves stick.** Listeners started 13.9% of the songs they had found without a recommendation again within 30 days. For comparable songs first played from a recommendation the figure was 4.4%. This does not prove that recommendations cause fewer returns, because people often search for songs they already like.

**A proper test is large.** Detecting a 5% improvement takes about 21,761 listeners in each group for four weeks. That is about six times what this dataset holds.

**Checking every day is risky.** Stopping a test on the first good day raises false alarms from 5% to 17%. Checking once a week with stricter limits keeps them at 4.8%.

My advice is to run a live test for four weeks and judge the recommender by the new songs that listeners come back to.

## Try it

The site lets you run a simulated test and decide when to stop it. You can plan the size of a test, change the score to see which recommender wins, and compare several ways of answering the same question.

## How it works

1. SQL in DuckDB turns the raw log into first plays, sessions and returns.
2. Recommended songs are matched with similar songs that the same listener found on their own.
3. The test size comes from the spread measured in the data, reduced by using each listener's earlier behaviour (a method called CUPED).
4. Simulated tests with no real difference check how often each stopping rule raises a false alarm.

## Limits

The data covers one service and a sample of listeners chosen by the publisher. Almost nobody in it stopped listening, so it says nothing about keeping customers. Counting returns of every kind, the data cannot tell whether recommended songs do better or worse. Nobody was shown anything by my recommender; every result comes from recorded plays.

## Files

| Path | Contents |
| --- | --- |
| [coldstart/README.md](coldstart/README.md) | Every result, with intervals and method |
| [coldstart/MEMO.md](coldstart/MEMO.md) | One page for a decision maker |
| [coldstart/PLAN.md](coldstart/PLAN.md) | The plan, written before the results |
| [coldstart/analysis.ipynb](coldstart/analysis.ipynb) | Notebook with the main steps |
| `coldstart/sql`, `coldstart/src`, `coldstart/tests` | Code and tests |
| `site` | The website |

## Run it

You need Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run streamlit run app/pages/2_ColdStart.py
cd coldstart
uv run python -m pytest -q tests
```

The tests and the dashboard use the saved results in this repository. Rebuilding those results also needs the public dataset and saved recommendations, which are not included.

## Data

[Yambda](https://huggingface.co/datasets/yandex/yambda) by Yandex, Apache 2.0. The [paper](https://arxiv.org/abs/2505.22238) describes how it was collected.
