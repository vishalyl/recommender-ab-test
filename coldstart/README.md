# What makes listeners come back to a song, and how should a new recommender be tested?

**Answer.** Songs that listeners start themselves are far more likely to be started by them again: 13.9% within 30 days, against 4.4%
for comparable songs first played from a recommendation. Counting returns of any kind, the data **cannot tell** which is better: +0.8 percentage points (+0.1 to +1.5) with the planned matching,
which missed its balance target, and -0.4 (-1.1 to +0.2), no clear difference, with the better balanced second method.
So test a new recommender live on new songs that listeners keep: a 5% rise needs about 21,761 listeners per group for four weeks, six times what this dataset holds.

**Organic** means "not started from a personalised feed or playlist". It can include plays nobody picked one by one, such as an album running on. "Own choice" and "started by the listener" are shorthand for it here.

![Recommended against organic first plays](figures/1_recommended_against_organic.png)

Data: Yandex Yambda 50M, anonymous. 46,467,212 listens, 9,238 listeners, 300 days. The publisher sampled the
listeners, so nothing here describes all listeners of the service. [PLAN.md](PLAN.md) was committed before outcomes were looked at.
The ColdStart project's test day had been looked at many times before: those results are post hoc.

## 1. How people listen
| | |
|---|---|
| Plays started by a recommendation | 48% |
| Plays that repeat a track (after 60 days in the log) | 77% |
| Median session | 10 plays, 22 minutes |
| Plays on the top 1% of tracks | 49% |
| Tracks played only once | 36% |
| Listeners still active in the last 30 days | 99.7% |

* **Churn cannot be measured.** The sample holds almost only listeners who were still active at the end (figure 5).
* **Left edge:** the log cannot show what was played before day 0, so first plays count only after 60 days. **Right edge:** every first play has 30 days of follow-up.
* Without any adjustment, organic finds return sooner (10.5% against 7.5% in 7 days) and recommended ones
  overtake from day 14 (figure 2).

## 2. Three listener groups
| Group | Listeners | Plays they start | Active days of 60 | Plays that are first plays |
|---|---|---|---|---|
| Choosers | 41% | 84% | 37 | 16% |
| Light samplers | 24% | 42% | 13 | 54% |
| Lean-back listeners | 36% | 26% | 42 | 23% |

They pass both tests set in the plan: agreement over resamples 0.91 (needed 0.80), and 76%
(75% to 77%) stay in their group over the next 60 days (needed 60%, chance 35%).
But they are **cuts through a continuum, not natural types**: data with no groups and equally persistent listeners keeps 72% (exploratory; a separate check got 74%), and separation is 0.22 against 0.19 for data with no
groups at all. A simple three-way rule reproduces 73% of the labels (exploratory). Use them to split a report, not to describe people.

## 3. Recommended against organic first plays
**Estimand:** the average difference in 30-day return (a play of at least half the track on a later day) for recommended first plays that have a comparable organic first play by the
same listener. 3,000 randomly drawn listeners; 1,138,637 recommended and 689,296 organic first plays matched on listener, 30-day block, popularity and track age.
Recommended first plays without a match are left out (1,751,661 before matching), so the result describes the matched ones only.

| Outcome | Recommended | Organic | Difference, points (95% interval) |
|---|---|---|---|
| **Any return in 30 days (primary)** | 20.6% | 19.8% | +0.8 (+0.1 to +1.5) |
| Return started by the listener | 4.1% | 13.1% | -9.0 (-9.5 to -8.6) |
| Any return in 7 days | 6.5% | 9.8% | -3.2 (-3.7 to -2.8) |
| First play reached half the track | 62.3% | 51.4% | +10.9 (+9.7 to +12.0) |

Any return was the plan's **primary** outcome. Return started by the listener was a **secondary** outcome in the plan (Holm corrected with the other secondary outcomes) and stays one, although it gives the clearest result.

**Why "cannot tell" for the primary outcome**
* The planned matching missed its balance target of 0.1 standard deviations on four of 13 factors (figure 4): how often *other* people chose the track (-0.69), time since the session began (+0.29),
  track length (-0.13) and hour of day (-0.11).
