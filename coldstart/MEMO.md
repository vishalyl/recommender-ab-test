# Memo: how to judge the new recommender

**Recommendation.** Do not choose the new recommender on its offline score. Test it live for four weeks, and judge it by the new songs
that listeners come back to.

**What we found**
* Songs people start themselves stick. 13.9% of them were started again by the listener within 30 days, against 4.4% of comparable songs
  that a recommendation started.
* If we also count the times the recommender plays the song again, the difference is small, and this data cannot say which is better.
* The usual offline score mostly rewards replaying favourites: 97% of our system's top 10 are songs the listener already knew.
* A live test needs about 21,761 listeners in each group to see a 5% improvement.
* Checking results daily and stopping at the first good day would raise false alarms from 5% to 17%. Look once a week, with stricter limits.

**Risks**
* People look for songs they already like. That alone could explain why their own picks stick, so we do not claim that recommendations cause fewer returns.
* The data is a sample chosen by the publisher and contains almost nobody who left. It says nothing about keeping customers.
* The recommender could raise the metric by playing the same new song twice. Its repeats already jump ten days after a play, probably a rule of the service (our inference). Track returns that listeners start themselves as well.

**Next step.** Confirm that 21,761 listeners per group are available. If not, accept that only larger improvements will be visible:
with 5,723 per group, 10%.
