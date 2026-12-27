# The morning job

`python -m pipeline.morning` makes the photo of last night and puts it on the branch `last-night`. NASA has
the pictures at about 05:20 in India, and the photo should be there before 07:00. So the job has to start
in time, every day, without a server that somebody pays for.

## GitHub's own timer does not do that

A job can be planned with `schedule`, but GitHub only promises to start it at some later time.

- On 27 December 2026 this job had seven starts planned between 05:43 and 09:13 in India. At 11:00 none
  of them had come.
- Another job of mine is planned every four hours. On 25 and 26 December, 6 of 11 starts came, each of
  them two to four hours late or more.
- Others see the same: [nearly 17 hours late](https://github.com/orgs/community/discussions/215300), and
  [half of 392 jobs more than eight hours late](https://dev.to/nsakenov/how-late-do-github-actions-cron-jobs-run-320c).

## A clock made of waiting rooms

GitHub can hold back a job for a fixed number of minutes: the job names an environment that has a wait
timer. That works in every public repository, and the waiting uses no machine.

`.github/workflows/alarm.yml` has seven such rooms, from 8 hours to 5 minutes. It looks at the time, waits
in the largest room that fits, starts itself again, and so gets nearer to 05:20. There it starts the
morning job, which looks every four minutes until the photo is there or it is 07:15. Then the clock goes
on to 09:13, for days on which NASA is late, and to the next morning. That takes about 18 short runs a day.

- **Only one clock runs.** A new one looks for an older one first, and stops when it finds one.
- **It starts again when it has stopped.** Every morning job winds it up. The late timer of GitHub is good
  enough for that: it starts the morning job at some time of the night.
- **It cannot race.** When a room lets it through too early, it stops. Without that, a missing wait timer
  would make it start itself every few seconds.

The rooms are settings of the repository, so a copy needs them once:

```bash
python -m pipeline.alarm rooms
```

`tests/test_alarm.py` plays 60 days of this with a timer that comes up to 17 hours late or not at all. The
first ring was never later than 05:27. When one run in fifty dies, the clock still rang in time on 57 of 60
mornings on average, and it always came back by itself.