* Overlap weights balance all 13 and give -0.4 (-1.1 to +0.2). They also describe a different population: plays that could have gone either way, not all matched recommended plays. The gap between the two numbers mixes both reasons.
* Exploratory checks lean lower: -2.1 within the same day, -1.5 for tracks that others choose about equally often.
* The answer depends on how long you wait: -3.2 points at 7 days, +0.8 at 30. See the ten-day step below.
* A hidden factor with risk ratios of only 1.25 on both sides would erase the matched result (E-value; 1.08 for the interval).
* The negative control, other listening in the next week, should show nothing and shows 1.013 times as much (1.003 to 1.024): some confounding remains.

**Own-choice returns** hold up better: overlap weights give -9.5 (-10.0 to -9.0, exploratory), and a hidden factor would need risk ratios of
5.7. This is still **not proof of cause**. People search for songs they already like (intent), the log does not show it, and it may be that strong.
Most returns after a recommended first play involve no play that the listener started.

**The ten-day step (exploratory).** Recommended repeats of a track start to climb exactly 240 hours after its last play (figure 6): the next 24 hours hold 1.80 times as many as the 24 hours before
(1.64 to 1.97, 1,799 listeners with such repeats among 2,000 drawn at random). Organic repeats do not: 0.99 (0.95 to 1.04).
It appears in all five 60-day periods. It is probably a rule of the service, such as not repeating a track for ten days; that cause is **inferred**, nothing documents it. It bends the curve in figure 2.

**By group** (Holm corrected, same weak balance): recommended first plays return more often among Lean-back listeners (+3.6) and less among Choosers (-3.3).

## 4. How to test a new recommender
* **Metric:** kept discoveries, the tracks a listener first plays during the test and plays again on a later day of it. Replaying favourites cannot raise it.
  The recommender can, by serving the same new song twice, and the ten-day step feeds it. So report beside it the version that counts only own-choice returns, which needs no more listeners: 20,488 per group (exploratory).
* **Guardrails:** hours, active days, share of plays stopped before half, dislikes.
* **Size** for a 5% rise, 80% power, 28 days: 26,445 per group, or 21,761 with CUPED; for a 10% rise 5,723. The dataset has 3,406 per group and could only see a rise of 13.2%.
  20,695 assumes everyone gains the same number of songs; if everyone gains the same percentage, heavy listeners gain more, the spread grows, and 21,761 are needed.
* **CUPED** removes 17.7% of the variance (12.8% to 23.8%).
* **A/A runs:** 5.1% false alarms with listeners as the unit. Treating plays as the unit gives 92%.
* **Peeking:** stopping at the first significant day gives 17.2% false alarms. Weekly O'Brien-Fleming looks give 4.8% and cost little power.
  The always-valid test is safe but too cautious here: it finds a 10% rise 12% of the time, against 57%.

![Sample size](figures/experiment_size.png)

## 5. Why the usual offline score misleads
97% of the pipeline's top 10 are songs the listener had already played, and 99.3% of its hits are replays. Simply replaying favourites scores
0.211 against the pipeline's 0.233 on all tracks, and zero on discovery, where the pipeline scores 0.0426 (0.0388 to 0.0465).
The pipeline stays first on both scores, but the order below it changes. The project's own "A/B test" replays one recorded day against a weak rival; nobody was shown anything.

## Limits
* One service, one sample chosen by the publisher, no listener details, unknown time zone.
* "Recommended" is the dataset's flag for how a play started; which screen it came from is unknown.
* The three groups were built on days 180 to 239, inside the period of the comparison in part 3.
* Sample sizes assume every listener gains the same percentage.

## Run it
Rebuilding needs the public dataset and the saved recommendations in `../../data/coldstart` and `../../projects/coldstart`; the tests need only `results/`:

    cd coldstart
    uv run python run.py          # everything; or: run.py causal docs
    uv run python -m pytest tests -q

`sql/` holds the queries (DuckDB, 1 GB, 2 threads), `src/` the statistics, `results/` every number, `analysis.ipynb` the story. The main numbers were recomputed separately with other code.
