"""NetworkX-only verification of fresh order-nine phone certificates.

No pycliques search routine, archived witness, target list, or solver output
is trusted. The pared clique cores are reconstructed from graph6 using
maximal-clique incidence masks, then each complete projection is checked.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import networkx as nx


if not __debug__:
    raise RuntimeError(
        "Proof-critical certificate verification must not run with python -O"
    )


SOURCES = {
    208409: r"HCZTf\}",
    242316: "HCrlvhz",
    248687: "HEher^{",
    248936: "HEhev^{",
    249436: "HEhff^{",
    249574: "HEhfvx}",
    250693: "HEhutzm",
    250814: "HEhuvzm",
    251759: "HEhvtzm",
    251902: "HEhvvzm",
    252075: "HEh~dzm",
    253650: "HEjer~{",
    254369: "HEjfvx}",
    255141: "HEnfbzm",
    260910: "HUZvvzu",
}

# These three graphs have already been reproduced on the phone.
# They are excluded from this fresh-discovery batch.
PHONE_CONFIRMED = {
    249576: ("HEhfvzu", 4, 17),
    251628: ("HEhvVn{", 4, 20),
    260040: ("HQyvex}", 4, 22),
}

def bits(mask: int):
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


def edge_digest(graph: nx.Graph) -> str:
    edges = sorted((min(u, v), max(u, v)) for u, v in graph.edges())
    payload = "\n".join(f"{u},{v}" for u, v in edges).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


def pare_initial(graph: nx.Graph) -> tuple[nx.Graph, int]:
    """Reconstruct the original graph's deterministic one-vertex fold sequence."""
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
    graph: nx.Graph, *, max_cliques: int
) -> tuple[nx.Graph, dict]:
    """Independent incidence-mask reconstruction of the pared intersection graph."""
    base_position: dict[object, int] = {}
    clique_masks: list[int] = []
    for clique in nx.find_cliques(graph):
        mask = 0
        for vertex in clique:
            position = base_position.setdefault(vertex, len(base_position))
            mask |= 1 << position
        clique_masks.append(mask)
        if len(clique_masks) > max_cliques:
            raise RuntimeError(
                f"certificate exceeds its declared maximal-clique bound {max_cliques}"
            )
    if not clique_masks:
        raise RuntimeError("no maximal cliques reconstructed")

    incidence = [0] * len(base_position)
    for clique_id, mask in enumerate(clique_masks):
        for vertex in bits(mask):
            incidence[vertex] |= 1 << clique_id

    active = (1 << len(clique_masks)) - 1
    folds = 0

    def closed_neighborhood(vertex: int, current: int) -> int:
        neighborhood = 0
        for base_vertex in bits(clique_masks[vertex]):
            neighborhood |= incidence[base_vertex]
        return neighborhood & current

    while True:
        before = active
        for vertex in bits(before):
            vertex_bit = 1 << vertex
            if not active & vertex_bit:
                continue
            disjoint = active & ~closed_neighborhood(vertex, active)
            forbidden = 0
            for row in incidence:
                if row & disjoint:
                    forbidden |= row
            removed = active & ~forbidden & ~vertex_bit
            active &= ~removed
            folds += removed.bit_count()
        if active == before:
            break

    host = nx.Graph()
    active_vertices = list(bits(active))
    host.add_nodes_from(active_vertices)
    for vertex in active_vertices:
        higher = closed_neighborhood(vertex, active) >> (vertex + 1)
        for offset in bits(higher):
            host.add_edge(vertex, vertex + 1 + offset)

    stats = {
        "raw_maximal_cliques": len(clique_masks),
        "fold_moves": folds,
        "order": len(host),
        "edges": host.number_of_edges(),
        "edge_sha256": edge_digest(host),
    }
    return host, stats


