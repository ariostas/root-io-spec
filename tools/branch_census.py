#!/usr/bin/env python3
"""Count the branches of ROOT files, by class and by TBranchElement field.

`spec/04-ttree/TBranchElement.md` and `Splitting.md` quote figures measured over
the two corpora (`PLAN.md` §9.8 and §9.9). This is the tool that produces them,
so that they can be re-measured rather than trusted. With the codecs installed,
as for every corpus run:

  tools/fetch_foreign.py && tools/fetch_cern.py --tier all
  uv run --no-project --with-requirements requirements-codecs.txt \
    python3 tools/branch_census.py build/foreign/*.root build/cern/*.root

What is counted, exactly:

- **Trees**: every live record in the file's record chain (`Record.md`) whose
  class derives from `TTree` according to the file's own streamer info
  (`TTree.md` §1), so `TNtuple` and friends are included, in every directory.
  Of the records sharing a name in one directory, only the **highest cycle** is
  counted: an older cycle is an earlier snapshot of the same tree, and counting
  it counts the same branches again. In the corpora that matters: one ATLAS file
  keeps five or six cycles of each of six trees, and counting every cycle more
  than doubles the `TBranchElement` total. `--all-cycles` counts every record
  instead, which is what `check_invariants.py` walks; use it to confirm that a
  claim of "no exceptions" also holds for the older cycles.
- **Branches**: every entry of `fBranches`, at every depth, as `rootfile.py`
  reads it. A `TBranchClones` is not itself counted (the reader replaces it by
  its children, `TBranchElement.md` §13.1); its children are, and the class line
  says how many came from one. `fBranchRef` is not in `fBranches` and is
  counted on its own line, never in the totals. `--top-level` counts only the
  entries of the tree's own `fBranches`.
- **Baskets**: a branch "has baskets" when it wrote at least one basket record
  (`fWriteBasket > 0`) or has an embedded basket holding at least one entry
  (`TBranch.md` §5). An empty embedded basket does not count.
- Nothing is dropped silently. A tree record that cannot be read, and a file
  whose record chain or streamer info cannot be read, is listed under
  `not read` with the reason, and its branches are in no figure. Read every
  figure together with that list: the census of 2026-09-16, which no tool
  recorded, lost 25 tree records and 8 whole files this way without saying so
  (`PLAN.md` §9.11).

The output is plain text, one figure per line, roughly in the order
`TBranchElement.md` quotes them. Nothing here is a check, and it always exits 0.
Run one census at a time; over both corpora it takes a few seconds.
"""

from __future__ import annotations

import argparse
import collections
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import rootfile  # noqa: E402

READ_ERRORS = (rootfile.FormatError, struct.error, IndexError, ValueError,
               KeyError)


@dataclass
class Row:
    """The facts about one branch that the documents quote."""

    file: str
    cls: str
    version: int | None          # the branch object's own class version
    via: str | None
    ftype: int | None            # fType; None on a branch without the field
    fid: int | None
    split_level: int
    class_name: str
    parent_name: str
    clones_name: str
    class_version: int
    streamer_type: int | None
    maximum: int
    count: bool                  # fBranchCount set
    count2: bool                 # fBranchCount2 set
    leaves_in_place: int
    leaf_refs: int
    children: int
    write_basket: int
    tot_bytes: int
    has_baskets: bool            # a basket record, or an embedded one with entries
    element_ftype: int | None    # the indexed element's stored fType
    leaf_classes: tuple = ()


@dataclass
class Census:
    files: int = 0
    tree_records: int = 0
    rows: list = field(default_factory=list)
    branch_refs: int = 0
    unreadable: list = field(default_factory=list)   # (file, offset, reason)
    no_infos: list = field(default_factory=list)     # (file, why not read)


def _infos(buf, records):
    rec = next((r for r in records if not r.free and r.name == "StreamerInfo"),
               None)
    if rec is None or rec.class_name != "TList":
        return None
    data = rootfile.object_data(buf, rec)
    return rootfile.read_streamer_infos(data, rec)


