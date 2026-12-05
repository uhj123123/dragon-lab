# Completion signals

A long job should not be watched. It should finish itself and leave a note.

The pattern is deliberately boring:

1. The job (or a wrapper around it) writes `started.txt`, then runs.
2. On success it writes `DONE.txt` and, if there is an artifact, puts that artifact where the next tool already looks.
3. On failure it writes `FAILED.txt` with the exit code and the last lines of the log.
4. A **one-shot** checker runs on a schedule. It looks at those two files first — existence and mtime, nothing more expensive. If they have not changed since last time, it prints nothing and exits. If they have, it prints one line.

That is the whole contract. No resident poller, no streaming a log over a shipboard link, no "just check the GPU once more." The expensive work already happened inside the job.

`run_job.py` is a generic wrapper. The Flux LoRA trainer in `patches/ai-toolkit-lowvram/run_train.ps1` is the same idea on Windows, including an optional copy of the finished adapter into a ComfyUI `loras` folder.

`check_once.py` is the scheduled half. Point it at the job directory:

```bash
# cron, every hour — or whenever the orchestrator wakes
JOB_DIR=/path/to/job python3 /path/to/check_once.py
```

If the job is still running, or finished yesterday and has not been cleaned up, the second and later checks stay silent. That is also how scheduled cloud checks stay cheap: they do not open the log, they do not call a model, and they do not spend a turn telling you that nothing happened.
