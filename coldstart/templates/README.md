# What makes listeners come back to a song, and how should a new recommender be tested?

**Answer.** Songs that listeners start themselves are far more likely to be started by them again: {{causal/overlap_weights_own_choice/organic|pct1}} within 30 days, against {{causal/overlap_weights_own_choice/recommended|pct1}}
for comparable songs first played from a recommendation. Counting returns of any kind, the data **cannot tell** which is better: {{causal/effects/back30/diff|pt1}} percentage points ({{causal/effects/back30|ci:pt1}}) with the planned matching,
which missed its balance target, and {{causal/overlap_weights/diff|pt1}} ({{causal/overlap_weights|ci:pt1}}), no clear difference, with the better balanced second method.
So test a new recommender live on new songs that listeners keep: a 5% rise needs about {{experiment/sizes/28/kept/per_arm_percentage_gain/5%/cuped|,}} listeners per group for four weeks, six times what this dataset holds.

**Organic** means "not started from a personalised feed or playlist". It can include plays nobody picked one by one, such as an album running on. "Own choice" and "started by the listener" are shorthand for it here.

![Recommended against organic first plays](figures/1_recommended_against_organic.png)

Data: Yandex Yambda 50M, anonymous. {{overview/totals/listens|,}} listens, {{overview/totals/listeners|,}} listeners, 300 days. The publisher sampled the
listeners, so nothing here describes all listeners of the service. [PLAN.md](PLAN.md) was committed before outcomes were looked at.
The ColdStart project's test day had been looked at many times before: those results are post hoc.

## 1. How people listen
| | |
|---|---|
| Plays started by a recommendation | {{overview/totals/rec_share|pct0}} |
| Plays that repeat a track (after 60 days in the log) | {{overview/repeat_share/replay_share|pct0}} |
| Median session | {{overview/sessions/median_listens|.0f}} plays, {{overview/sessions/median_minutes|.0f}} minutes |
| Plays on the top 1% of tracks | {{overview/concentration/top_1pct|pct0}} |
| Tracks played only once | {{overview/concentration/played_once|pct0}} |
| Listeners still active in the last 30 days | {{overview/alive_at_end/active_last_block|pct1}} |

* **Churn cannot be measured.** The sample holds almost only listeners who were still active at the end (figure 5).
* **Left edge:** the log cannot show what was played before day 0, so first plays count only after 60 days. **Right edge:** every first play has 30 days of follow-up.
* Without any adjustment, organic finds return sooner ({{overview/return_curve/6/returned|pct1}} against {{overview/return_curve/36/returned|pct1}} in 7 days) and recommended ones
  overtake from day 14 (figure 2).

## 2. Three listener groups
| Group | Listeners | Plays they start | Active days of 60 | Plays that are first plays |
|---|---|---|---|---|
| {{segments/names/0|s}} | {{segments/size/0|pct0}} | {{segments/profile/0/organic_share|pct0}} | {{segments/profile/0/active_days|.0f}} | {{segments/profile/0/first_play_share|pct0}} |
| {{segments/names/1|s}} | {{segments/size/1|pct0}} | {{segments/profile/1/organic_share|pct0}} | {{segments/profile/1/active_days|.0f}} | {{segments/profile/1/first_play_share|pct0}} |
| {{segments/names/2|s}} | {{segments/size/2|pct0}} | {{segments/profile/2/organic_share|pct0}} | {{segments/profile/2/active_days|.0f}} | {{segments/profile/2/first_play_share|pct0}} |

They pass both tests set in the plan: agreement over resamples {{segments/chosen_ari|.2f}} (needed 0.80), and {{segments/kept_segment/value|pct0}}
({{segments/kept_segment|ci:pct0}}) stay in their group over the next 60 days (needed 60%, chance {{segments/kept_by_chance|pct0}}).
But they are **cuts through a continuum, not natural types**: data with no groups and equally persistent listeners keeps {{segments/kept_without_groups_exploratory/value|pct0}} (exploratory; a separate check got 74%), and separation is {{segments/choices/3/silhouette|.2f}} against {{segments/choices/3/silhouette_null|.2f}} for data with no
groups at all. A simple three-way rule reproduces {{segments/simple_rule_exploratory/agreement|pct0}} of the labels (exploratory). Use them to split a report, not to describe people.