def tree_records(records, infos, all_cycles: bool = False):
    """The records counted as trees; see the module docstring."""
    out = [r for r in records
           if not r.free and r.key_len
           and rootfile.derives_from(infos, r.class_name or "", "TTree")]
    if all_cycles:
        return out
    best: dict = {}
    for r in out:
        k = (r.seek_pdir, r.name)
        if k not in best or (r.cycle or 0) > (best[k].cycle or 0):
            best[k] = r
    return [r for r in out if best[(r.seek_pdir, r.name)] is r]


def _element_ftype(infos, branch) -> int | None:
    """The stored fType of the element a branch's fID indexes, or None."""
    if branch.element_id is None or branch.element_id < 0:
        return None
    try:
        info = rootfile.branch_streamer_info(infos, branch)
    except rootfile.UnsupportedClass:
        return None
    if branch.element_id >= len(info.elements):
        return None
    el = info.elements[branch.element_id]
    return el.stored_ftype if el.stored_ftype is not None else el.ftype


def object_version(buf: bytes, slot_at: int, base: int) -> int | None:
    """The class version in the frame of the object written at `slot_at`.

    The slot is the byte count, then a class tag: a new one (0xFFFFFFFF and the
    name) or a four-byte reference to one (`Buffer.md` §6).
    """
    try:
        slot = rootfile.read_slot(buf, slot_at, base)
        if slot.kind != "object":
            return None
        body = slot.offset + 8
        if slot.class_name is not None and slot.class_reference is None:
            body += len(slot.class_name) + 1
        return rootfile.read_frame(buf, body).version
    except READ_ERRORS:
        return None


def rows_of(name: str, buf: bytes, tree, base: int, infos,
            top_level: bool) -> list[Row]:
    known: set[int] = set()
    for b in rootfile.walk_branches(tree.branches):
        for leaf in b.leaves:
            known.add(leaf.slot)
            if leaf.counter is not None:
                known.add(leaf.counter.slot)
    branches = (tree.branches if top_level
                else rootfile.walk_branches(tree.branches))
    out = []
    for b in branches:
        # read_tree appends each resolved reference to `leaves`, after the
        # leaves written in place; take those back out.
        resolved = sum(1 for r in b.leaf_refs
                       if base + r - rootfile.MAP_OFFSET in known)
        out.append(Row(
            file=name, cls=b.cls, via=b.via,
            version=object_version(buf, b.slot, base), ftype=b.element_type,
            fid=b.element_id, split_level=b.split_level,
            class_name=b.class_name, parent_name=b.parent_name,
            clones_name=b.clones_name, class_version=b.class_version,
            streamer_type=b.streamer_type, maximum=b.maximum,
            count=b.count_slot >= 0, count2=b.count_slot2 >= 0,
            leaves_in_place=len(b.leaves) - resolved,
            leaf_refs=len(b.leaf_refs), children=len(b.branches),
            write_basket=b.write_basket, tot_bytes=b.tot_bytes,
            has_baskets=(b.write_basket > 0
                         or any(e.basket.nev_buf for e in b.embedded.values())),
            element_ftype=_element_ftype(infos, b),
            leaf_classes=tuple(leaf.cls for leaf in b.leaves)))
    return out


def census(paths, all_cycles=False, top_level=False) -> Census:
    c = Census()
    for path in paths:
        path = Path(path)
        c.files += 1
        try:
            buf, _, records = rootfile.load(path)
        except READ_ERRORS as exc:
            c.no_infos.append((path.name, f"record chain unreadable: {exc}"))
            continue
        try:
            infos = _infos(buf, records)
        except (rootfile.MissingCodec, *READ_ERRORS) as exc:
            c.no_infos.append((path.name, f"streamer info unreadable: {exc}"))
            continue
        if infos is None:
            # Without streamer infos nothing can be decoded, and derivation
            # from TTree cannot be tested; say so if a tree is there by name.
            named = [r for r in records if not r.free
                     and r.class_name in ("TTree", "TNtuple", "TNtupleD")]
            if named:
                c.no_infos.append((path.name, f"no streamer info, "
                                   f"{len(named)} tree record(s) by name"))
            continue
        for rec in tree_records(records, infos, all_cycles):
            c.tree_records += 1
            try:
                data = rootfile.object_data(buf, rec)
                value = rootfile.decode_record(data, rec, infos)
                tree = rootfile.read_tree(data, value, rec.offset)
            except (rootfile.MissingCodec, rootfile.UnsupportedClass,
                    *READ_ERRORS) as exc:
                c.unreadable.append((path.name, rec.offset,
                                     f"{type(exc).__name__}: {exc}"))
                continue
            c.rows += rows_of(path.name, data, tree, rec.offset, infos,
                              top_level)
            c.branch_refs += tree.branch_ref is not None
    return c


