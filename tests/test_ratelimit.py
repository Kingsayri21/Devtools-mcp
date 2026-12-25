from devtools_mcp.security.ratelimit import TokenBucketLimiter


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_burst_then_block_then_refill():
    clock = Clock()
    lim = TokenBucketLimiter(rate_per_second=1, burst=3, clock=clock)
    assert all(lim.check("a").allowed for _ in range(3))
    blocked = lim.check("a")
    assert not blocked.allowed and blocked.retry_after > 0
    clock.t += 2
    assert lim.check("a").allowed


def test_keys_are_independent_and_bounded():
    lim = TokenBucketLimiter(rate_per_second=1, burst=1, max_keys=2, clock=Clock())
    assert lim.check("a").allowed and lim.check("b").allowed and lim.check("c").allowed
    assert not lim.check("c").allowed
    assert len(lim._buckets) <= 2