## 3. Recommended against organic first plays
**Estimand:** the average difference in 30-day return (a play of at least half the track on a later day) for recommended first plays that have a comparable organic first play by the
same listener. {{causal/listeners|,}} randomly drawn listeners; {{causal/matched_recommended|,}} recommended and {{causal/matched_organic|,}} organic first plays matched on listener, 30-day block, popularity and track age.
Recommended first plays without a match are left out ({{causal/recommended_first_plays|,}} before matching), so the result describes the matched ones only.

| Outcome | Recommended | Organic | Difference, points (95% interval) |
|---|---|---|---|
| **Any return in 30 days (primary)** | {{causal/effects/back30/recommended|pct1}} | {{causal/effects/back30/organic|pct1}} | {{causal/effects/back30/diff|pt1}} ({{causal/effects/back30|ci:pt1}}) |
| Return started by the listener | {{causal/effects/back30_organic/recommended|pct1}} | {{causal/effects/back30_organic/organic|pct1}} | {{causal/effects/back30_organic/diff|pt1}} ({{causal/effects/back30_organic|ci:pt1}}) |
| Any return in 7 days | {{causal/effects/back7/recommended|pct1}} | {{causal/effects/back7/organic|pct1}} | {{causal/effects/back7/diff|pt1}} ({{causal/effects/back7|ci:pt1}}) |
| First play reached half the track | {{causal/effects/full0/recommended|pct1}} | {{causal/effects/full0/organic|pct1}} | {{causal/effects/full0/diff|pt1}} ({{causal/effects/full0|ci:pt1}}) |

Any return was the plan's **primary** outcome. Return started by the listener was a **secondary** outcome in the plan (Holm corrected with the other secondary outcomes) and stays one, although it gives the clearest result.

**Why "cannot tell" for the primary outcome**
* The planned matching missed its balance target of 0.1 standard deviations on four of 13 factors (figure 4): how often *other* people chose the track ({{causal/balance/covariate=track_organic/matched|+.2f}}), time since the session began ({{causal/balance/covariate=log_session_seconds/matched|+.2f}}),
  track length ({{causal/balance/covariate=len/matched|+.2f}}) and hour of day ({{causal/balance/covariate=hour/matched|+.2f}}).
* Overlap weights balance all 13 and give {{causal/overlap_weights/diff|pt1}} ({{causal/overlap_weights|ci:pt1}}). They also describe a different population: plays that could have gone either way, not all matched recommended plays. The gap between the two numbers mixes both reasons.
* Exploratory checks lean lower: {{causal/checks/Same listener and same day (exploratory)/diff|pt1}} within the same day, {{causal/checks/Also similar own-choice share of the track (exploratory)/diff|pt1}} for tracks that others choose about equally often.
* The answer depends on how long you wait: {{causal/effects/back7/diff|pt1}} points at 7 days, {{causal/effects/back30/diff|pt1}} at 30. See the ten-day step below.
* A hidden factor with risk ratios of only {{causal/sensitivity/e_value|.2f}} on both sides would erase the matched result (E-value; {{causal/sensitivity/e_value_interval|.2f}} for the interval).
* The negative control, other listening in the next week, should show nothing and shows {{causal/effects/other_next_listens/ratio|.3f}} times as much ({{causal/effects/other_next_listens/ratio_lo|.3f}} to {{causal/effects/other_next_listens/ratio_hi|.3f}}): some confounding remains.

**Own-choice returns** hold up better: overlap weights give {{causal/overlap_weights_own_choice/diff|pt1}} ({{causal/overlap_weights_own_choice|ci:pt1}}, exploratory), and a hidden factor would need risk ratios of
{{causal/sensitivity/e_value_own_choice_overlap|.1f}}. This is still **not proof of cause**. People search for songs they already like (intent), the log does not show it, and it may be that strong.
Most returns after a recommended first play involve no play that the listener started.

