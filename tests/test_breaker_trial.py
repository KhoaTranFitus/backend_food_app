"""Offline comparison only. Never called from request handlers."""

from threading import Lock


class TrialBreaker:
    def __init__(self):
        self.lock = Lock()
        self.failures = 0
        self.probe = False
        self.until = 0

    def admit(self, now):
        with self.lock:
            if self.failures < 3:
                return True
            if self.probe or now < self.until:
                return False
            self.probe = True
            return True

    def finish(self, now, success):
        with self.lock:
            self.probe = False
            self.failures = 0 if success else self.failures + 1
            if self.failures >= 3:
                self.until = now + 30


def test_trial_breaker_tradeoff():
    from concurrent.futures import ThreadPoolExecutor

    breaker = TrialBreaker()
    attempts = 0
    for t in range(10):
        if breaker.admit(t):
            attempts += 1
            breaker.finish(t, False)
    assert attempts == 3
    # Service recovers at t=10. A healthy call would still be blocked for 22 seconds.
    assert not breaker.admit(10)
    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(breaker.admit, [32] * 8)) == 1
    breaker.finish(32, False)
    assert not breaker.admit(61)
    assert breaker.admit(62)
    breaker.finish(62, True)
    assert breaker.admit(63)
