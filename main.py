"""Set Cover Blitz: exact minimum set cover, least CPU.

Reads a batch of set-cover instances from <input>/<id>.in (the only
file in <input>) and writes one line per instance -- the exact
minimum number of subsets covering the universe, or -1 when some
element is in no subset -- to <output>/<id>.out, where <input> and
<output> are MAKEFUN_INPUT_DIR / MAKEFUN_OUTPUT_DIR when the harness
sets them and /input / /output otherwise.  Standard input is empty
and standard output is not read, so this program does file I/O only;
it fails loudly (exit 2) when no batch file is mounted instead of
blocking on stdin.  Python 3.13, standard library only.

Method.  Subsets are bitmasks over at most 40 elements.  Duplicates
collapse, empty subsets drop out, a subset contained in another
is discarded (some minimum cover avoids it), and a subset that is
the whole universe answers 1 immediately.  Elements are
renumbered by increasing frequency, so the least significant
uncovered bit is always a rarest uncovered element -- the branching
element.  A lower bound is the larger of the number of largest
subsets whose sizes add up to the universe and a greedy packing
(elements no two of which share a subset, found by repeatedly
deleting a conflict neighbourhood).  An upper bound comes from
rarity-weighted greedy covers (element weight 1/frequency, scores
maintained incrementally as elements are covered), run once plain
and twice with deterministically perturbed weights, then improved
by a width-30 beam search for a cover one smaller than the best
known, repeated while it succeeds.

The exact search is iterative deepening on the cover size k from
the lower bound up.  A node is the uncovered mask R with k subsets
left; it branches on the subsets covering the rarest uncovered
element.  The pruning bound is the sum of the k largest gains
(|subset and R|) over all subsets: below |R| no k subsets cover R.
All gains at once are one big-integer sum: each subset owns a byte
field, an element contributes 1 to the fields of the subsets
holding it, and chunk tables over 8 elements at a time turn the
mask R into the packed gains in five lookups; counting gains by
value from the top gives both the bound and, from the sum of the
k-1 largest gains, the least gain a branching subset may have.
Failed masks are memoised with the largest k that failed.  The
output file is written mode 0644; /output itself is never
chmod'ed.  Parsing uses the standard library's C JSON scanner
after swapping the two separator bytes for commas, with a plain
split fallback.
"""

import gc
import os
import sys

BIT = [1 << i for i in range(64)]
IDX = {1 << i: i for i in range(64)}

# Deterministic perturbation factors for the greedy restarts.
FACTORS = []
_state = 20261224
for _t in range(4):
    _row = []
    for _e in range(40):
        _state = (_state * 1103515245 + 12345) & 0x7FFFFFFF
        _row.append(0.7 + 0.6 * ((_state >> 8) % 1000) / 1000.0)
    FACTORS.append(_row)


def _parse(data):
    """Whole input file as bytes -> flat list of ints."""
    try:
        from _json import make_scanner

        class _Ctx:
            pass

        ctx = _Ctx()
        ctx.object_hook = None
        ctx.object_pairs_hook = None
        ctx.parse_int = int
        ctx.parse_float = float
        ctx.parse_constant = float
        ctx.strict = True
        ctx.memo = {}
        text = data.rstrip().replace(b"\n", b",").replace(b" ", b",")
        return make_scanner(ctx)("[" + text.decode() + "]", 0)[0]
    except Exception:
        return list(map(int, data.split()))