DISPATCH = (
    "ReadLeavesCollection", "ReadLeavesCollectionSplit*PtrMember",
    "ReadLeavesCollectionMember", "ReadLeavesClones", "ReadLeavesClonesMember",
    "ReadLeavesCustomStreamer", "ReadLeavesMember (fType 0, fID -1)",
    "ReadLeavesMemberBranchCount", "ReadLeavesMemberCounter",
    "ReadLeavesMember (otherwise)")


def dispatch(r: Row) -> str:
    """TBranchElement::SetReadLeavesPtr, TBranchElement.cxx:5772-5816."""
    t = r.ftype
    if t == 4:
        return DISPATCH[0]
    if t == 41:
        return DISPATCH[1] if r.split_level >= 100 else DISPATCH[2]
    if t == 3:
        return DISPATCH[3]
    if t == 31:
        return DISPATCH[4]
    if t < 0:
        return DISPATCH[5]
    if t == 0 and r.fid == -1:
        return DISPATCH[6]
    if r.count:
        return DISPATCH[7]
    if r.streamer_type == 6:
        return DISPATCH[8]
    return DISPATCH[9]


def _count(rows, pred) -> tuple[int, int]:
    """(branches, files) satisfying pred."""
    hit = [r for r in rows if pred(r)]
    return len(hit), len({r.file for r in hit})


