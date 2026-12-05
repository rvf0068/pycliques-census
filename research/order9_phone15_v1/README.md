# Fresh phone search: 15 connected nine-vertex graphs

This experiment is deliberately separate from the historical proof archives. Each discovery run starts with the original graph6 string and searches for an octahedral retraction without loading any old target, antipodal matching, cut, endomorphism, or projection.

## Exact scope

The 15 inputs are:

| McKay index | graph6 |
|---:|---|
| 208409 | `HCZTf\}` |
| 242316 | `HCrlvhz` |
| 248936 | `HEhev^{` |
| 249436 | `HEhff^{` |
| 249574 | `HEhfvx}` |
| 249576 | `HEhfvzu` |
| 250814 | `HEhuvzm` |
| 251628 | `HEhvVn{` |
| 251759 | `HEhvtzm` |
| 251902 | `HEhvvzm` |
| 252075 | `HEh~dzm` |
| 253650 | `HEjer~{` |
| 254369 | `HEjfvx}` |
| 260040 | `HQyvex}` |
| 260910 | `HUZvvzu` |

The following three cases have already been reproduced on the phone and are **excluded** from this batch:

| McKay index | graph6 | Independently verified phone retraction |
|---:|---|---|
| 248687 | `HEher^{` | \(K^3(G)\to O_4\) |
| 250693 | `HEhutzm` | \(K^3(G)\to O_4\) |
| 255141 | `HEnfbzm` | \(K^3(G)\to O_4\) |

Here \(P_0(G)\) is the initial completely pared graph, and each next level is formed by taking a clique graph and completely paring it. The runner's incidence paring is a valid sequence of dominated-vertex folds; the precise labeled core is recorded by its edge digest.

## What discovery does

For each graph, the runner processes \(P_0,P_1,\ldots,P_4\) in order.

1. It reconstructs the source from graph6 and pares the initial graph.
2. For each next level it enumerates maximal cliques, constructs the clique-intersection graph in incidence form, and pares it without first materializing the usually much larger raw clique graph.
3. On each materialized host it runs the target-free native coaffine search with degree-ascending and degree-descending label orders. No target dimension beyond the universal minimum \(d\ge3\), antipodal pairs, or projection is supplied.
4. When the coaffine attempt reaches its bound, the optional adaptive incidence walk may try the same host from an empty search state. It receives no historical starting matching or partial cuts.
5. A positive result is written immediately as a full retraction, including the image of every host vertex. A second, direct check is performed before the certificate is saved.

The scripts keep attempts and certificates in the selected output directory; they do not commit generated results to Git. `attempts.jsonl` records the backend, iterate, ordering, status, search counters, and elapsed time. `status.json` gives one current status for each selected source.

## Termux setup

The focused census workflow and the Termux instructions use the immutable, merged `pycliques-project` commit `102828fb85b7fe32aae420b8ccc2f330362a86ad`. This revision includes the public `ImplicitCliqueGraph` export required by the discovery runner and the reviewed libc++ portability change. The historical census bootstrap pin in `config/pycliques_commit.txt` is intentionally separate: it is part of the provenance of frozen census results and must not be changed for this experiment.

In Termux, install this exact revision:

```bash
pkg install clang python
git clone https://github.com/rvf0068/pycliques-project.git
git -C pycliques-project checkout --detach 102828fb85b7fe32aae420b8ccc2f330362a86ad
python -m pip install -e pycliques-project/packages/pycliques
```

The discovery runner explicitly builds both native workers when a run starts. Pass `--compiler clang++` on each discovery command below so that the incidence worker is compiled with Termux's Clang/libc++. The C++17 source uses standard `bitset::test` iteration when `__GLIBCXX__` is unavailable; GCC/libstdc++ retains its optimized bit-scan path. Compilation is explicit, never triggered by importing `pycliques`.

## Staged run

Start with the two pilot graphs:

```bash
python research/order9_phone15_v1/discover.py \
  --compiler clang++ \
  --indices 208409,253650 \
  --output runs/order9_phone15_pilot
python research/order9_phone15_v1/verify.py \
  --certificates runs/order9_phone15_pilot/certificates
```

The pilot uses \(P_0\) through \(P_4\), up to 20,000 coaffine states and 35 seconds per coaffine attempt, degree-ascending and degree-descending orderings, and up to 50,000 incidence-walk steps / 45 seconds per incidence attempt. It also caps a constructed clique family at 50,000 members and avoids materializing hosts above 2,048 vertices or 350,000 edges. These are device-safety bounds, not mathematical bounds.

After reviewing the pilot's memory, time, logs, and certificates, run the other 13:

```bash
python research/order9_phone15_v1/discover.py \
  --compiler clang++ \
  --indices 242316,248936,249436,249574,249576,250814,251628,251759,251902,252075,254369,260040,260910 \
  --output runs/order9_phone15_remaining
python research/order9_phone15_v1/verify.py \
  --certificates runs/order9_phone15_remaining/certificates
```

A single run over all 15 is also possible by omitting `--indices`. Use a new `--output` directory for each run; the runner refuses to overwrite an existing run.

## Independent verification

`verify.py` uses NetworkX and its own maximal-clique incidence-mask construction. It does not import `pycliques` or call either search backend. Starting from the graph6 source, it reconstructs every pared iterate up to the certified level, checks the order, edge count, and SHA-256 edge digest at every level, then checks:

- the listed target is an induced \(O_d\), \(d\ge3\);
- the projection is defined on every host vertex and maps onto exactly the target;
- every target vertex is fixed;
- every host edge maps to an edge or collapses to one vertex.

Thus a certificate verifies an ordinary graph retraction \(P_j(G)\to O_d\), not merely an induced octahedron or a partial map.

## Status semantics

- `FOUND_RETRACTION`: a complete positive witness was saved. The independent verifier must pass before using it as a mathematical result.
- `EXHAUSTED` in an attempt log: the coaffine CSP completely exhausted the search for an octahedral retraction on that **one specified iterate**.
- `LIMIT_REACHED`: a state or time budget ended the search; it says nothing about nonexistence.
- `ITERATE_BUILD_LIMIT` or `HOST_MATERIALIZATION_LIMIT`: the device/construction cap prevented the requested iterate from being fully searched.
- `NO_OCTAHEDRAL_RETRACTION_THROUGH_DEPTH`: all searched levels \(P_0,\ldots,P_4\) were exactly exhausted.
- `INCOMPLETE`: at least one required level or search was bounded or could not be constructed.

Neither `LIMIT_REACHED`, an unfinished walk, nor failure to find a witness proves convergence. Even complete absence of octahedral retractions through \(P_4\) does not rule out a non-octahedral divergence certificate or a retraction at a later iterate.
