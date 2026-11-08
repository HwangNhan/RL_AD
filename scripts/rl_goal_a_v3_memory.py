"""Bound temporary action caching during one monotone structural audit."""


class _CurrentStateCache(dict):
    """Retain the current AD state's cached action tuple, evict older states."""

    def __setitem__(self, key, value):
        self.clear()
        super().__setitem__(key, value)


class _CurrentMembershipCache(dict):
    """Retain principal closures only for the current membership state."""

    def __init__(self):
        super().__init__()
        self.membership = None

    def __setitem__(self, key, value):
        membership = key[1]
        if self.membership is not membership and self.membership != membership:
            self.clear()
        self.membership = membership
        super().__setitem__(key, value)


def structural_closure_bounded_cache(base, *, max_effects=2_000_000):
    """Run the identical closure algorithm with no history of visited-state caches.

    Structural closure makes monotone progress and never revisits a prior state.
    Only private memoization is changed. The caller's pre-existing cache is
    restored even on a limit error; the model action registry remains intact.
    """
    from rladpath.env.goal_a_v3.reachability import structural_closure

    original = base._avail
    original_closure = base._closure
    base._avail = _CurrentStateCache()
    base._closure = _CurrentMembershipCache()
    try:
        return structural_closure(base, max_effects=max_effects)
    finally:
        base._avail = original
        base._closure = original_closure