def reconstruct_levels(
    graph6: str, target_level: int, *, max_cliques: int
) -> tuple[list[nx.Graph], list[dict]]:
    graph = nx.from_graph6_bytes(graph6.encode("ascii"))
    graph = nx.convert_node_labels_to_integers(graph, ordering="sorted")
    if len(graph) != 9 or not nx.is_connected(graph):
        raise AssertionError("source is not a connected nine-vertex graph")
    host, initial_folds = pare_initial(graph)
    levels = [host]
    stats = [{
        "level": 0,
        "order": len(host),
        "edges": host.number_of_edges(),
        "edge_sha256": edge_digest(host),
        "initial_fold_moves": initial_folds,
    }]
    for level in range(1, target_level + 1):
        host, record = pared_clique_iterate(
            host, max_cliques=max_cliques
        )
        record["level"] = level
        levels.append(host)
        stats.append(record)
    return levels, stats


def verify_one(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data.get("schema") == 1
    index = data["mckay_index"]
    assert index in SOURCES and index not in PHONE_CONFIRMED
    assert data["source_graph6"] == SOURCES[index]
    level = data["iterate_level"]
    assert type(level) is int and level >= 0
    assert len(data["levels"]) == level + 1

    # The discovery cap is metadata only. It bounds this independent rebuild;
    # it is not used as evidence that any search space was exhausted.
    manifest_path = path.parents[1] / "run_manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        max_cliques = int(manifest["parameters"]["max_cliques"])
    else:
        max_cliques = 1_000_000
    levels, reconstructed_stats = reconstruct_levels(
        data["source_graph6"], level, max_cliques=max_cliques
    )
    for expected, actual in zip(data["levels"], reconstructed_stats, strict=True):
        for key in actual:
            assert expected[key] == actual[key], (
                index, expected["level"], key, expected[key], actual[key]
            )

    host = levels[level]
    assert len(host) == data["host_order"]
    assert host.number_of_edges() == data["host_edges"]
    assert edge_digest(host) == data["host_edge_sha256"]

    pairs = [tuple(pair) for pair in data["antipodal_pairs"]]
    dimension = data["target_dimension"]
    assert dimension >= 3 and len(pairs) == dimension
    image = {vertex for pair in pairs for vertex in pair}
    assert len(image) == 2 * dimension
    assert image <= set(host)
    matching = {frozenset(pair) for pair in pairs}
    assert len(matching) == dimension
    missing_edges = {
        frozenset(edge)
        for edge in nx.complement(host.subgraph(image)).edges()
    }
    assert missing_edges == matching, "target is not an induced O_d"

    projection_rows = data["projection"]
    projection = dict(projection_rows)
    assert len(projection) == len(projection_rows)
    assert set(projection) == set(host)
    assert set(projection.values()) == image
    assert all(projection[vertex] == vertex for vertex in image)
    assert all(
        projection[u] == projection[v]
        or host.has_edge(projection[u], projection[v])
        for u, v in host.edges()
    ), "full projection fails to preserve a host edge"

    assert data["search_backend"] in {"coaffine-native", "incidence-walk"}
    if data["search_backend"] == "coaffine-native":
        assert data["vertex_ordering"] in {"degree-asc", "degree-desc", "label"}
    else:
        assert data["vertex_ordering"] is None
    print(
        f"PASS McKay={index} P{level} order={len(host)} "
        f"edges={host.number_of_edges()} retraction=O{dimension} "
        f"projection={len(projection)} backend={data['search_backend']}",
        flush=True,
    )


def main() -> None:
    if not __debug__ or sys.flags.optimize:
        raise RuntimeError("Do not run proof-critical code with python -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--certificates", type=Path,
        default=Path("runs/order9_phone15_fresh/certificates"),
    )
    args = parser.parse_args()
    paths = sorted(args.certificates.glob("mckay_*.json"))
    if not paths:
        raise SystemExit(f"No certificates found in {args.certificates}")
    seen = set()
    for path in paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        index = data.get("mckay_index")
        assert index not in seen, f"duplicate McKay index {index}"
        seen.add(index)
        assert path.name == f"mckay_{index}.json"
        verify_one(path)
    print(f"PASS independent verification of {len(paths)} fresh certificates")


if __name__ == "__main__":
    main()
