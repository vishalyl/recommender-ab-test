# Plan, written before any outcome was looked at

**Decision.** A music service wants to replace its recommender. What should it optimise, for whom, and how
should the replacement be tested?

**Question.** What makes listeners come back to a song, and how should a new recommender be tested?

## What was already known when this was written
* The ColdStart project's published results (README, `reports/runs/*.json`): this is a **post-hoc** analysis of
  a test day that has been looked at many times.
* A structural profile of the file: row counts by event type, missing values, date range, share of organic
  events per event type and month, listens per listener, first and last day per listener, gaps between plays.
  From it: 9,238 listeners have a listen, 9,172 of them are active in the last full 30-day block, and the 1st
  percentile of the last active day is day 287 of 300. **Listeners were in effect selected for being alive
  at the end.** Listener churn therefore cannot be measured, whatever the method. No return rate, by any
  group, had been computed.

## Definitions
* Listen: `event_type = 'listen'`. Full listen: at least 50% played (the dataset's "Listen+").
* Recommended: `is_organic = 0` (dataset card: 0 algorithmic, 1 organic). It describes how that play started.
* First play: the first listen of a track by a listener in the log. The log starts at day 0, so first plays count
  only when the listener has been in the log for at least 60 days. A longer washout is a check.
* **Return (primary outcome):** a full listen of the same track on a *later day*, within 30 days of the first
  play. "Later day" excludes loops and double logging. Days are blocks of 86,400 seconds from the log's
  start; clock time zone is unknown.
* Session: a run of listens with no gap over 30 minutes between timestamps.

## 1. Product analytics (descriptive, all listeners)
Activity, sessions, song-level return curve by days since first play, entry cohorts (shown mainly to expose
the selection), repeat share, concentration (top 1% of tracks, Gini), organic share. No population claims.

## 2. Segments
Features from days 180-239: active days, minutes per active day, organic share, share of listens that are first
plays, share under 50% played, share of listens on own top 10 tracks. k-means, k from 3 to 6, choosing the
k with the highest bootstrap agreement (adjusted Rand index); ties go to the smaller k. Stability test: the same features in days
240-299, assigned with the old centres: share that keeps its segment, against chance. Useful only if ARI over
resamples >= 0.8 **and** at least 60% keep their segment. Also compared with a structureless null.

## 3. Observational question
* Population: first plays in days 60-269 by a fixed random sample of listeners, at least 60 days after the
  listener's first event, with 30 days of follow-up, no like or dislike of that track beforehand.
* Treatment: first play recommended (1) against organic (0).
* **Primary estimand:** average difference in 30-day return probability for recommended first plays that have a
  comparable organic first play by the same listener (ATT in the matched population).
* **Primary estimator:** exact matching on listener x 30-day block x popularity band x track-age band; interval
  from resampling listeners, checked with two-way (listener and track) clustering.
* Second estimator: overlap weights from a propensity model fitted across listeners' folds. Balance: standardised
  differences, target below 0.1.
* Secondary outcomes (Holm): organic-only return (the listener chose it), any return within 7 days, first play was
  full, number of return days. Negative control: the listener's *other* listening in the next 7 days, which one play
  should hardly change.
* Hidden confounding: E-value, robustness value, and benchmarks from observed confounders. The obvious
  hidden confounder is **intent**: people search for songs they already like.
* Heterogeneity by segment and popularity band: secondary, Holm corrected.
* Expected direction: recommended lower. If the sign survives but an ordinary confounder could explain it, the
  answer is "cannot tell" and the recommendation is a randomised test.

## 4. Experiment design
* Unit: listener. **Primary metric: kept discoveries per listener** = tracks first played during the test that got
  a full listen on a later day of the test. Reason: it cannot be raised by replaying favourites.
* Guardrails: listening hours, active days, share of listens under 50%, dislikes per listener.
* Sample size at 80% power, 5% two-sided, for 7, 14 and 28 days and lifts of 2, 5, 10%, from real variance.
* CUPED with the same length before the test. A/A: at least 2,000 random splits; false positive rate with
  interval; also the wrong-unit test (plays as the unit) on the share under 50%.
* Peeking: daily looks for 28 days with a plain test, against weekly O'Brien-Fleming spending and an always-valid
  test. Report false positives and the power each costs.

## 5. The offline metric
Rebuild from saved top lists: share of top 10 already played, hits split into replays and discoveries, and how methods
rank under both views, with paired intervals over listeners. The project's A/B test is a **replay simulation** of a
recorded day, not an experiment.

## What would change the recommendation
* Matched difference near zero or positive: optimise first plays from recommendations as they are.
* Clearly lower and robust: measure recommendations by returns, not by plays.
* CUPED saves under 10%: do not bother with it. Sample needed for a 5% lift above what one month allows:
  choose a more sensitive metric.
* Same ranking of methods under both offline views: the all-tracks metric is good enough.

Anything added later is labelled exploratory.
