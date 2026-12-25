"""Build order: bottom to top, a handful of bricks at a time (LEGO_RULES.md section 8)."""
from .stability import Graph


def order(model, ids, per_step=12):
    """List of {"layer", "bricks", "note"}. Every brick (after the first layer) grips something already
    placed. Bricks with nothing beneath them wait for the brick they hang from, then clip on from below."""
    bricks = dict(enumerate(model.bricks))
    g = Graph(bricks, ids)
    placed, waiting, out = set(), set(), []

    def emit(batch, note=""):
        batch = sorted(batch, key=lambda i: (bricks[i].z, bricks[i].y, bricks[i].x))
        for s in range(0, len(batch), per_step):
            part = batch[s:s + per_step]
            out.append({"layer": max(bricks[i].z for i in part), "bricks": part, "note": note})

    for z in range(ids.shape[2]):
        layer = [i for i, b in bricks.items() if b.z == z]
        ready = [i for i in layer if z == 0 or any(j in placed for j in g.adj[i] if bricks[j].z < z)]
        waiting |= set(layer) - set(ready)
        placed |= set(ready)
        emit(ready)
        # Release anything that can now hang from this layer, working downwards.
        front, late = set(ready), []
        while front:
            nxt = {j for i in front for j in g.adj[i] if j in waiting}
            waiting -= nxt
            placed |= nxt
            late.extend(nxt)
            front = nxt
        if late:
            groups, left = [], set(late)
            while left:
                stack = [left.pop()]
                comp = list(stack)
                while stack:
                    for j in g.adj[stack.pop()]:
                        if j in left:
                            left.remove(j)
                            comp.append(j)
                            stack.append(j)
                groups.append(comp)
            simple = [c[0] for c in groups if len(c) == 1]
            if simple:
                emit(simple, "Clip these on from underneath.")
            for c in groups:
                if len(c) > 1:
                    emit(c, "Build this piece on its own, then join it to the model from underneath.")
    if waiting:
        emit(waiting, "These bricks have nothing to grip. Glue them or leave them out.")
    return out
