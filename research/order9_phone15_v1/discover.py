"""Fresh, target-free octahedral-retraction search for the 15 phone cases.

Every run starts from the graph6 source. No historical certificate, target,
antipodal matching, or projection is read by this program.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

import networkx as nx
import pycliques as pc


SOURCES = {
    208409: r"HCZTf\}",
    242316: "HCrlvhz",
    248936: "HEhev^{",
    249436: "HEhff^{",
    249574: "HEhfvx}",
    249576: "HEhfvzu",
    250814: "HEhuvzm",
    251628: "HEhvVn{",
    251759: "HEhvtzm",
    251902: "HEhvvzm",
    252075: "HEh~dzm",
    253650: "HEjer~{",
    254369: "HEjfvx}",
    260040: "HQyvex}",
    260910: "HUZvvzu",
}

# These are the three positive phone results already reported by the user.
# They are recorded for bookkeeping and are deliberately not search inputs.
PHONE_CONFIRMED = {
    248687: ("HEher^{", 3, 4),
    250693: ("HEhutzm", 3, 4),
    255141: ("HEnfbzm", 3, 4),
}

MAX_COAFFINE_ORDER = 2048
MAX_INCIDENCE_ORDER = 1280
MAX_INCIDENCE_GROUND = 64
MAX_MATERIALIZED_EDGES = 350000


class IterateBoundReached(RuntimeError):
    pass


def edge_digest(graph: nx.Graph) -> str:
    edges = sorted((min(u, v), max(u, v)) for u, v in graph.edges())
    payload = "\n".join(f"{u},{v}" for u, v in edges).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


def pare_initial(graph: nx.Graph) -> tuple[nx.Graph, int]:
    """Completely fold the original graph, deleting one dominated vertex at a time."""
    current = graph.copy()
    folds = 0
    while True:
        closed = {v: set(current[v]) | {v} for v in current}
        victim = next(
            (
                v for v in sorted(current)
                if any(
                    v != w and closed[v] <= closed[w]
                    for w in sorted(current[v])
                )
            ),
            None,
        )
        if victim is None:
            return current, folds
        current.remove_node(victim)
        folds += 1


def pared_clique_iterate(
    graph: nx.Graph, *, max_cliques: int, max_edges: int
) -> tuple[pc.ImplicitCliqueGraph, nx.Graph | None, dict]:
    """Construct K(graph) by incidence and completely pare it without materializing raw K."""
    family = []
    for clique in nx.find_cliques(graph):
        family.append(tuple(clique))
        if len(family) > max_cliques:
            raise IterateBoundReached(
                f"maximal-clique count exceeded --max-cliques={max_cliques}"
            )
    if not family:
        raise RuntimeError("a nonempty finite graph unexpectedly had no maximal cliques")
    implicit = pc.ImplicitCliqueGraph.from_family(family)
    pared = implicit.pare()
    core = pared.core
    order = len(core)
    edges = core.number_of_edges()
    host = (
        core.to_networkx()
        if order <= MAX_COAFFINE_ORDER and edges <= max_edges
        else None
    )
    stats = {
        "raw_maximal_cliques": len(family),
        "fold_moves": len(pared.moves),
        "order": order,
        "edges": edges,
        "edge_sha256": edge_digest(host) if host is not None else None,
    }
    return core, host, stats


def ordered_host(host: nx.Graph, ordering: str) -> nx.Graph:
    vertices = list(host)
    if ordering == "label":
        vertices.sort()
    elif ordering == "degree-asc":
        vertices.sort(key=lambda v: (host.degree[v], v))
    elif ordering == "degree-desc":
        vertices.sort(key=lambda v: (-host.degree[v], v))
    else:
        raise ValueError(f"unknown vertex ordering: {ordering}")
    result = nx.Graph()
    result.add_nodes_from(vertices)
    result.add_edges_from(host.edges())
    return result


def verify_projection(
    host: nx.Graph,
    pairs: tuple[tuple[int, int], ...],
    projection: dict[int, int],
) -> None:
    """Small direct checker used before writing a discovered witness."""
    image = {v for pair in pairs for v in pair}
    if len(image) != 2 * len(pairs) or len(pairs) < 3:
        raise RuntimeError("invalid antipodal-pair cardinality")
    if set(projection) != set(host) or set(projection.values()) != image:
        raise RuntimeError("projection is not total or is not onto its target")
    if any(projection[v] != v for v in image):
        raise RuntimeError("projection does not fix the target")
    for i, (a, b) in enumerate(pairs):
        if a == b or host.has_edge(a, b):
            raise RuntimeError("an antipodal pair is not a nonedge")
        for c, d in pairs[i + 1:]:
            if not all(host.has_edge(x, y) for x in (a, b) for y in (c, d)):
                raise RuntimeError("the target is not an induced octahedron")
    if any(
        projection[u] != projection[v]
        and not host.has_edge(projection[u], projection[v])
        for u, v in host.edges()
    ):
        raise RuntimeError("projection does not preserve every host edge")


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def save_certificate(
    output: Path,
    index: int,
    graph6: str,
    level: int,
    level_stats: list[dict],
    host: nx.Graph,
    result,
    *,
    backend: str,
    ordering: str | None,
) -> Path:
    if result.retraction is None or result.antipodal_pairs is None:
        raise RuntimeError("FOUND result lacks a complete retraction witness")
    pairs = tuple(tuple(pair) for pair in result.antipodal_pairs)
    projection = dict(result.retraction)
    verify_projection(host, pairs, projection)
    digest = edge_digest(host)
    certificate = {
        "schema": 1,
        "mckay_index": index,
        "source_graph6": graph6,
        "iterate_level": level,
        "levels": level_stats,
        "host_order": len(host),
        "host_edges": host.number_of_edges(),
        "host_edge_sha256": digest,
        "target_dimension": len(pairs),
        "antipodal_pairs": [list(pair) for pair in pairs],
        "projection": [[v, projection[v]] for v in sorted(host)],
        "search_backend": backend,
        "vertex_ordering": ordering,
        "states_explored": result.states_explored,
        "arc_revisions": result.arc_revisions,
        "assignments_tried": result.assignments_tried,
    }
    path = output / "certificates" / f"mckay_{index}.json"
    write_json(path, certificate)
    return path


def log_record(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, sort_keys=True) + "\n")
        stream.flush()


def parse_indices(value: str | None) -> list[int]:
    if value is None:
        return list(SOURCES)
    indices = [int(item.strip()) for item in value.split(",") if item.strip()]
    if not indices or len(indices) != len(set(indices)):
        raise ValueError("--indices must be a nonempty comma-separated list without duplicates")
    unknown = sorted(set(indices) - set(SOURCES))
    if unknown:
        raise ValueError(f"unknown McKay indices: {unknown}")
    return indices


def main() -> None:
    if not __debug__ or sys.flags.optimize:
        raise RuntimeError("Do not run proof-critical code with python -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--indices", help="comma-separated subset; pilot: 208409,253650"
    )
    parser.add_argument("--max-depth", type=int, default=4,
                        help="search P0 through this pared iterate (default: 4)")
    parser.add_argument("--max-cliques", type=int, default=50000,
                        help="cap maximal cliques when constructing each next iterate")
    parser.add_argument("--max-edges", type=int, default=MAX_MATERIALIZED_EDGES,
                        help="avoid materializing pared hosts above this edge count")
    parser.add_argument("--max-states", type=int, default=20000)
    parser.add_argument("--time-limit", type=float, default=35.0,
                        help="seconds per coaffine attempt")
    parser.add_argument("--orderings", default="degree-asc,degree-desc",
                        help="ordered comma-separated list: degree-asc,degree-desc,label")
    parser.add_argument("--incidence-steps", type=int, default=50000)
    parser.add_argument("--incidence-time-limit", type=float, default=45.0)
    parser.add_argument("--no-incidence", action="store_true",
                        help="disable the independent adaptive incidence-walk fallback")
    parser.add_argument("--compiler", help="C++ compiler; otherwise use $CXX or g++")
    parser.add_argument("--output", type=Path, default=Path("runs/order9_phone15_fresh"))
    args = parser.parse_args()

    if args.max_depth < 0 or args.max_depth > 8:
        parser.error("--max-depth must lie between 0 and 8")
    if (
        args.max_cliques < 1
        or args.max_edges < 1
        or args.max_states < 1
        or args.time_limit <= 0
        or args.incidence_steps < 1
        or args.incidence_time_limit <= 0
    ):
        parser.error("search and construction bounds must be positive")
    orderings = [x.strip() for x in args.orderings.split(",") if x.strip()]
    if not orderings or any(x not in {"degree-asc", "degree-desc", "label"} for x in orderings):
        parser.error("--orderings accepts degree-asc, degree-desc, and label")
    if len(orderings) != len(set(orderings)):
        parser.error("--orderings must not contain duplicates")
    indices = parse_indices(args.indices)

    output = args.output
    if output.exists() and any(output.iterdir()):
        parser.error(f"{output} already contains files; choose a new --output directory")
    output.mkdir(parents=True, exist_ok=True)
    attempts_path = output / "attempts.jsonl"

    # Explicit compilation only. On Termux use CXX=clang++ (libc++).
    coaffine_exe = pc.build_coaffine_native(compiler=args.compiler)
    incidence_exe = None
    if not args.no_incidence:
        incidence_exe = pc.build_incidence_native(compiler=args.compiler)

    manifest = {
        "schema": 1,
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "python": sys.version,
        "networkx": nx.__version__,
        "pycliques": getattr(pc, "__version__", "version-not-exported"),
        "sources": {str(i): SOURCES[i] for i in indices},
        "phone_confirmed_excluded": {
            str(i): list(PHONE_CONFIRMED[i]) for i in PHONE_CONFIRMED
        },
        "parameters": {
            "max_depth": args.max_depth,
            "max_cliques": args.max_cliques,
            "max_edges": args.max_edges,
            "max_states": args.max_states,
            "time_limit": args.time_limit,
            "orderings": orderings,
            "incidence_steps": args.incidence_steps,
            "incidence_time_limit": args.incidence_time_limit,
            "incidence_enabled": not args.no_incidence,
        },
        "native_executables": {
            "coaffine": str(coaffine_exe),
            "incidence": None if incidence_exe is None else str(incidence_exe),
        },
        "interpretation": (
            "FOUND is a positive retraction certificate. EXHAUSTED is exact only "
            "for the specified iterate. LIMIT_REACHED and construction limits are "
            "inconclusive; no absence of a witness is a convergence theorem."
        ),
    }
    write_json(output / "run_manifest.json", manifest)

    statuses: dict[str, dict] = {}
    for index in indices:
        graph6 = SOURCES[index]
        source = nx.from_graph6_bytes(graph6.encode("ascii"))
        source = nx.convert_node_labels_to_integers(source, ordering="sorted")
        if len(source) != 9 or not nx.is_connected(source):
            raise RuntimeError(f"bad order-nine connected source: McKay {index}")
        host, p0_folds = pare_initial(source)
        level_stats: list[dict] = [{
            "level": 0,
            "order": len(host),
            "edges": host.number_of_edges(),
            "edge_sha256": edge_digest(host),
            "initial_fold_moves": p0_folds,
        }]
        case_uncertain = False
        found = False
        case_status = "INCOMPLETE"

        print(f"\nMcKay {index} graph6={graph6}: P0 order={len(host)}", flush=True)
        for level in range(args.max_depth + 1):
            core = None
            if level > 0:
                try:
                    core, next_host, stats = pared_clique_iterate(
                        host, max_cliques=args.max_cliques,
                        max_edges=args.max_edges,
                    )
                except IterateBoundReached as exc:
                    case_uncertain = True
                    log_record(attempts_path, {
                        "mckay_index": index, "level": level,
                        "backend": "construction", "status": "ITERATE_BUILD_LIMIT",
                        "detail": str(exc),
                    })
                    print(f"  P{level}: {exc}", flush=True)
                    break
                stats["level"] = level
                level_stats.append(stats)
                if next_host is None:
                    case_uncertain = True
                    log_record(attempts_path, {
                        "mckay_index": index, "level": level,
                        "backend": "construction", "status": "HOST_MATERIALIZATION_LIMIT",
                        "order": stats["order"], "edges": stats["edges"],
                    })
                    print(
                        f"  P{level}: order={stats['order']} edges={stats['edges']} "
                        "exceeds order/edge materialization limits",
                        flush=True,
                    )
                    # The implicit incidence worker can still try this level.
                    host = None
                else:
                    host = next_host
            if host is not None:
                level_stat = level_stats[-1]
                print(
                    f"  P{level}: order={len(host)} edges={host.number_of_edges()}",
                    flush=True,
                )
                exact_no_retraction = False
                all_limited = True
                for ordering in orderings:
                    ordered = ordered_host(host, ordering)
                    started = time.monotonic()
                    result = pc.find_octahedral_retraction_coaffine(
                        ordered, backend="native", min_dimension=3,
                        max_states=args.max_states, time_limit=args.time_limit,
                    )
                    elapsed = time.monotonic() - started
                    record = {
                        "mckay_index": index, "level": level,
                        "backend": "coaffine-native", "ordering": ordering,
                        "status": result.status.name,
                        "order": len(host), "edges": host.number_of_edges(),
                        "states_explored": result.states_explored,
                        "arc_revisions": result.arc_revisions,
                        "assignments_tried": result.assignments_tried,
                        "elapsed_seconds": round(elapsed, 3),
                    }
                    log_record(attempts_path, record)
                    print(
                        f"    coaffine/{ordering}: {result.status.name} "
                        f"states={result.states_explored} ({elapsed:.1f}s)",
                        flush=True,
                    )
                    if result.status.name == "FOUND":
                        cert = save_certificate(
                            output, index, graph6, level, level_stats, host, result,
                            backend="coaffine-native", ordering=ordering,
                        )
                        found = True
                        case_status = "FOUND_RETRACTION"
                        print(f"    CERTIFICATE {cert}", flush=True)
                        break
                    if result.status.name == "EXHAUSTED":
                        exact_no_retraction = True
                        all_limited = False
                        break
                if found:
                    break
                if not exact_no_retraction and all_limited:
                    case_uncertain = True

            # The incidence walk starts from an empty state: it is not seeded
            # with a historical target, matching, cut, or projection.
            can_try_incidence = (
                not found
                and not (host is not None and exact_no_retraction)
                and not args.no_incidence
                and core is not None
                and len(core) <= MAX_INCIDENCE_ORDER
                and core.number_of_edges() <= args.max_edges
                and len(core.base_vertices) <= MAX_INCIDENCE_GROUND
            )
            if can_try_incidence:
                started = time.monotonic()
                result = pc.find_octahedral_retraction_incidence(
                    core, backend="walk", min_dimension=3,
                    max_steps=args.incidence_steps,
                    max_states=max(args.max_states, 1000),
                    time_limit=args.incidence_time_limit,
                    seed=139,
                )
                elapsed = time.monotonic() - started
                record = {
                    "mckay_index": index, "level": level,
                    "backend": "incidence-walk", "status": result.status.name,
                    "order": len(core), "ground_order": len(core.base_vertices),
                    "states_explored": result.states_explored,
                    "uncovered": result.uncovered,
                    "elapsed_seconds": round(elapsed, 3),
                }
                log_record(attempts_path, record)
                print(
                    f"    incidence-walk: {result.status.name} "
                    f"step={result.states_explored} ({elapsed:.1f}s)",
                    flush=True,
                )
                if result.status.name == "FOUND":
                    host_for_certificate = core.to_networkx()
                    if host_for_certificate is None:
                        raise RuntimeError("could not materialize a positive incidence host")
                    if host is not None and (
                        set(host) != set(host_for_certificate)
                        or {frozenset(e) for e in host.edges()}
                        != {frozenset(e) for e in host_for_certificate.edges()}
                    ):
                        raise RuntimeError("explicit and implicit hosts disagree")
                    level_stats[-1]["edge_sha256"] = edge_digest(host_for_certificate)
                    cert = save_certificate(
                        output, index, graph6, level, level_stats,
                        host_for_certificate, result,
                        backend="incidence-walk", ordering=None,
                    )
                    found = True
                    case_status = "FOUND_RETRACTION"
                    print(f"    CERTIFICATE {cert}", flush=True)
                    break
                if result.status.name == "LIMIT_REACHED":
                    case_uncertain = True

            if host is None:
                # No explicit host was materialized. We cannot safely construct
                # the next iterate without exceeding the current device bounds.
                break

        if not found:
            case_status = (
                "INCOMPLETE" if case_uncertain
                else "NO_OCTAHEDRAL_RETRACTION_THROUGH_DEPTH"
            )
        statuses[str(index)] = {
            "status": case_status,
            "searched_through_level": len(level_stats) - 1,
            "level_statistics": level_stats,
        }
        write_json(output / "status.json", {
            "schema": 1, "cases": statuses,
        })
        print(f"McKay {index}: {case_status}", flush=True)

    print(f"\nRun records: {output}", flush=True)


if __name__ == "__main__":
    main()