def _solve_one(U, sets0):
    """Exact minimum cover size of one instance, or -1."""
    if U == 0:
        return 0
    full = (1 << U) - 1
    union = 0
    for s in sets0:
        union |= s
    if union != full:
        return -1
    sets = list({s for s in sets0 if s})
    sets.sort(key=int.bit_count, reverse=True)
    if sets[0] == full:
        # One subset is the whole universe: no renumbering, bounds,
        # greedy or search can beat (or need to confirm) answer 1.
        return 1
    if sets[0].bit_count() != sets[-1].bit_count():
        kept = []
        for s in sets:
            for t in kept:
                if s | t == t:
                    break
            else:
                kept.append(s)
        sets = kept
    maxsize = sets[0].bit_count()
    # Renumber elements by increasing frequency.
    freq = [0] * U
    for s in sets:
        m = s
        while m:
            l = m & -m
            freq[IDX[l]] += 1
            m ^= l
    order = sorted(range(U), key=freq.__getitem__)
    pos = [0] * U
    for i, e in enumerate(order):
        pos[e] = i
    renamed = []
    for s in sets:
        x = 0
        m = s
        while m:
            l = m & -m
            x |= BIT[pos[IDX[l]]]
            m ^= l
        renamed.append(x)
    sets = renamed
    # Structures in one pass over the subsets.
    set_elems = []
    # elem_sets[e] (subsets holding e) is the only element->subsets
    # index: greedy score updates, beam and DFS branching all use it.
    elem_sets = [[] for _ in range(U)]
    conflict = [0] * U
    pattern = [0] * U
    rfreq = [0] * U
    for i, s in enumerate(sets):
        els = []
        field = 1 << (8 * i)
        m = s
        while m:
            l = m & -m
            e = IDX[l]
            m ^= l
            els.append(e)
            elem_sets[e].append(i)
            conflict[e] |= s
            pattern[e] |= field
            rfreq[e] += 1
        set_elems.append(els)
    # Lower bound: largest sizes, and greedy packing.
    tot = 0
    lb = 0
    for sz in sorted((len(els) for els in set_elems), reverse=True):
        tot += sz
        lb += 1
        if tot >= U:
            break
    tmp = full
    pack = 0
    while tmp:
        e = IDX[tmp & -tmp]
        pack += 1
        tmp &= ~conflict[e]
    if pack > lb:
        lb = pack
    # Upper bound: rarity-weighted greedy, plain then perturbed.
    base_w = [1.0 / rfreq[e] for e in range(U)]
    ub = U + 1
    for t in range(3):
        if t == 0:
            w = base_w
        else:
            f = FACTORS[t - 1]
            w = [base_w[e] * f[e] for e in range(U)]
        scores = [sum(map(w.__getitem__, els)) for els in set_elems]
        covered = [False] * U
        left = U
        c = 0
        while left:
            bi = scores.index(max(scores))
            c += 1
            scores[bi] = -1e100
            for e in set_elems[bi]:
                if not covered[e]:
                    covered[e] = True
                    left -= 1
                    we = w[e]
                    for i in elem_sets[e]:
                        scores[i] -= we
        if c < ub:
            ub = c
            if ub <= lb:
                break
    if lb >= ub:
        return ub
    # Chunk tables: mask chunk -> packed per-subset gain fields.
    # Only chunks that can hold an element are built, and the last
    # chunk only as wide as its remaining elements: bits at or above
    # U are never set in R, so those chunk indices are always 0 and
    # a one-entry zero table serves for every chunk past the end.
    # (U <= 40, so at most five chunks.)  For U < 40 this skips
    # building up to four 256-entry tables of big integers that the
    # search could only ever index at 0.
    tables = []
    for c in range((U + 7) // 8):
        tab = [0]
        for b in range(min(8, U - 8 * c)):
            p = pattern[8 * c + b]
            tab = tab + [x + p for x in tab]
        tables.append(tab)
    tables.extend([[0]] * (5 - len(tables)))
    t0, t1, t2, t3, t4 = tables
    nsets = len(sets)
    # Beam search for a cover one smaller than the best known.
    while ub > lb:
        k = ub - 1
        states = [(U, full)]
        found = False
        for d in range(k):
            cand = []
            seen = set()
            rem = k - d
            for pc, R in states:
                e = IDX[R & -R]
                need = pc - (rem - 1) * maxsize
                for i in elem_sets[e]:
                    g = sets[i] & R
                    gc = g.bit_count()
                    if gc < need:
                        continue
                    NR = R & ~g
                    if not NR:
                        found = True
                        break
                    if NR not in seen:
                        seen.add(NR)
                        cand.append((pc - gc, NR))
                if found:
                    break
            if found or not cand:
                break
            cand.sort()
            states = cand[:30]
        if found:
            ub -= 1
        else:
            break
    if lb >= ub:
        return ub
    failed = {}

    def dfs(R, k, pc):
        if not R:
            return True
        if pc > k * maxsize or k == 0:
            return False
        fk = failed.get(R, -1)
        if k <= fk:
            return False
        gi = (t0[R & 255] + t1[(R >> 8) & 255] + t2[(R >> 16) & 255]
              + t3[(R >> 24) & 255] + t4[R >> 32])
        gains = gi.to_bytes(nsets, "little")
        # Sum of the k largest gains must reach pc; the sum of the
        # k-1 largest bounds the gain a branching subset needs.
        slack = k * maxsize - pc
        rem = k
        deficit = 0
        # No gain exceeds pc (the uncovered count), so counting
        # gains by value can start at pc instead of maxsize when
        # pc is smaller -- near the leaves that skips most of the
        # empty count() scans.  The skipped values have count 0,
        # so the deficit arithmetic below is unchanged.
        v = maxsize if maxsize < pc else pc
        sum_top = 0
        rem2 = k - 1
        while rem:
            c = gains.count(v)
            if c:
                take = c if c < rem else rem
                deficit += take * (maxsize - v)
                if deficit > slack:
                    if k > fk:
                        failed[R] = k
                    return False
                if rem2:
                    take2 = c if c < rem2 else rem2
                    sum_top += take2 * v
                    rem2 -= take2
                rem -= take
            v -= 1
            if v < 0:
                if k > fk:
                    failed[R] = k
                return False
        need = pc - sum_top
        e = IDX[R & -R]
        cands = []
        for i in elem_sets[e]:
            gc = gains[i]
            if gc >= need:
                cands.append((gc, sets[i] & R))
        cands.sort(reverse=True)
        for gc, g in cands:
            if dfs(R & ~g, k - 1, pc - gc):
                return True
        if k > fk:
            failed[R] = k
        return False

    for k in range(lb, ub):
        if dfs(full, k, U):
            return k
    return ub


def solve(data):
    """data: the whole input file as bytes.  Returns answer text."""
    if not data.strip():
        return ""
    nums = _parse(data)
    t = nums[0]
    i = 1
    out = []
    for _ in range(t):
        U = nums[i]
        M = nums[i + 1]
        i += 2
        sets = []
        for _ in range(M):
            k = nums[i]
            i += 1
            s = 0
            for _ in range(k):
                s |= BIT[nums[i]]
                i += 1
            sets.append(s)
        out.append(str(_solve_one(U, sets)))
    return "\n".join(out) + "\n"


def main(argv=None):
    gc.disable()
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    if os.path.isfile(in_dir):
        in_path = in_dir
    else:
        try:
            names = os.listdir(in_dir)
        except OSError:
            names = []
        picked = None
        for name in names:
            if name.endswith(".in"):
                picked = name
                break
        if picked is None and len(names) == 1:
            picked = names[0]
        if picked is None:
            sys.stderr.write("set-cover-blitz: no batch file in %s\n" % in_dir)
            return 2
        in_path = os.path.join(in_dir, picked)
    with open(in_path, "rb") as fh:
        data = fh.read()
    out_text = solve(data)
    base = os.path.basename(in_path)
    if base.endswith(".in"):
        base = base[:-3]
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError:
        pass
    out_path = os.path.join(out_dir, base + ".out")
    with open(out_path, "wb") as fh:
        fh.write(out_text.encode("ascii"))
    try:
        os.chmod(out_path, 0o644)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
