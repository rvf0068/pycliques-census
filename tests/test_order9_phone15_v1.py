from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path
import sys
import unittest

import networkx as nx


ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "research" / "order9_phone15_v1"


def load_script(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


discover = load_script("order9_phone15_discover_test", EXPERIMENT / "discover.py")
verify = load_script("order9_phone15_verify_test", EXPERIMENT / "verify.py")


class FreshOrderNinePhoneSearchTests(unittest.TestCase):
    def test_manifest_has_exactly_fifteen_uncompleted_sources(self) -> None:
        self.assertEqual(len(discover.SOURCES), 15)
        self.assertEqual(set(discover.SOURCES), set(verify.SOURCES))
        self.assertEqual(set(discover.PHONE_CONFIRMED), set(verify.PHONE_CONFIRMED))
        self.assertTrue(set(discover.SOURCES).isdisjoint(discover.PHONE_CONFIRMED))
        self.assertEqual(len(set(discover.SOURCES.values())), 15)
        self.assertEqual(
            discover.PHONE_CONFIRMED,
            {
                248687: ("HEher^{", 3, 4),
                250693: ("HEhutzm", 3, 4),
                255141: ("HEnfbzm", 3, 4),
            },
        )
        self.assertEqual(
            set(discover.SOURCES),
            {
                208409, 242316, 248936, 249436, 249574,
                249576, 250814, 251628, 251759, 251902,
                252075, 253650, 254369, 260040, 260910,
            },
        )
        for index, graph6 in discover.SOURCES.items():
            with self.subTest(mckay_index=index):
                graph = nx.from_graph6_bytes(graph6.encode("ascii"))
                self.assertEqual(len(graph), 9)
                self.assertTrue(nx.is_connected(graph))

    def test_independent_pared_iterate_reconstruction_matches_incidence_core(self) -> None:
        # The repository-wide historical smoke suite intentionally installs
        # the older census dependency pin. The dedicated phone-search workflow
        # installs the newer revision that provides ImplicitCliqueGraph.
        if not hasattr(discover.pc, "ImplicitCliqueGraph"):
            self.skipTest(
                "requires the dedicated phone-search pycliques revision"
            )

        # Both cases exercise the graph6-to-P1 path independently of any
        # octahedral search or historical retraction certificate.
        for index in (208409, 253650):
            with self.subTest(mckay_index=index):
                graph6 = discover.SOURCES[index]
                source = nx.from_graph6_bytes(graph6.encode("ascii"))
                source = nx.convert_node_labels_to_integers(source, ordering="sorted")

                d0, d0_folds = discover.pare_initial(source)
                v0, v0_folds = verify.pare_initial(source)
                self.assertEqual(d0_folds, v0_folds)
                self.assertEqual(set(d0), set(v0))
                self.assertEqual(
                    {frozenset(e) for e in d0.edges()},
                    {frozenset(e) for e in v0.edges()},
                )

                _, d1, d1_stats = discover.pared_clique_iterate(
                    d0, max_cliques=50000, max_edges=350000
                )
                v1, v1_stats = verify.pared_clique_iterate(
                    v0, max_cliques=50000
                )
                self.assertIsNotNone(d1)
                assert d1 is not None
                self.assertEqual(d1_stats, v1_stats)
                self.assertEqual(set(d1), set(v1))
                self.assertEqual(
                    {frozenset(e) for e in d1.edges()},
                    {frozenset(e) for e in v1.edges()},
                )

    def test_verifier_rejects_optimized_python_even_when_imported(self) -> None:
        completed = subprocess.run(
            [
                sys.executable,
                "-O",
                str(EXPERIMENT / "verify.py"),
                "--help",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("python -O", completed.stderr)

    def test_direct_witness_checker_accepts_identity_retraction_of_octahedron(self) -> None:
        matching = nx.Graph()
        matching.add_nodes_from(range(6))
        matching.add_edges_from(((0, 1), (2, 3), (4, 5)))
        octahedron = nx.complement(matching)
        pairs = ((0, 1), (2, 3), (4, 5))
        discover.verify_projection(
            octahedron,
            pairs,
            {vertex: vertex for vertex in octahedron},
        )


if __name__ == "__main__":
    unittest.main()
