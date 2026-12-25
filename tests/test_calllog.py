from sdlc.calllog import CallLog


def test_summary_counts_runs_lanes_and_cost():
    log = CallLog(":memory:")
    a = log.start_run("one")
    log.record(a, stage="plan", kind="chat", model="frontier", ok=True, cost_usd=0.01)
    log.finish_run(a, "passed", "local")
    b = log.start_run("two")
    log.record(b, stage="plan", kind="chat", model="frontier", ok=True, cost_usd=0.02)
    log.finish_run(b, "passed", "frontier")
    c = log.start_run("three")
    log.finish_run(c, "failed", None)

    s = log.summary()
    assert (s.runs, s.passed, s.handled_locally) == (3, 2, 1)
    assert round(s.total_cost_usd, 4) == 0.03
