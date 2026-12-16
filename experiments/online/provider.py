"""One observation per request. Only the driver has access to the sensor."""


def drive(policy, sensor, probes, budget, limit=32):
    if type(budget) is not int or budget < 0:
        raise ValueError("invalid budget")
    cache, events = {}, []

    def finish(status, value):
        return dict(status=status, value=value, events=events, cost=len(cache))

    reply = None
    for _ in range(limit + 1):
        try:
            probe = policy.send(reply)
        except StopIteration as done:
            return finish(*done.value)
        except Exception as exc:
            return finish("error", "policy:" + type(exc).__name__)
        if len(events) == limit:
            return finish("error", "step_limit")
        if probe not in probes:
            return finish("error", "invalid_probe")
        hit = probe in cache
        if not hit:
            if budget == 0:
                events.append([probe, None, "blocked", budget])
                return finish("budget_exhausted", None)
            budget -= 1
            try:
                reply = sensor(probe)
            except Exception as exc:
                events.append([probe, None, "failed", budget])
                cache[probe] = None
                return finish("error", "sensor:" + type(exc).__name__)
            cache[probe] = reply
            if reply not in ("r0", "r1", "r2", "r3"):
                events.append([probe, reply, "invalid", budget])
                return finish("error", "invalid_reading")
        reply = cache[probe]
        events.append([probe, reply, "cached" if hit else "measured", budget])
    raise AssertionError("unreachable")
