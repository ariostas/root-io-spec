# RNTuple

RNTuple is the only ROOT format that already has a real specification, written and
maintained by the ROOT team. **This project does not fork it**, and this directory
is organised differently from the rest of `spec/`:

| | |
|---|---|
| [Binary format specification](BinaryFormatSpecification.md) | A **verbatim tracked copy** of ROOT's own document. Never edited here |
| [Provenance and sync](UPSTREAM.md) | Which commit the copy came from, how to re-sync, and why the other five upstream documents are not tracked |
| [Errata](ERRATA.md) | Where the document and ROOT's code disagree. Candidates for upstream pull requests |
| [Implementation notes](NOTES.md) | Where the document is correct but incomplete for a reader coming from the ROOT file side |

Everywhere else in this specification, a document is the primary source and the
citations support it. Here the tracked copy is the primary source, and this
project's contribution is an audit of it: a field-by-field check against
`RNTupleSerialize.cxx` and `RMiniFile.cxx`, the way
[the container layer](../01-container/FileHeader.md) was checked against
`TFile.cxx`. What the audit finds is meant to go upstream rather than stay here.

`tools/sync_rntuple.py --check` runs in CI and fails if the copy drifts from the
submodule, so the copy cannot quietly become a fork.

The audit rests on thirteen fixtures. `gen/cases/rntuple/anchor` is an RNTuple
written by the pinned ROOT with compression off, and the errata are asserted
against its bytes; before it existed, every byte in them came from one file in the
CERN corpus written by an older release. `fundamental-types` has one field per
fundamental C++ type and pins the column each lands in, and `collections`, `map`,
`user-class`, `projected`, `untyped`, `streamed` and `soa` each pin one area of
the type mapping. `attributes` is a main RNTuple whose footer links two
attribute sets, each an RNTuple of its own. `compressed` is the only one written
with compression on, so the only one whose pages go through a codec.
`extension` extends its model after the first cluster, so its two clusters list
different numbers of columns, and `chunked` is written with a `Max Key Size` of
128 so that every payload is split across several keys.

`tools/rootfile.py` reads an RNTuple's anchor, header, footer and page lists
independently of ROOT, and follows the footer's locators to each linked attribute
set. It is written from the tracked copy, so a disagreement between the two is
detectable, as it is for the rest of this specification.

## Where RNTuple meets the rest of this specification

An RNTuple in a ROOT file is not self-contained. It sits inside the container this
specification already describes, and some of the two layers' rules differ in ways
that break a reader coming from the TFile side:
[NOTES 1](NOTES.md#1-an-rblob-keys-fobjlen-is-decorative)
(an `RBlob` key's `fObjLen` is decorative) and
[NOTES 2](NOTES.md#2-decompression-tests-equality-and-anything-else-is-an-error)
(RNTuple's compression test is stricter than the container's).

Reading an RNTuple therefore needs
[the file header](../01-container/FileHeader.md),
[records and keys](../01-container/Record.md) and
[compression](../01-container/Compression.md) from this specification, the anchor
and everything below it from the tracked copy as corrected by
[its errata](ERRATA.md), and in between the notes on where the two layers
meet: NOTES [1](NOTES.md#1-an-rblob-keys-fobjlen-is-decorative),
[2](NOTES.md#2-decompression-tests-equality-and-anything-else-is-an-error),
[3](NOTES.md#3-big-endian-in-the-anchor-little-endian-everywhere-else) and, when
the anchor's `Max Key Size` is smaller than a payload,
[9](NOTES.md#9-a-payload-over-max-key-size-is-split-and-the-chunk-count-is-computed).
To decode the pages of a `Bit`, `Real32Trunc` or `Real32Quant` column it needs
[10](NOTES.md#10-bit-real32trunc-and-real32quant-are-bit-packed) as well.

## Status

There are eighteen errata, each verified against the pinned submodule and, where
there are bytes to check, against a fixture:

- three in the anchor and the ROOT file embedding;
- two in the locators: type `0x02` is assigned, not reserved, and a non-standard
  locator's first word is stored negated, so the document's rule for its type
  reads one more than the type;
- one in the envelope header;
- two in the column type table: it lists a column encoding, `0x17
  SplitReal16`, that ROOT's C++ implementation does not have but **ROOT's own
  JavaScript reader does**, and it calls a `Switch` column's tag a column ID
  where it is a variant alternative;
- five in the type mapping, one of which puts the *Extra type information*
  record in a different envelope from the one the document introduces it under,
  and one of which misspells the `RVec` alias a reader should accept;
- three in the footer and its linked attribute sets: the attribute set list does
  not exist before format 1.0.1.0, the anchor size in its records counts six bytes
  the document does not show, and ROOT's reader refuses a field that the document
  says a newer minor version may add;
- two in the page list: a cluster committed before a model extension lists only
  the columns that existed then, not every column, and a page list holds the
  clusters of one cluster group, not of the whole RNTuple.

The audit covers every envelope and, with one exception, all of the type mapping:
the header's field, column, alias column and extra-type-info records, the footer's
schema extension, cluster groups and attribute set records, the linked attribute
sets themselves with their restrictions, names and schema version, the page
list's cluster summaries and page locations, the stdlib types, user-defined
classes and enums, projected fields and alias columns, `RNTupleCardinality`,
untyped collections and records, ROOT streamed types, the SoA layout, and the
limits, naming and compatibility notes. One form is left out on purpose: classes with an associated
collection proxy, which needs a compiled `TCollectionProxyInfo` that is not ready
for this use.
[NOTES §4](NOTES.md#4-what-has-not-been-audited-yet) has the per-section table,
including which claims rest on the source alone rather than on bytes.
