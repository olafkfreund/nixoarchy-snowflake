"""Measure the server's first bridge event with and without an early start."""

import contextlib
import io

from test_early_bridge import BridgeFixture


def main():
    fixture = BridgeFixture()
    fixture.setUpClass()
    try:
        fixture.setUp()
        fixture.configure(ready_delay=0.25, turn_delay=0.05)
        log = io.StringIO()
        with contextlib.redirect_stderr(log):
            fixture.question()
            fixture.bridge.close()
            fixture.post("events")
            fixture.until(fixture.bridge.alive)
            fixture.until(lambda: not fixture.bridge.warming)
            fixture.question()
        lines = [line for line in log.getvalue().splitlines() if line.startswith("[bridge] first event after ")]
        if (len(lines) != 2 or not lines[0].endswith("(started for this question)")
                or not lines[1].endswith("(already running)")):
            raise SystemExit("expected a cold and an early-start first-event timing")
        print(*lines, sep="\n")
    finally:
        fixture.doCleanups()
        fixture.tearDownClass()


if __name__ == "__main__":
    main()