**The ten-day step (exploratory).** Recommended repeats of a track start to climb exactly 240 hours after its last play (figure 6): the next 24 hours hold {{overview/repeat_gaps_exploratory/recommended/day_10_against_day_9/value|.2f}} times as many as the 24 hours before
({{overview/repeat_gaps_exploratory/recommended/day_10_against_day_9|ci:.2f}}, {{overview/repeat_gaps_exploratory/listeners|,}} listeners with such repeats among 2,000 drawn at random). Organic repeats do not: {{overview/repeat_gaps_exploratory/organic/day_10_against_day_9/value|.2f}} ({{overview/repeat_gaps_exploratory/organic/day_10_against_day_9|ci:.2f}}).
It appears in all five 60-day periods. It is probably a rule of the service, such as not repeating a track for ten days; that cause is **inferred**, nothing documents it. It bends the curve in figure 2.

**By group** (Holm corrected, same weak balance): recommended first plays return more often among {{segments/names/2|s}} ({{causal/groups/segment 2/diff|pt1}}) and less among {{segments/names/0|s}} ({{causal/groups/segment 0/diff|pt1}}).

## 4. How to test a new recommender
* **Metric:** kept discoveries, the tracks a listener first plays during the test and plays again on a later day of it. Replaying favourites cannot raise it.
  The recommender can, by serving the same new song twice, and the ten-day step feeds it. So report beside it the version that counts only own-choice returns, which needs no more listeners: {{overview/own_choice_metric_exploratory/per_arm_percentage_gain/5%/cuped|,}} per group (exploratory).
* **Guardrails:** hours, active days, share of plays stopped before half, dislikes.
* **Size** for a 5% rise, 80% power, 28 days: {{experiment/sizes/28/kept/per_arm_percentage_gain/5%/plain|,}} per group, or {{experiment/sizes/28/kept/per_arm_percentage_gain/5%/cuped|,}} with CUPED; for a 10% rise {{experiment/sizes/28/kept/per_arm_percentage_gain/10%/cuped|,}}. The dataset has 3,406 per group and could only see a rise of {{experiment/detectable_percentage_gain/cuped|pct1}}.
  {{experiment/sizes/28/kept/per_arm/5%/cuped|,}} assumes everyone gains the same number of songs; if everyone gains the same percentage, heavy listeners gain more, the spread grows, and {{experiment/sizes/28/kept/per_arm_percentage_gain/5%/cuped|,}} are needed.
* **CUPED** removes {{experiment/cuped_interval/value|pct1}} of the variance ({{experiment/cuped_interval|ci:pct1}}).
* **A/A runs:** {{experiment/aa/cuped/value|pct1}} false alarms with listeners as the unit. Treating plays as the unit gives {{experiment/aa/short_share/plays_as_unit/value|pct0}}.
* **Peeking:** stopping at the first significant day gives {{experiment/peeking/0%/plain test, every day/declared/value|pct1}} false alarms. Weekly O'Brien-Fleming looks give {{experiment/peeking/0%/O'Brien-Fleming, every week/declared/value|pct1}} and cost little power.
  The always-valid test is safe but too cautious here: it finds a 10% rise {{experiment/peeking/10%/always-valid, every day/declared/value|pct0}} of the time, against {{experiment/peeking/10%/O'Brien-Fleming, every week/declared/value|pct0}}.

![Sample size](figures/experiment_size.png)

## 5. Why the usual offline score misleads
{{offline/models/ranker/played_before_share/value|pct0}} of the pipeline's top 10 are songs the listener had already played, and {{offline/models/ranker/hits_that_are_replays/value|pct1}} of its hits are replays. Simply replaying favourites scores
{{offline/models/own_history/ndcg_all/value|.3f}} against the pipeline's {{offline/models/ranker/ndcg_all/value|.3f}} on all tracks, and zero on discovery, where the pipeline scores {{offline/models/ranker/ndcg_discovery/value|.4f}} ({{offline/models/ranker/ndcg_discovery|ci:.4f}}).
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