def report(c: Census) -> list[str]:
    rows = c.rows
    other = [r for r in rows if r.cls != "TBranch"]
    elem = [r for r in rows if r.ftype is not None]
    lines = [
        f"files {c.files}, tree records {c.tree_records}, "
        f"unreadable {len(c.unreadable)}, files not read {len(c.no_infos)}",
        f"branches {len(rows)}, not TBranch {len(other)}, "
        f"in {len({r.file for r in other})} files",
        f"fBranchRef (not counted above) {c.branch_refs}",
    ]
    for cls, n in sorted(collections.Counter(r.cls for r in rows).items()):
        via = sum(1 for r in rows if r.cls == cls and r.via)
        versions = dict(sorted(collections.Counter(
            r.version for r in rows if r.cls == cls).items(), key=str))
        lines.append(f"class {cls} {n}" + (f" ({via} under a TBranchClones)"
                                           if via else "")
                     + f", by class version {versions}")
    lines.append("")
    by_type = collections.Counter(r.ftype for r in elem)
    for t in sorted(by_type):
        n, f = _count(elem, lambda r, t=t: r.ftype == t)
        lines.append(f"fType {t}: {n} in {f} files")
    for i in (-1, -2):
        lines.append(f"fID {i}: {sum(1 for r in elem if r.fid == i)}")
    for label, pred in (("-1", lambda r: r.fid == -1),
                        ("-2", lambda r: r.fid == -2),
                        (">=0", lambda r: r.fid >= 0)):
        lines.append(f"fType 0, fID {label}: "
                     f"{sum(1 for r in elem if r.ftype == 0 and pred(r))}")
    lines.append("")
    lines.append("leaves (in place / references / none) and baskets, by fType:")
    for t in sorted(by_type):
        sel = [r for r in elem if r.ftype == t]
        shapes = collections.Counter((r.leaves_in_place, r.leaf_refs)
                                     for r in sel)
        lines.append(
            f"  {t}: leaves {dict(sorted(shapes.items()))}; "
            f"fWriteBasket 0 on {sum(1 for r in sel if r.write_basket == 0)}, "
            f"fTotBytes 0 on {sum(1 for r in sel if r.tot_bytes == 0)}, "
            f"with baskets {sum(1 for r in sel if r.has_baskets)}, "
            f"with sub-branches {sum(1 for r in sel if r.children)}, "
            f"fMaximum non-zero {sum(1 for r in sel if r.maximum)}")
    for t in (3, 4):
        sel = [r for r in elem if r.ftype == t]
        ref_iff_children = sum(1 for r in sel
                               if (r.leaf_refs == 1 and not r.leaves_in_place)
                               == bool(r.children))
        lines.append(f"  {t}: leaf is a reference iff sub-branches on "
                     f"{ref_iff_children} of {len(sel)}")
    lines.append(f"fType 4 with fID -1: "
                 f"{sum(1 for r in elem if r.ftype == 4 and r.fid == -1)}, "
                 f"fID >= 0: "
                 f"{sum(1 for r in elem if r.ftype == 4 and r.fid >= 0)}")
    lines.append("")
    lines.append(f"fClassName non-empty {sum(1 for r in elem if r.class_name)}"
                 f" of {len(elem)}")
    cl = [r for r in elem if r.clones_name]
    by_clones = dict(sorted(collections.Counter(r.ftype for r in cl).items()))
    lines.append(f"fClonesName non-empty {len(cl)}: by fType {by_clones}"
                 f"; empty on {len(elem) - len(cl)}")
    empty_parent = collections.Counter(
        (r.ftype, "fID<0" if r.fid < 0 else "fID>=0")
        for r in elem if not r.parent_name)
    totals = collections.Counter(
        (r.ftype, "fID<0" if r.fid < 0 else "fID>=0") for r in elem)
    lines.append("fParentName empty, by (fType, fID sign): " + ", ".join(
        f"{k[0]} {k[1]} {empty_parent[k]}/{totals[k]}" for k in sorted(totals)))
    be = [r for r in elem if r.cls == "TBranchElement"]
    zero = sum(1 for r in be if r.class_version == 0)
    lines.append(f"fClassVersion 0 on {zero} of {len(be)} TBranchElement")
    lines.append("")
    pairs = collections.Counter(
        (r.streamer_type, r.element_ftype) for r in elem
        if r.fid >= 0 and r.element_ftype is not None
        and r.streamer_type != r.element_ftype)
    with_el = sum(1 for r in elem if r.fid >= 0 and r.element_ftype is not None)
    no_el = sum(1 for r in elem if r.fid >= 0 and r.element_ftype is None)
    lines.append(f"fStreamerType against the element (fID >= 0): {with_el} "
                 f"compared, {no_el} with no element found, "
                 f"{sum(pairs.values())} disagree")
    for (s, e), n in sorted(pairs.items(), key=lambda kv: -kv[1]):
        types = collections.Counter(r.ftype for r in elem
                                    if r.fid >= 0 and r.streamer_type == s
                                    and r.element_ftype == e)
        lines.append(f"  branch {s}, element {e}: {n}, by fType "
                     f"{dict(sorted(types.items()))}")
    lines.append("")
    lines.append("fBranchCount / fBranchCount2 set, by fType:")
    for t in sorted(by_type):
        sel = [r for r in elem if r.ftype == t]
        lines.append(f"  {t}: {sum(r.count for r in sel)} / "
                     f"{sum(r.count2 for r in sel)} of {len(sel)}")
    lines.append("")
    lines.append("read procedure (TBranchElement.cxx:5772-5816):")
    for name in DISPATCH:
        n, f = _count(elem, lambda r, name=name: dispatch(r) == name)
        lines.append(f"  {name}: {n} in {f} files")
    lines.append("")
    lines.append("fSplitLevel values, not-TBranch: "
                 f"{sorted({r.split_level for r in other})}")
    lines.append(f"fSplitLevel max, every branch: "
                 f"{max((r.split_level for r in rows), default=0)}")
    lo = collections.Counter(cls for r in other for cls in r.leaf_classes
                             if cls == "TLeafObject")
    lines.append(f"TLeafObject on not-TBranch branches: {lo['TLeafObject']}")
    if c.unreadable or c.no_infos:
        lines.append("")
        lines.append("not read:")
    for f, off, why in c.unreadable:
        lines.append(f"  {f} tree @{off}: {why}")
    for f, why in c.no_infos:
        lines.append(f"  {f}: {why}")
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--all-cycles", action="store_true",
                    help="count every cycle of a tree, not only the highest")
    ap.add_argument("--top-level", action="store_true",
                    help="count only a tree's own fBranches entries")
    args = ap.parse_args(argv)
    c = census(args.files, args.all_cycles, args.top_level)
    print("\n".join(report(c)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
