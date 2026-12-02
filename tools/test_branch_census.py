"""Tests for branch_census.py, on the fixtures in data/ttree/.

The corpus figures it produces are quoted in spec/04-ttree/TBranchElement.md;
these tests pin what it counts, on files whose branches are known.
"""

import collections
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import branch_census  # noqa: E402
import rootfile  # noqa: E402

TTREE = REPO / "data" / "ttree"


def rows(name):
    c = branch_census.census([TTREE / name])
    assert not c.unreadable and not c.no_infos, (c.unreadable, c.no_infos)
    return c.rows


class TestCensus(unittest.TestCase):

    def test_split_object(self):
        # The split node, a base-class branch with no leaf and its one member,
        # and three members: TBranchElement.md 3.2, 4 and 5.
        got = rows("split-object.root")
        self.assertEqual([(r.cls, r.version) for r in got],
                         [("TBranchElement", 10)] * 6)
        self.assertEqual([(r.ftype, r.fid) for r in got],
                         [(0, -2), (1, 0), (0, 0), (0, 1), (0, 2), (0, 3)])
        base = got[1]
        self.assertEqual((base.leaves_in_place, base.leaf_refs,
                          base.has_baskets), (0, 0, False))
        self.assertEqual(got[2].class_name, "Base")

    def test_clones_count_leaf_is_a_reference(self):
        got = rows("split-clones.root")
        count = next(r for r in got if r.ftype == 3)
        self.assertEqual((count.leaves_in_place, count.leaf_refs), (0, 1))
        self.assertEqual(count.children, 4)
        members = [r for r in got if r.ftype == 31]
        self.assertEqual(len(members), 4)
        self.assertTrue(all(r.count and not r.count2 for r in members))
        self.assertEqual(collections.Counter(map(branch_census.dispatch, got)),
                         {"ReadLeavesMember (otherwise)": 1,
                          "ReadLeavesClones": 1,
                          "ReadLeavesClonesMember": 4})

    def test_empty_collection_leaf_in_place(self):
        # A collection with no sub-branches writes its leaf in place (4).
        got = [r for r in rows("split-empty-collection.root") if r.ftype == 4]
        self.assertEqual(sorted((r.children, r.leaves_in_place, r.leaf_refs)
                                for r in got), [(0, 1, 0), (1, 0, 1)])

    def test_counter_dispatch(self):
        got = rows("split-counter.root")
        self.assertEqual([branch_census.dispatch(r) for r in got],
                         ["ReadLeavesMember (otherwise)",
                          "ReadLeavesMemberCounter",
                          "ReadLeavesMemberBranchCount",
                          "ReadLeavesMember (otherwise)"])

    def test_stl_streamer_type_disagrees(self):
        # TBranchElement.md 5.2: an STL member's branch says 300, its element
        # 500. split-stl-pointer has the 71, 91 and 320 rows too.
        pairs = {(r.streamer_type, r.element_ftype)
                 for r in rows("split-stl-pointer.root")
                 if r.fid is not None and r.fid >= 0
                 and r.streamer_type != r.element_ftype}
        self.assertEqual(pairs, {(71, 500), (91, 500), (320, 500)})

    def test_branch_clones_children(self):
        # A TBranchClones is replaced by its children, which are counted as
        # TBranch and marked; the TBranchObject above it is counted as itself.
        got = rows("branch-clones.root")
        self.assertEqual(collections.Counter((r.cls, r.via) for r in got),
                         {("TBranchObject", None): 1,
                          ("TBranch", "TBranchClones"): 5,
                          ("TBranch", None): 3})
        report = "\n".join(branch_census.report(
            branch_census.census([TTREE / "branch-clones.root"])))
        self.assertIn("class TBranch 8 (5 under a TBranchClones)", report)

    def test_highest_cycle_only(self):
        # No fixture has two cycles of a tree, so this is on records alone.
        # A TTree class name is matched without streamer infos.
        def rec(offset, name, cycle, pdir=100):
            return rootfile.Record(offset=offset, nbytes=10, key_len=10,
                                   cycle=cycle, seek_pdir=pdir,
                                   class_name="TTree", name=name)
        records = [rec(1, "T", 1), rec(2, "T", 3), rec(3, "T", 2),
                   rec(4, "U", 1), rec(5, "T", 1, pdir=500),
                   rootfile.Record(offset=6, nbytes=-10)]
        self.assertEqual(
            [r.offset for r in branch_census.tree_records(records, [])],
            [2, 4, 5])
        self.assertEqual(
            [r.offset for r in branch_census.tree_records(records, [],
                                                          all_cycles=True)],
            [1, 2, 3, 4, 5])

    def test_unreadable_is_reported(self):
        c = branch_census.census([REPO / "data" / "ttree" / "tree.root",
                                  Path(__file__)])
        self.assertEqual(c.files, 2)
        self.assertEqual(len(c.no_infos), 1)
        self.assertIn("not read:", "\n".join(branch_census.report(c)))


if __name__ == "__main__":
    unittest.main()
