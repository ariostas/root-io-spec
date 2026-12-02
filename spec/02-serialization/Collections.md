# Collections

STL containers, `std::string`, and `TClonesArray`.

This is the hardest part of the serialization layer because **the same C++ type
is written in two entirely different ways depending on what its elements are**,
and on disk only bit 14 of a version word distinguishes them.

The shipped ROOT documentation says nothing about collections; the word "STL" does
not appear in `root/io/doc/TFile/README.md`. Everything here comes from the source
and from bytes.

## 1. Which element carries a collection

A collection member is a `TStreamerSTL` element, or a `TStreamerSTLstring` for a
`std::string`. Two of its fields matter and both are at the end of the element
record ([Streamer information §8](StreamerInfo.md#8-the-element-subclasses)):

| Field | Meaning |
|---|---|
| `fSTLtype` | which container, from `ROOT::ESTLType` |
| `fCtype` | a type code for the element, but see §7 |

```
kNotSTL 0   vector 1   list 2   deque 3   map 4   multimap 5   set 6
multiset 7   bitset 8   forward_list 9   unordered_set 10
unordered_multiset 11   unordered_map 12   unordered_multimap 13
RVec 14      kSTLany 300     kSTLstring 365
```

`root/core/foundation/inc/ESTLType.h:28-50`. A pointer to a collection adds
`kOffsetP` (40), so `vector<T>*` has `fSTLtype` 41
(`root/core/meta/src/TStreamerElement.cxx:1806`). Its bytes are the
collection's, with no pointer tag (§11.3).

> **`set` is 6 and `multimap` is 5, and a reader MUST NOT trust either value.**
> `TStreamerSTL` numbered them the other way round (`kSTLset = 5`,
> `kSTLmultimap = 6`), while every other use of the enum had them as above. The
> declaration was standardised in 5.34/13 (`d1ffea01e01`, backported to the 5.34
> series), and `TStreamerSTL::Streamer` gained the read-side repair only in
> 6.00/00 (`cf539483218`): when `fSTLtype` is 5 or 6 it takes the container from
> `fTypeName` instead (`root/core/meta/src/TStreamerElement.cxx:2112-2122`). The
> table in `root/io/doc/TFile/streamerinfo.md` records the old, wrong order.
>
> **Nothing in the element records which convention wrote it**: the element
> version is 3 on both sides of the change. The repair is therefore mandatory,
> not only a concern for legacy files. Measured on one member across four files,
> `RooAbsArg._boolAttrib`, a `set<string>`, at element version 3 throughout:
>
> | File | `fSTLtype` |
> |---|---|
> | `stressRooFit_v522_ref.root` | **5** |
> | `stressRooFit_v534_ref.root` | **5** |
> | `uproot-issue49.root` | 6 |
> | `uproot-issue-350.root` | 6 |
>
> `uproot-issue283.root` (ROOT 5.28/00) has a third case, a `set<long>` at 5,
> and it is the one that matters: a reader that takes 5 at face value reads a set
> as a multimap and consumes two values per element. Invariant 10 checks that a
> reader applies the repair. The pointer forms are not repaired: ROOT tests for 5
> and 6 only, so a `set<T>*` at 45 keeps whatever it was given.

**Before 5.24/00 a `multimap` was stored as 4 and a `multiset` as 5.** The
`TStreamerSTL` constructor took `fSTLtype` from the type name, and tested for
`map` before `multimap` and for `set` before `multiset`
(`v5-22-00:core/meta/src/TStreamerElement.cxx:1485-1491`). Root commit
`32b2215c0d0` (2009-06-02, first in 5.24/00) reordered the tests. A multimap
therefore got `kSTLmap` (4), and a multiset got the old `kSTLset` (5), which the
repair above leaves as a multimap because the name is not `set`. ROOT reads both
correctly: the container it reads is the one its collection proxy parses from the
name (`root/io/io/src/TEmulatedCollectionProxy.cxx:135`,
`root/io/io/src/TGenCollectionProxy.cxx:867`). A map and a multimap have the same
bytes, so the 4 is harmless. A multiset read as a multimap would be read as
pairs, so a reader SHOULD take the container from `fTypeName` whenever the two
disagree.

> `reco::IsoDeposit.theDeposits`, a
> `multimap<reco::isodeposit::Direction::Distance,float>`, has `fSTLtype` 4 in
> `root/roottest/root/meta/MakeProject/CMSSW_3_1_0_pre11-RelValZTT-default-copy.root`
> (ROOT 5.22/00). No multiset stored as 5 by a release before 5.24/00 has been
> found.

**`fType` on disk is always 500**
([Streamer information §10](StreamerInfo.md#10-tstreamerstl-stores-a-type-code-it-does-not-mean)),
written deliberately for forward compatibility
(`root/core/meta/src/TStreamerElement.cxx:2146`) and recomputed on read
(`root/core/meta/src/TStreamerElement.cxx:2124-2128`).

> Demonstrated by `serialization/collections`: eight collection members, all with
> `fType` 500, and `fSet` with `fSTLtype` 6.

## 2. The frame

Every collection member, both modes:

```
byteCount:u32   version:i16
```

The version is **`TStreamerInfo`'s own class version, currently 10**
(`root/io/io/inc/TStreamerInfo.h:256`). It is not the collection's version, not
the element class's, and not a count. It is a format capability level: the
reader compares it against 7, 8 and 9 to recognise the older layouts (§6).

**Bit 14 of that word is `kStreamedMemberWise`** (`0x4000`,
`root/io/io/inc/TBufferFile.h:70`), set by `WriteVersionMemberWise`
(`root/io/io/src/TBufferFile.cxx:3203`):

| Version word | Mode |
|---|---|
| `0x000A` | object-wise |
| `0x400A` | member-wise |

This is the same bit that means "a byte count follows" in the other version-word
context; the two are told apart by position, as
[Buffer framing §3.1](Buffer.md#31-kbytecountvmask-and-kstreamedmemberwise-are-the-same-number)
explains.

> Demonstrated by `serialization/collections`: `fInts` at 342 reads `00 0a` and
> `fHits` at 395 reads `40 0a`.

> **The `0A` is not part of the format.** It is `TStreamerInfo`'s class version in
> the ROOT that wrote the file: 9 from ROOT 5.27/02 until 6.35, and 8 or less
> before that. A frame written by 5.27/02 to 6.35 therefore reads `00 09` or
> `40 09`. **Mask `kStreamedMemberWise` and read the rest as a version number;
> never compare the word to 10.**
> [Element types §8.1](ElementTypes.md#81-the-version-word-is-not-a-constant)
> has the history and the corpus counts.

## 3. Object-wise

```
byteCount  version(0x000A)   count:i32   <each element, in full>
```

`root/io/io/src/TGenCollectionStreamer.cxx:1429-1434`. The count is a plain
`Int_t`. How an element is written depends on what it is:

| Element | On disk | Cited |
|---|---|---|
| fundamental or enum | its natural width, back to back; an enum is known by `fCtype` alone (§7.1) | `root/io/io/src/TGenCollectionStreamer.cxx:891` |
| `Double32_t` or `Float16_t` | **not** its natural width: 4 bytes and 3 bytes respectively in a sequence or set, but 4 bytes for both in a map entry (see the note below) | `root/io/io/src/TGenCollectionStreamer.cxx:931-933`, `:952-953`; `:1060-1062` and `:1081-1083` for a map |
| a class | a full framed object: byte count, version, and a checksum if foreign | `root/io/io/src/TGenCollectionStreamer.cxx:976` |
| `std::string` | a bare counted string | `root/io/io/src/TGenCollectionStreamer.cxx:979` |
| pointer to a class | a full object slot, including the class record (§3.1) | `root/io/io/src/TGenCollectionStreamer.cxx:982` |
| a nested collection | a bare `count` and its elements, with **no byte count and no version word** | §5 |
| a map entry | key then value, interleaved | `root/io/io/src/TGenCollectionStreamer.cxx:1024-1110` |

> Demonstrated by `serialization/collections`: `fInts` is `count 3` then three
> bare `i32`; `fWords` is `count 2` then `02 "pq" 02 "rs"`.

> **A collection of `Double32_t` or `Float16_t` cannot use the rules of
> [§5](ElementTypes.md#5-kdouble32-and-kfloat16), because there is no element to
> parse a comment from.** The collection streamer dispatches to
> `WriteFastArrayDouble32` / `WriteFastArrayFloat16` with the `TStreamerElement`
> argument left null (`root/io/io/src/TGenCollectionStreamer.cxx:931-933` and
> `:952-953`; read at `:275-276` and `:296-297`). With no element the bit count is
> 0, so a `Double32_t` element is written as a plain 4-byte float
> (`root/io/io/src/TBufferFile.cxx:703-706`) and a `Float16_t` element takes the
> default 12 bits and occupies 3 bytes
> (`root/io/io/src/TBufferFile.cxx:631-634`). Neither is the declared type's width,
> and no annotation on the member can change it: the comment belongs to the
> collection, not to its elements.
>
> **A map entry differs for `Float16_t`.** An object-wise map writes its key and
> value one at a time rather than through those array calls, and writes both
> types as `float(value)`, 4 bytes
> (`root/io/io/src/TGenCollectionStreamer.cxx:1060-1062`, `:1081-1083`), and reads
> both back as a 4-byte float (`:831-834`, `:853-856`). A `Float16_t` key or
> value is therefore 4 bytes where the same type in a `vector` is 3.
>
> No reference file exercises this and neither corpus contains such a collection,
> so the claim rests on the source alone. It is recorded as a gap in `PLAN.md` §9.

### 3.1 Pointer content puts two frames in a row

The pointer row above differs from the others because an object slot is not a
member. It is a byte count, a class record and then the object, and the object has
the byte count and version word of every streamer-info-driven class. A collection
of pointers to a class whose own members include a collection therefore reads as
four frames nested inside each other:

```
bc  ver=0x000A  count        the collection frame (§2)
  bc  tag                    the object slot (Buffer framing §6)
    bc  ver=0x0001           the content class's own frame
      bc  ver=0x000A  count  a collection *inside* the content class
```

**Only the outer and the innermost frames are collection frames.** Between them
are the object slot and a class frame, and the class frame's version word is the
content class's `ClassDef` version rather than `TStreamerInfo`'s 10. When the
collection is the content class's first member, as below, the class frame and
the inner collection frame are the two in a row: `bc ver bc ver`. Telling them
apart by the version word alone fails as soon as a content class is at class
version 10, so use the nesting instead: a collection frame is one reached from a
`TStreamerSTL` element, and a class frame is one reached from an object slot.

> Demonstrated by `serialization/pointer-collection`: `fPtrs` is a
> `vector<PtrItem*>`, `PtrItem` holds a `vector<double>`, and the four frames
> above stand at 381, 391, 407 and 413.

**The elements of a pointer collection are not of uniform length.** The same
three-element collection shows all three forms an element can take:

| Slot | First `u32` | What follows |
|---|---|---|
| `fPtrs[0]` | `0x4000002C`, a byte count | `kNewClassTag`, the class name, then the object |
| `fPtrs[1]` | `0x00000000` | nothing: a null pointer is four bytes with no frame at all |
| `fPtrs[2]` | `0x4000001C`, a byte count | `0x80000045`, a class back-reference, then the object |

The collection frame does not record which form an element has; only the
element's first `u32` does, as [Buffer framing §6](Buffer.md#6-object-slots)
describes.

> The first outside review of this specification read this shape as a doubled
> collection frame: a frame whose version word is 1 followed by an ordinary
> collection frame, seen on `RooVectorDataStore::RealVector::_vec`
> ([issue #1](https://github.com/ariostas/root-io-spec/issues/1) item 10). It is
> not a second collection frame, and 1 is not a collection version. `RealVector`
> is `ClassDef(RealVector, 1)`
> (`root/roofit/roofitcore/inc/RooVectorDataStore.h:336`), reached through the
> pointer content of `vector<RooVectorDataStore::RealVector*>`.


## 4. Member-wise

```
byteCount  version(0x400A)   valueVersion   count:i32
    <member 0 for every element>
    <member 1 for every element>
    ...
```

The **second version word belongs to the collection's value class**: the element
type for a sequence, and the synthetic `pair<K,V>` for a map. It is read by
`ReadVersionForMemberWise` (`root/io/io/src/TBufferFile.cxx:3085`), and unlike an
ordinary version word it has **no byte count in front of it**. Otherwise the rule
of [Buffer framing §4](Buffer.md#4-a-version-word-of-0-has-two-different-meanings)
applies unchanged: 0 or less is followed by a `u32` checksum for a foreign class,
and the checksum selects the info.

The count follows, then the transposed body. `TBufferFile::ApplySequence` runs
actions in the outer loop and elements in the inner loop
(`root/io/io/src/TBufferFile.cxx:3796`), so each member of the value class
occupies one contiguous column.

> Demonstrated by `serialization/collections`: `fHits` is
> `40 0a | 00 00 | 040059d1 | 00000002 | 0000000a 00000014 | 3fc00000 40200000`,
> both `x` values, then both `y` values. Its `Hit` is interpreted, hence the
> `00 00` and the checksum.
>
> `serialization/collection-forms` shows the other form: its `CHit` has a real
> `ClassDef`, so `fHits` reads `40 0a | 00 02 | 00000002 | ...`, a plain version
> word with no checksum after it. Both forms are legal in the same position, and
> only the file's own streamer infos tell them apart.

### 4.1 The columns are not uniformly framed

| Member kind | Framing inside the column |
|---|---|
| fundamental | none: the values are concatenated |
| a base class | none, and one column per member of the base: the base's own info is read over the same *n* elements, not the base once per element |
| `TString` (65) | none: *n* counted strings, back to back |
| an object member (61, 62) | each element has its own byte count and version word |
| a pointer member (64, 69) | each element is an [object slot](Buffer.md#6-object-slots) |
| a counted pointer (40 + T) | per element, the flag byte and then that element's count of values. The count is the element's own value in the counter's column, read earlier in the same block; no length is written (`root/io/io/src/TStreamerInfoReadBuffer.cxx:87-119`, `:1000-1015`) |
| a collection member (500), `std::string` included | **one** byte count and version word for the whole column |

The last row follows from how the action is built: a collection column falls
through to `GenericWrite`, which calls the ordinary member loop once with an
array of `n` objects (`root/io/io/src/TStreamerInfoActions.cxx:2214-2228`), and
the frame is written once inside that single call.

> The `TString` and `std::string` rows are easy to confuse. The data looks the
> same but the framing differs, and only the member's element class says which it
> is. `serialization/pairs` has both, twelve bytes
> apart.

**A counter is a column too.** A counted member takes, for each element, the
value that element holds in its counter's column
([Element types §4](ElementTypes.md#4-koffsetp-t-40-t-counted-pointer)). ROOT
reads the column in array mode and looks up `arr[k]`'s counter for element *k*
(`root/io/io/src/TStreamerInfoActions.cxx:2692-2697`,
`root/io/io/src/TStreamerInfoReadBuffer.cxx:778-779`), and the counter column
was read into the same objects earlier in the block. A reader MUST therefore
keep each counter column as one value per element. The counter may be a member
of a base class, whose columns come first (§4.2).

> Byte-verified on `root/roottest/root/tree/selector/Event1.root` (ROOT 3.03/09).
> Its `fTracks` branch holds a whole `TClonesArray` of `Track` in each entry, in
> the bypass form of §12. `Track::fPointValue` is a `Double32_t *[fNsp]`, and the
> `fNsp` column before it reads `2, 1, 1, 2, 1, 2, 0, 1, …` over 600 tracks. With
> one count per object, entries 0, 1 and 2 consume exactly their 58733, 60659
> and 59095 bytes.

### 4.2 A base class loses its version word

Inside a member-wise column a base class contributes its members with **no byte
count and no version word**, so the base's version must be taken from
`TStreamerBase::fBaseVersion` in the element record. A comment in ROOT at that
point records this as a defect:

> "Rather than relying on the StreamerElement to contain the base class version
> information we should embed it in the bytestream even in the member-wise case."
> — `root/io/io/src/TStreamerInfoReadBuffer.cxx:1405-1409`

A `TObject` base is therefore 10 or 12 bytes per element with nothing around
it ([References §1](References.md#1-the-extra-word-on-a-referenced-tobject)).

**Any other base is written as its members' columns.** The line after that
comment reads the base's info over the whole array in the same array mode
(`root/io/io/src/TStreamerInfoReadBuffer.cxx:1409-1410`), so a base with members
`a` and `b` is all *n* values of `a`, then all *n* of `b`. This differs from "the
base, once per element" as soon as the base has two members. The info read is
the one `TStreamerBase` selects: by `fBaseVersion`, or by `fBaseCheckSum` when
the version is negative and the checksum is not 0
(`root/core/meta/src/TStreamerElement.cxx:762-765`). This is how the info of a
base whose class declares no version (`fBaseVersion` −1) can be found at all.

> Witnessed by `uproot-physlite-rntuple_v1-0-0-0.root` of the foreign corpus, an
> ATLAS file written by ROOT 6.34/04. `vector<ElementLink<…>>` is written
> member-wise, and `ElementLink`'s one element is the base `ElementLinkBase`
> (`fBaseVersion` −1) with two `unsigned int` members. Four links read
> `40 00 00 2c | 40 09 | 00 00 69 77 75 53 | 00 00 00 04 | 00 00 00 00 ×4 | ff ff ff ff ×4`:
> every `m_persKey`, then every `m_persIndex`. A reader that reads the base once
> per element fails on 1 005 branch-baskets of that file.

### 4.3 An empty member-wise collection writes no columns at all

After the count of 0 the collection ends. There are **no columns**, not even the
columns' own headers (`root/io/io/src/TStreamerInfoReadBuffer.cxx:1197-1199`,
where ROOT does nothing for `!nobjects`). The whole member is the byte count, the
two version words, the checksum if there is one, and four zero bytes.

This depends on the version, as ROOT's comment at that line notes: at
`TStreamerInfo` version 6 and below the columns were written for an empty
collection. The version meant is the one on the collection's own frame, not the
value class's.

> Demonstrated by `serialization/pairs`, whose `fEmpty` is an empty
> `map<string,int>` in sixteen bytes: `40 00 00 0c | 40 0a | 00 00 | 3a 5a 65 72
> | 00 00 00 00`. The byte count of 12 leaves no room for a column header.

**A split branch behaves the opposite way.** There an `fType` 31 or 41 column of
*n* = 0 values still has its shared frame, six bytes rather than none, because the
branch writes an entry whether or not the collection has anything in it
([Reading entries §3.2](../04-ttree/ReadingEntries.md#32-a-member-of-a-split-container-a-bare-packed-column)).
A reader that always reads a column header desynchronises on `fEmpty`; one that
never does desynchronises on the split branch.

## 5. Which mode is used

Member-wise is chosen only if all six of these hold
(`root/io/io/src/TStreamerInfoActions.cxx:1183-1188`):

1. the buffer can handle it — true for a file, false for `TMessage` and for the
   text buffers (`root/core/base/inc/TBuffer.h:76`);
2. the collection has a proxy **and** a non-null value *class*;
3. the global `TVirtualStreamerInfo::GetStreamMemberWise()`, default true
   (`root/core/meta/src/TVirtualStreamerInfo.cxx:30`);
4. `TClass::CanSplit()` on the **collection's** class, which then tests the
   value class — the proxy is the collection's
   (`root/io/io/src/TStreamerInfoActions.cxx:1177-1180`);
5. the element's comment does not begin with exactly `||`;
6. the value class has no custom streamer member.

Most collections are excluded by `CanSplit`
(`root/core/meta/src/TClass.cxx:2354-2362`). It refuses a collection of pointers,
one with no value class, one whose value class is `TString` or `std::string`, one
whose value class cannot split, and **one whose value class is itself a
collection**, which is the case most often missed.

For a file, this gives:

| Member | Mode | Because |
|---|---|---|
| `vector<int>`, `set<int>`, `vector<bool>` | object-wise | no value class |
| `vector<MyClass>`, `list<MyClass>` | **member-wise** | a splittable value class |
| `map<K,V>` | **member-wise** | the value class is `pair<K,V>` |
| `vector<vector<int>>` | object-wise | the value class is a collection |
| `vector<string>` | object-wise | `CanSplit` refuses `std::string` |
| `vector<MyClass*>` | object-wise | `HasPointers` |
| `bitset<N>` | object-wise | no value class |

> Five rows are demonstrated by `serialization/collections`, which contains one
> member from each. The pointer row is `serialization/pointer-collection`, whose
> `fPtrs` has the version word `00 0a` at 385, and the bitset row is
> `ttree/split-bitset`, whose entry 0 has it at 455.

## 6. Older files

The first version word, once `kStreamedMemberWise` is masked off, gates three
backward-compatibility branches:

| Condition | Difference |
|---|---|
| `version < 8` (`kSTL`), `< 9` (`kSTLp`) | **no second version word at all**; the value-class version is taken as 0 (`root/io/io/src/TStreamerInfoReadBuffer.cxx:1271-1274` for `kSTL`, `:1166-1169` for `kSTLp`) |
| `version < 7` | the body was written even when `count` was 0 (`root/io/io/src/TStreamerInfoReadBuffer.cxx:1197`) |
| `version < 9` (`kSTLp`), `< 8` (`kSTL`) | **schema evolution of the value class is refused**: ROOT reports that the old `TStreamerInfo` "did not record enough information to convert" and skips the member entirely (`root/io/io/src/TStreamerInfoReadBuffer.cxx:1160-1164` and `:1264-1268`). A reader with the file's own info does not need the conversion and can read the member as written |

> **The two thresholds are one reader's, not two readers' disagreement.** The
> action-based reader has no `kSTLp` case: a `kSTLp` element, alone or in a
> column, falls to the default and is read by `TStreamerInfo::ReadBuffer`
> (`root/io/io/src/TStreamerInfoActions.cxx:4692-4693` and `:3797-3798`), which
> uses `>= 9` (`root/io/io/src/TStreamerInfoReadBuffer.cxx:1167`). The `>= 8` at
> `root/io/io/src/TStreamerInfoActions.cxx:845` belongs to a fixed array of
> `kSTL`, registered only for that code (`:4569-4571`). Version 9 is when the
> writer started to put the value class's version after a `kSTLp` frame (root
> commit `40d8dd3552d`, 2010, first in 5.27/02). No file written at level 8 with
> a member-wise `kSTLp` member has been found or constructed here.

## 7. `fCtype` does not determine the layout

`fCtype` is a type code for the element
(`root/core/meta/src/TStreamerElement.cxx:1808-1820`), but it carries much less
information than it appears to:

- for a collection of class objects it is 61 (`kObject`) **even when the value
  class does not derive from `TObject`**; 62 never appears here;
- for a collection of pointers it is 63, again regardless of `TObject`;
- for `bitset` it is 0;
- for `map<K,V>` it is 61, describing the `pair`, not the key or the value.

`fCtype` 61 therefore covers a nested collection, a `std::string`, a `pair` and an
ordinary class, which are four different layouts. **Only `fTypeName`
distinguishes them**, and a reader must parse the type name.

> Demonstrated by `serialization/collections`: `fNested`, `fWords` and `fMap` all
> have `fCtype` 61, and are respectively a bare nested collection, a counted
> string, and a transposed pair.

### 7.1 A collection of an enum is the one case where `fCtype` decides

An enum has no streamer info, and its name looks like a class's, so a
`vector<EStatus>` cannot be told from a `vector<SomeClass>` by `fTypeName`.
Its elements are written at the width of the enum's underlying type, back to
back (§3). `fCtype` is what identifies it:

| Writer | `fCtype` of a collection of an enum |
|---|---|
| 6.36/00 and later | the underlying type's code, 3 when it is unknown (`root/core/meta/src/TStreamerElement.cxx:1816-1819`, root commit `6500f124e3d`; a backport to the 6.34 branch was reverted before 6.34/02) |
| 5.10/00 | 0 (`v5-10-00:meta/src/TStreamerElement.cxx:1425-1427` never assigns it) |

ROOT itself, reading a collection whose value type it cannot find as a class,
an enum or a fundamental type, treats it as an `Int_t` enum
(`root/io/io/src/TGenCollectionProxy.cxx:439-443`). So a reader SHOULD read
the elements of a collection whose value type is a plain name with no streamer
info in the file as the basic type `fCtype` names, and as `Int_t` when `fCtype`
is 0. With `fCtype` 61 or 63 the value type was a class, and §9 applies instead.

Byte-verified on two files. ROOT 6.40.04 records `fCtype` 13 for a
`vector<EStatus>` whose enumerators are 1 and 7, since the compiler picked
`unsigned int`. `S_1_104_qgsjet_100_1.KGrec.root` in `root/roottest/`
(5.10/00) records 0 for `vector<EPixelStatus>`, and entry 19 of its split
member `fFdRecPixel.fStatus` is a six-byte header, a count of 78 and 312 bytes:
78 four-byte values. ROOT 6.40.04, with no dictionary for the class, reads 78
there. Between 5.10/00 and 6.36/00 the value may be 0 or the collection proxy's
own type code; which one, release by release, has not been established.

## 8. `std::map`

A map is written in either layout, depending on the mode:

| Mode | Layout |
|---|---|
| object-wise | `count`, then `key, value, key, value, …` — a vector of pairs |
| member-wise | `count`, then all keys, then all values — a pair of vectors |

The member-wise case follows from the value class being the `pair<K,V>` `TClass`
(`root/io/io/src/TGenCollectionProxy.cxx:889-945`), whose two members are `first`
and `second`; the object-wise case is the explicit two-pass loop in `WriteMap`
(`root/io/io/src/TGenCollectionStreamer.cxx:1032`).

`HasPointers()` deliberately returns false for a map even when the key
or value is a pointer (`root/io/io/src/TGenCollectionProxy.cxx:1035`), so a map
is not blocked from member-wise the way `vector<T*>` is.

> **A file may or may not contain a streamer info for `pair<K,V>`, and which it
> is cannot be predicted.** A reader MUST be able to synthesise the layout
> (`first` then `second`, from the two template arguments), and MUST look for a
> recorded info first, because when one is present it is the authority.
>
> Demonstrated both ways. In `serialization/collections`, `fMap`'s frame at 477
> names checksum `0x95f86d56` and that record's `TList` contains only `Coll` and
> `Hit`: no info for `pair<int,int>` at all. In `serialization/pairs`, four of
> six pairs have one and two do not.

Across `gen/foreign/` and `gen/cern/`, 28 map members have their pair info in the
file and 23 do not, and the split does not follow from the member types:
`pair<string,int>` appears both ways in different files. Presence depends on how
the writing program's dictionaries were built, not on the format.

### 8.1 What a synthesised pair's members look like

The two elements are `first` and `second`, in that order, and each takes its
shape from its declared type. These are the shapes §4.1 lists, because a pair is
an ordinary value class and its columns are ordinary columns:

| Template argument | Element | Column of *n* values |
|---|---|---|
| a fundamental type | `TStreamerBasicType` | *n* values, concatenated |
| `std::string` | `TStreamerSTLstring`, `fSTLtype` 365 | one shared frame, then *n* counted strings |
| `TString` | `TStreamerString` (65) | *n* counted strings, no frame |
| a collection | `TStreamerSTL` with that `fSTLtype` | one shared frame, then *n* collections |
| a pointer | `TStreamerObjectAnyPointer` (69) | *n* object slots |
| any other class | `TStreamerObjectAny` (62) | *n* framed objects |

> All six are demonstrated by `serialization/pairs`, one map each.

> **The element titles are the standard library's own doc comments**, so two
> files holding the same pair can differ in the bytes of its info. libstdc++
> declares `_T1 first;  ///< The first member` in `<bits/stl_pair.h>` and libc++
> declares no comment, so a `pair<string,int>` with a real dictionary has the
> titles `The first member` and `The second member` where one built against libc++
> has two empty strings: 35 bytes against 2. An emulated pair, built with no
> dictionary at all, has `Emulation` on both members instead, whichever library is
> in use. None of the three affects decoding, and all three are in the fixtures:
> `serialization/pairs` has the emulated form on three of its pairs and the
> dictionary form on `pair<string,int>`, which is why that case and
> `classes/roofit` are the two that cannot have a portable digest
> (`PLAN.md` §3.3).

### 8.2 The checksum does not identify the pair

> **Two different `pair<K,V>` in the same file can carry the same checksum.**

`serialization/pairs` has three: `pair<int,string>`, `pair<int,vector<short> >`
and `pair<TString,PHit*>` all have `0x0b5fb752`, in their recorded streamer
infos and in their member-wise headers alike.

The same value appears in another file, on a fourth layout. `classes/roofit` was
generated from RooFit, not from that case, and its `pair<string,vector<int> >`,
reached through `RooCategory::_rangesPointerForIO` and
`RooRealVarSharedProperties::_altBinning`, also has `0x0b5fb752`. The number is
therefore a constant ROOT produces, not a coincidence of one fixture, and a reader
that keys a table by checksum will see collisions between unrelated files.

ROOT reads such a file correctly because it never searches for the checksum
globally. `ReadVersionForMemberWise` is given the value class — already resolved
from the member's declared type name — and calls
`cl->FindStreamerInfo(checksum)` on that class alone
(`root/io/io/src/TBufferFile.cxx:3085-3100`), so the checksum only chooses among
one pair's own versions.

**A reader MUST do the same**: take the pair from the member's type name, and use
the checksum only to select a version within it. One that keeps a global
checksum → info table will decode two of those three maps as the wrong type.
The one cross-class use of a checksum this specification allows is a last resort
for a type name that matches no info at all, and it never applies to a pair
([Streamer information §7.3](StreamerInfo.md#73-ftypename-is-not-always-spelled-as-the-info-it-names)).

> The cause is a caching artefact, not the format.
> `TClass::GetCheckSum` computes from the class's data-member list and caches the
> result in `fCheckSum`, which "once it has transition from a zero Value it never
> changes" (`root/core/meta/src/TClass.cxx:6655-6666`). A `pair<K,V>` whose
> `TClass` is still forward-declared has no data members yet, so a checksum taken
> at that moment is computed from almost nothing and then kept. Which pairs are
> affected depends on the order in which the writing program accessed them;
> `PLAN.md` §7.1 records it for an upstream report.

> In the usual case the checksum is sound. `uproot-issue38c.root` of the foreign
> corpus (`PLAN.md` §9.8), written by ROOT 6.22/06, has `pair<double,double>` at
> class version 1 with checksum `0x00D7BED2` (the value class of
> `TEfficiency::fBeta_bin_params`, a `vector<pair<double,double> >`), and that
> value recomputes exactly from the element list the same file records. Most pairs
> in most files are like this, but nothing in a file marks which pairs escaped the
> caching, so the rule above holds either way.

## 9. The value class's streamer info can be missing entirely

> **ROOT can write a `std::vector<T>` that nothing, including ROOT, can read.**

If `T` is a class known only to the interpreter (no dictionary), and the only
reference to `T` in the written class is through a collection, then `T`'s streamer
info is not recorded. The bytes are written member-wise, naming `T`'s checksum, and
there is no warning.

Reproduced with ROOT 6.40.04:

```cpp
struct Hit3 { Int_t x; Float_t y; };
struct C3   { std::vector<Hit3> fHits; };
// write C3 -> silence
// reopen   -> Error in <TBufferFile::CheckByteCount>:
//             object of class vector<Hit3> read too few bytes: 6 instead of 20
```

Adding any direct member of type `Hit3` to `C3` gets the info written, and the
file becomes readable. This is why `serialization/collections` has the otherwise
unneeded `fOne`.

The `pair<K,V>` omission of §8 is the same problem. ROOT survives it only because
a pair's layout can be recovered from its name. For a user's own class it cannot,
and the data is lost.

A reader SHOULD report a member-wise collection whose value class has no streamer
info, rather than guess.

**Before 6.00/00 the value class can also be named by a user's typedef.** An
element then recorded the member's declared spelling
([Streamer information §7.3](StreamerInfo.md#73-ftypename-is-not-always-spelled-as-the-info-it-names)),
so a class-scoped `typedef TNamed Named_t;` gave a `vector<Named_t>`, and
nothing in the file maps `Named_t` to `TNamed`. The value-class version word
is `TNamed`'s 1 rather than 0, so no checksum follows it either
(§4), and nothing identifies the class.
`checksum_v5.root` and `checksum_v53418.root` in `root/roottest/` (ROOT 5.34/18)
have one: `HasTypeDef::fVec3` reads `40 00 00 08 | 40 09 | 00 01 | 00 00 00 00`. It is empty, so nothing is lost,
but ROOT 6.40.04 without the dictionary reports `object of class
vector<Named_t> read too few bytes: 6 instead of 8`. The same class written by
5.99/06 (`checksum_v6.root`) records `vector<TNamed>`. Invariant 6 fails on
those two files, correctly: the writer is at fault.

## 10. `std::string`

A `std::string` **member** is a `TStreamerSTLstring`, and despite the name it is
not streamed as a collection:

```
byteCount   version(0x000A)   counted string
```

The counted string is the encoding of
[Conventions §5.1](../00-conventions.md#51-counted-string): one length byte, with
a `0xFF` escape to a 4-byte length. There is no element count and no element loop.

> The version word is `TStreamerInfo`'s 10, as for any other collection member. It
> is **not** `std::string`'s own class version, which is 2
> (`root/core/base/src/String.cxx:39`), and not `TStreamerSTLstring`'s, which is
> also 2.

An empty `std::string` member is therefore **7 bytes**, not 1.

A `std::string` *inside* a collection has no frame at all: it is the bare counted
string of §3.

> Demonstrated by `serialization/collections`: `fStr` is
> `40 00 00 06 | 00 0a | 03 "abc"`, and `fWords`'s two strings have no framing.

### 10.1 A `std::string` object has no frame either

The case that catches readers: when a `std::string` is the whole object, a
record of its own, it is again the **bare counted string**, with no byte count
and no version word. That is six bytes fewer than the same string as a member.

`std::string`'s `TClass` has a hand-written streamer registered outside the
class (`root/core/base/src/String.cxx:36`), and that streamer is
`TBufferFile::WriteStdString` / `ReadStdString`
(`root/io/io/src/TBufferFile.cxx:261-280`, `root/io/io/src/TBufferFile.cxx:230-255`),
which writes nothing but the counted string. Its declared class version is 2
(`root/core/base/src/String.cxx:39`), and that number never reaches a file.

The same `std::string` is therefore written in four ways depending on where it
is:

| Where | Bytes |
|---|---|
| A member, `std::string` or `std::string *` (`TStreamerSTLstring`) | `byteCount version(10) counted-string` — §10 |
| A member-wise column of such members, as in a `pair` half of a member-wise `map` | one `byteCount version(10)` for the column, then *n* counted strings — §4.1, §8.1 |
| An element of an object-wise collection, `std::string` or `std::string *`, including a `pair` half of an object-wise `map` | counted string |
| A whole object: a record of its own | counted string |

A `pair` is an ordinary class with a streamer info, so a `std::string` half is a
`TStreamerSTLstring` member and takes the first or second row; only the
object-wise `map` writes its halves directly
(`root/io/io/src/TGenCollectionStreamer.cxx:1093-1094`). A pointer member
`std::string *` is `kSTLp` (`root/core/meta/src/TStreamerElement.cxx:2186-2194`):
the member frame and then the string, with no object slot between them
(`root/io/io/src/TStreamerInfoWriteBuffer.cxx:550-562`), and a null pointer is
written as an empty string (`root/io/io/src/TBufferFile.cxx:263-266`). In an
object-wise collection a `std::string *` element is a bare counted string too,
and null is again empty (`root/io/io/inc/TGenCollectionProxy.h:143-150`).

A reader MUST hardcode this: no file contains a streamer info for `string`, so the
streamer-driven algorithm has nothing to work from
([Streamer-driven reading §6](StreamerDriven.md#6-when-there-is-no-usable-streamer-info)).
The class name in the key or class record is `string`, not `std::string` and not
the fully expanded `basic_string<...>`.

> **Unlike `TLeafC`, an empty string does write its length byte.**
> `WriteStdString` emits the zero (`root/io/io/src/TBufferFile.cxx:275-277`) where
> `WriteFastArrayString` returns without writing anything
> ([TLeaf §9](../04-ttree/TLeaf.md#9-tleafc)). The two look alike but are not
> interchangeable.

> Found by the foreign-file probe rather than by a fixture: 114 records across
> `uproot-issue485` and `uproot-issue486` are standalone `string` objects, and
> `string-example.root` holds one 127-byte record whose payload is
> `7e` followed by 126 bytes of JSON. `PLAN.md` §9.8 has the run.

## 11. Other containers

**`std::vector<bool>`** is special-cased in ROOT's code to work around the
bit-packed representation, but not on disk: it is object-wise, and each element
is one byte (`root/io/io/src/TBufferFile.cxx:1985-1997`). `fCtype` is
18.

**`std::bitset<N>`** is a real collection with `fSTLtype` 8 and `fCtype` 0. Its
count is the **number of bits**, and each bit is one byte, least significant
first: the writer hands the bits to `WriteFastArray` as `Bool_t`s
(`root/io/io/src/TGenCollectionStreamer.cxx:910-911`,
`root/io/io/src/TBufferFile.cxx:1985`), and the reader takes them back as
primitives (`root/io/io/src/TGenCollectionStreamer.cxx:1400-1401`). `fSize` is
`sizeof(std::bitset<N>)` and has nothing to do with the payload.

**`std::array<T,N>` is not a collection at all.** ROOT maps it to a fixed C
array: the element is a `TStreamerBasicType`, a `TStreamerObject` or a
`TStreamerObjectAny` with `kOffsetL` added, and the bytes are those of
[Element types §3](ElementTypes.md#3-koffsetl-t-20-t-fixed-size-array) and
[§7.2](ElementTypes.md#72-the-array-forms-are-not-uniform), with no byte count,
no version word and no count. Nothing on disk distinguishes a
`std::array<Int_t,3>` from an `Int_t[3]`.

> Demonstrated by `serialization/collection-forms`: `fArrInt`, a
> `std::array<Int_t,3>`, is code 23 and twelve bare bytes, and `fArrHit`, a
> `std::array<CHit,2>`, is code 82 — two self-framing objects with nothing
> around them.

**Nested collections** are always object-wise (§5), and the inner ones are bare:
a count and its elements, with no framing of their own, at every depth.

### 11.1 A fixed array of collections shares one frame

```
byteCount  version   <collection>  ×  fArrayLength
```

A member declared `std::vector<T> m[N]` is **one** `bc ver` followed by *N*
complete collections, each with its own count. It is not *N* framed members, and
not one flattened collection.

Member-wise, the value class's version is part of the shared header too: it is
written once, before the first count, and not once per collection
(written at `root/io/io/src/TStreamerInfoActions.cxx:1111-1123`, read at
`:855-863`):

```
byteCount  version(0x400A)  valueVersion  ( count  <columns> ) × fArrayLength
```

A `std::string m[N]` is the same shared frame followed by *N* counted strings.

> **`fArrayLength` is the only field in the file that records this.** The stored
> `fType` is 500 like any other `TStreamerSTL`, and the `kOffsetL` that would
> mark it appears only after the read-time recompute of
> [Streamer information §10](StreamerInfo.md#10-tstreamerstl-stores-a-type-code-it-does-not-mean)
> (`root/core/meta/src/TStreamerElement.cxx:2124-2128`). A reader that switches
> on the stored code alone reads the first collection and stops eight bytes
> short of the byte count.
>
> Demonstrated by `serialization/collection-forms`: `fVecArr` is
> `std::vector<Int_t> fVecArr[2]`, one frame of 22 bytes holding `{11, 12}` and
> then `{13}`. `ttree/split-stl-pointer` has the member-wise form: entry 1 of
> `fArr[2]`, a `vector<PItem>[2]`, is
> `40 00 00 14 | 40 0a | 00 01 | 00000001 0000001e 40200000 | 00000000`, one
> `PItem` version and then two counts.

### 11.2 A class that is a collection: the `This` element

A class may be a collection rather than hold one: it has a collection proxy of
its own, supplied by its dictionary, although its name is not an STL name.
ATLAS's `DataVector<T>` is the case in practice, and so is any class named after
one, such as `xAOD::CutBookkeeperContainer_v1`. Its streamer info then holds
**only one element**, built by `TStreamerInfo::Build` whenever the
class has a proxy (`root/io/io/src/TStreamerInfo.cxx:421-435`):

| Field | Value |
|---|---|
| `fName` | `This` |
| `fTypeName` | the class's own name — `xAOD::CutBookkeeperContainer_v1`, no template argument |
| `fTitle` | `<Value> Used to call the proper TStreamerInfo case`, or `<Value*> …` when the proxy holds pointers |
| `fSTLtype` | what the proxy reports, **not** what the name says (`root/core/meta/src/TStreamerElement.cxx:1803`) |
| `fCtype` | 61 for a value class without pointers (`root/core/meta/src/TStreamerElement.cxx:1810-1812`) |

The value class is in the title, between the leading `<` and its matching `>`.
`fTypeName` cannot give it, because it names the container class rather than an
STL container. ROOT uses the title too when it has no dictionary: it takes the
title's bracketed type, prepends `vector`, and gives the class that `vector`'s
emulated proxy (`root/io/io/src/TStreamerInfo.cxx:1000-1024`). **A reader SHOULD
therefore read such a `This` element as a `vector` of the title's type**,
whatever `fSTLtype` says.

**An STL class's own info has a `This` element too**, and there the name takes
precedence. A `map<string,double>` stored as a branch of its own has an info named
`map<string,double>` whose one element is `This`, titled
`<pair<string,double> > …`. ROOT builds a proxy from an STL name, and consults
the title only for a class that has none (`isstl && !fClass->GetCollectionProxy()`,
`root/io/io/src/TStreamerInfo.cxx:1002-1003`). A reader that uses the title there
reads the map as a `vector` of pairs, objects that need a `pair` info the file
does not contain. The title therefore applies when, and only when, `fTypeName` is
not a container name. The bytes are an ordinary collection member
(§2 to §4): the frame, then the count and elements object-wise, or the value
class's version and checksum, the count and the columns member-wise.

The title has recorded the value class since ROOT commit `e69180ee910`
(2013-07-30), first in 5.34/10 and in the 6 series. Before it, the title is
the bare `Used to call the proper TStreamerInfo case`. For such a title ROOT,
without the class's dictionary, warns that it "will claim the content is a bool
(i.e. no data will be read)" (`root/io/io/src/TStreamerInfo.cxx:1025-1030`), and a
reader has no better source.

**A member-wise frame's checksum is not a substitute.** It is present only when
the value class is foreign and at class version 1 or less
(`root/io/io/src/TBufferFile.cxx:3162-3172`), and ROOT uses it to choose among
the infos of a class it already knows by name (`TClass::FindStreamerInfo`,
`root/core/meta/src/TClass.cxx:7159-7184`). No code path in ROOT looks a checksum
up across classes, and §8.2 shows that doing so can find the wrong one.

> Measured on `uproot-physlite-rntuple_v1-0-0-0.root` (`gen/foreign/`, ATLAS,
> ROOT 6.34/04). Three classes in it have a `This` element, all with `fSTLtype` 2
> (`list`) and `fCtype` 61, and titles `<xAOD::CutBookkeeper_v1> …`,
> `<xAOD::TruthMetaData_v1> …` and `<xAOD::TriggerMenuJson_v1> …`. The `MetaData`
> tree stores them in 1 010 unsplit branches (`fType` 0, `fID` -1), every entry
> member-wise. In 970 of them the entry is
> `40 00 00 0c | 40 09 | 00 00 f1 3a 09 61 | 00 00 00 04`, where `0xf13a0961` is
> `xAOD::CutBookkeeper_v1`'s checksum and 4 is the count. There are no columns,
> because that class's only member is a base whose own base has no elements. ROOT
> 6.40.04 without ATLAS's libraries reads the same 4 elements from it.
> Of the 1 010, 975 have a type name with no template argument. In the other 35,
> taking `DataVector<X>`'s first argument gives the right class only because
> ATLAS's value class is that argument.

### 11.3 A pointer to a collection is written as the collection

A member declared `std::vector<T> *m` has `fSTLtype` 41 (§1) and a type name
ending in `*`, which is what makes ROOT treat it as `kSTLp` (71) rather than
`kSTL` (`root/core/meta/src/TStreamerElement.cxx:1940-1945` and `:2124`). **Its
bytes carry no pointer tag and no null marker.** The writer puts the same frame
in front of it as for `kSTL`, and then the collection the pointer points to
(`root/io/io/src/TStreamerInfoWriteBuffer.cxx:503-562`):

- member-wise, the value class's version once, then a count and its columns;
  a null pointer is written as a count of 0 (`:526`);
- object-wise, the collection's own streamer, which writes a count and the
  elements as §3 (`:556`); a null pointer is again a count of 0, because the
  streamer counts no elements in a missing collection
  (`root/io/io/src/TCollectionProxyFactory.cxx:164-166`,
  `root/io/io/src/TGenCollectionStreamer.cxx:1430-1431`).

The container is the one the type name names: ROOT reads through the class
it looks up from `fTypeName` (`root/core/meta/src/TStreamerElement.cxx:1963-1971`),
and §1's `set`/`multimap` repair does not reach the pointer forms. An array
`std::vector<T> *m[N]` shares one frame and one value-class version across its
*N* collections, as §11.1 describes. The only difference from `kSTL`
on disk is the version at which the value class's version appears: 9, not 8
(§6).

> Demonstrated by `ttree/split-stl-pointer`: entry 2 of `fPtr`, a
> `vector<PItem>*`, is
> `40 00 00 18 | 40 0a | 00 01 | 00000002 | 00000014 00000015 | 00000000 3f000000`,
> the same bytes a `vector<PItem>` member holds.
>
> No fixture yet has such a member outside a split branch. A file written by
> ROOT 6.40.04 for this measurement, and not committed, has the same class
> written with a `TKey` and as an unsplit branch: the member's bytes are the
> same there, a null pointer reads `40 00 00 08 | 40 0a | 00 01 | 00000000`,
> which ROOT reads back as a new, empty collection, and a `//||` member is
> object-wise, `40 00 00 22 | 00 0a | 00000002` and then two framed `PItem`s.

## 12. `TClonesArray`

A `TClonesArray` predates all of the above and has its own format. Class version
4 (`root/core/cont/inc/TClonesArray.h:88`), hand-written streamer
(`root/core/cont/src/TClonesArray.cxx:744`).

| Offset | Field | Present |
|---|---|---|
| 0 | byte count | always |
| 4 | version | always |
| 6 | `TObject` base | version > 2 |
| … | `fName`, counted string | version > 1 |
| … | `"<class>;<classversion>"`, counted string | always |
| … | `nobjects:i32` | always |
| … | `fLowerBound:i32` | always |
| … | the objects | see below |

The element class and its version come from that counted string, for example
`Pt;2`. There is no class record and no per-object version word.

**The mode is a bit in `fBits`.** `kBypassStreamer` is `BIT(12)`
(`root/core/cont/inc/TClonesArray.h:37`), and it is written into the `TObject`
base deliberately so that the encoding is self-describing
(`root/core/cont/src/TClonesArray.cxx:868-874`):

| `fBits & 0x1000` | Body |
|---|---|
| set (the default) | **transposed**, one column per member of the element class as in §4, but with **no second version word and no `kStreamedMemberWise` bit** (`root/io/io/src/TBufferIO.cxx:384-393`) |
| clear | per slot: a `Char_t` flag, 1 or 0, and if 1 the object written in full |

The transposed body is read by the member-wise action sequence of the element
class (`root/io/io/src/TBufferIO.cxx:371-379`), so its columns are framed as
§4.1 says, and a counted member's lengths come from its counter's column.

**A bypass array with `nobjects` 0 still writes the shared frames.** Unlike an
empty member-wise collection (§4.3), `TClonesArray::Streamer` calls
`WriteClones` whatever the count (`root/core/cont/src/TClonesArray.cxx:889-890`),
and the action sequence runs every action over an empty range
(`root/io/io/src/TBufferFile.cxx:3782-3787`). A column with one frame for the
whole column, a collection member (the last row of §4.1) or a `kStreamLoop`
member, writes that frame outside its loop over the elements
(`root/io/io/src/TStreamerInfoWriteBuffer.cxx:613`,
`root/io/io/src/TStreamerInfoActions.cxx:1698`), so it is present with nothing
inside it. The reader reads it the same way
(`root/core/cont/src/TClonesArray.cxx:842`,
`root/io/io/src/TStreamerInfoReadBuffer.cxx:1255`). Every other column is empty.
This is from the source; no fixture has an empty bypass array with such a member.

> **The bit moved.** In class version 3 it was `BIT(14)`
> (`root/core/cont/src/TClonesArray.cxx:757-758`); the version was bumped to 4
> for no other reason. A reader MUST branch on the class version before testing
> the bit.

> **Empty slots cost a byte each** in the non-bypass form. ROOT's own header
> comment says so (`root/core/cont/src/TClonesArray.cxx:740-742`); the shipped
> documentation omits it.
>
> Demonstrated by `serialization/clones-array`, which writes the same element
> class both ways. The bypass array's body at 417 is a `TObject` column, an `fX`
> column and an `fY` column; the other's at 557 is `00 01` (an empty slot's flag,
> then a present one), followed by one fully framed object.

`nobjects` is the last occupied index plus one, not the number of objects present,
so it counts the empty slots before the last occupied one but not the free slots
after it (`root/core/cont/src/TClonesArray.cxx:886`,
`root/core/cont/inc/TObjArray.h:58-60`). `serialization/clones-array`'s non-bypass
array has `nobjects` 2 with slot 0 empty.

## 13. Reading

At a `TStreamerSTL` or `TStreamerSTLstring` element:

1. Read a byte count and a `u16` version word.
2. If `fSTLtype` is 365, read `max(fArrayLength, 1)` counted strings. Done; seek
   to the byte count's end.
3. **Repeat step 4, or steps 5.2 and 5.3, `max(fArrayLength, 1)` times; step
   5.1 is read once, before the first.** One frame holds `fArrayLength` complete
   collections when the member is declared `std::vector<T> m[N]`, and only
   `fArrayLength` records this (§11.1). A reader that does this once stops short
   of the byte count. A pointer to a collection, whose `fTypeName` ends in `*`
   (`fSTLtype` above 40), is read the same way, as the collection it points to
   (§11.3).
4. If bit 14 of the version word is clear:
    1. Read `count:i32`.
    2. Read `count` elements as §3, dispatching on `fTypeName`, not on `fCtype`,
       except for a collection of an enum or of a type the file does not
       describe, where `fCtype` is what decides (§7.1).
5. If bit 14 is set:
    1. If the version word of step 1, with bit 14 masked off, is at least 8 (at
       least 9 for a pointer to a collection, §11.3), read a bare `Version_t`
       for the value class; below that there is none and the value class's
       version is unknown (§6). If the word is 0 or less, apply
       [Buffer framing §4](Buffer.md#4-a-version-word-of-0-has-two-different-meanings):
       no checksum when the file has an info for the value class with
       `fClassVersion` 0, and otherwise a `u32` checksum that selects the value
       class's streamer info (`root/io/io/src/TBufferFile.cxx:3093-3097`).
    2. Read `count:i32`.
    3. If `count` is 0, the collection ends here, with no columns at all, unless
       the version word is 6 or less (§4.3). Otherwise, for each member of the
       value class, in order, read `count` values as a column, framed per §4.1.
6. Seek to the end the byte count implies, whatever was consumed.

The value class is `fTypeName`'s first template argument for a sequence or a
set, and `pair<K,V>` for a map, multimap or their unordered forms
(`root/io/io/src/TGenCollectionProxy.cxx:888-896`, `:939-940`). The exception is
an element named `This` whose `fTypeName` is not a container name: its value
class is the bracketed type in the title, read as a `vector` (§11.2). If the
value class is a `pair` and the file has no info for it, synthesise one from the
two arguments (§8). A `std::string` or a nested collection needs no info (§3,
§10.1), and a type that is neither a class nor described is read as the basic
type `fCtype` names (§7.1). Only a class, `fCtype` 61 or 63, with no info in the
file makes the collection unreadable (§9).

## 14. Invariants

1. Every `TStreamerSTL` element's `fSTLtype`, modulo `kOffsetP`, is in
   `[0, 14]`, or is 300 or 365.
2. A `TStreamerSTLstring` element has `fSTLtype` and `fCtype` both 365.
3. A collection member's version word, with bit 14 masked off, is 10 in a file
   written by 6.40.04, and never above `TStreamerInfo`'s current class version.
4. A member-wise collection's value class is not `TString`, `std::string`, a
   collection, or a pointer — the four cases `CanSplit` refuses.
5. Applying §13 to a collection member consumes exactly the bytes its byte count
   delimits.
6. Every class named as the value class of a member-wise collection names,
   after the matching of
   [Streamer information §7.3](StreamerInfo.md#73-ftypename-is-not-always-spelled-as-the-info-it-names),
   a class with a streamer info in the same file, unless it is a `pair` — for
   which the file may have one or not (§8).

7. A `TClonesArray`'s `"<class>;<version>"` string names a class that has a
   streamer info in the same file, at that class version.
8. Parsing a `TClonesArray` body according to `fBits` bit 12 — bit 14 at class
   version **3** exactly, since at version 2 and below no `TObject` base is
   streamed and there is no `fBits` in the record at all
   (`root/core/cont/src/TClonesArray.cxx:756-760`) — consumes exactly the bytes its
   byte count delimits. Like
   [References §8](References.md#8-invariants) invariant 1, this is checked
   through consumption rather than directly: reading the wrong encoding
   desynchronises and the byte count catches it.
9. A member-wise collection whose count is 0, on a frame above version 6,
   occupies exactly the bytes of its two version words, its checksum if it has
   one, and the count — and nothing more (§4.3). For a fixed array (§11.1), a
   frame whose counts are all 0 holds those counts and nothing more.
10. A `TStreamerSTL`'s `fSTLtype`, less `kOffsetP` where present, names the same
    container as the head of its `fTypeName`. It is checked on the value a reader
    ends up with, so it fails on a reader that skips §1's `set`/`multimap` repair;
    that is how the omission in `tools/rootfile.py` was found. It holds on all
    1368 `TStreamerSTL` elements of `data/` and both corpora, and three of them
    need the repair to pass. **It does not apply to an element named `This`
    whose `fTypeName` is not a container name**, since its `fSTLtype` comes from
    the class's proxy (§11.2), and a file written before 5.24/00 may store a
    multimap as 4 and a multiset as 5 (§1). The CMSSW file of §1 has such a
    multimap.
11. An element named `This` is the only element of its streamer info, and its
    `fTypeName` is the name of the class that info describes (§11.2).

Invariant 6 can fail on a file ROOT wrote (§9), which is why a violation is
reported rather than assumed impossible.

## 15. Errata

Against `root/io/doc/TFile/*.md`, which documents release 3.02.06:

| # | Claim | Actually |
|---|---|---|
| 1 | — | **Nothing in the shipped documentation describes STL streaming.** "STL" does not occur in `README.md`: no byte count, no version word, no `kStreamedMemberWise`, no transposition. This is the largest gap in ROOT's documentation of its own format |
| 2 | `streamerinfo.md`: "`TStreamerSTL`: For an STL container (not yet used??)" | Used for every STL member of every class since long before 6.x (§1) |
| 3 | `streamerinfo.md`: the class is named `TStreamerSTLString` | It is `TStreamerSTLstring`, and that spelling is what appears in the class tag (§10) |
| 4 | `streamerinfo.md`: "`fSTLtype` … 5:set, 6:multimap, 7:multiset" | 5 is multimap and 6 is set. The order was standardised in 5.34/13 while the element version stayed 3, so ROOT repairs a 5 or 6 in any file on read (§1) |
| 5 | `streamerinfo.md`: the `fSTLtype` list stops at 7 | Missing 8 to 14, and missing the `+40` a pointer member adds (§1) |
| 6 | `streamerinfo.md`: "`fCtype` = same values as `fType`, plus 365" | It is 61 for a collection of any class, `TObject`-derived or not; 63 for pointers; 0 for `bitset`. And it does not determine the layout (§7) |
| 7 | `tclonesarray.md`: describes the non-bypass body as the objects streamed sequentially | Omits the one-byte presence flag before each object, including for empty slots (§12) |
| 8 | `tclonesarray.md`: "`kBypassStreamer` (0x1000)" | True for class version 4 only; in version 3 it was `0x4000` (§12) |
| 9 | `tclonesarray.md`: version, `TObject` and `fName` are shown unconditionally | `TObject` is present only above version 2 and `fName` only above version 1 (§12) |
| 10 | — | Nothing states that a map is written two different ways, or that its value class is `pair<K,V>` — whose streamer info the file may or may not carry, unpredictably (§8) |
| 11 | — | Nothing states that a `std::string` member's version word is `TStreamerInfo`'s 10 and not `std::string`'s 2 (§10) |
| 12 | — | Nothing states that a pair's checksum need not identify it. Three distinct pairs share one in `serialization/pairs`, so a reader that looks a pair up by checksum rather than by name decodes two of them as the wrong type (§8.2) |
| 13 | — | Nothing states that an empty member-wise collection writes no columns at all, nor that this changed at `TStreamerInfo` version 6 (§4.3) |
| 14 | — | Nothing states that at `TClonesArray` version 3 ROOT tests two different bits at two different times. It tests `BIT(14)` of its own in-memory `fBits` **before** `TObject::Streamer` overwrites them, and sets `BIT(12)` if so (`root/core/cont/src/TClonesArray.cxx:756-758`); then, after the overwrite, it decides with `CanBypassStreamer()`, which tests `BIT(12)` of the bits **read from the file** (`:811`), a bit that meant nothing to a version-3 writer. A reader MUST use bit 14 of the record's own `fBits` at version 3; ROOT's own behaviour at that version cannot be used as the reference (§12) |

## 16. Reference files

| Case | Exercises |
|---|---|
| `serialization/collections` | Object-wise and member-wise side by side; `vector<int>`, `vector<bool>`, `set<int>`, `vector<Hit>`, `vector<vector<int>>`, `vector<string>`, `map<int,int>`, `std::string`, and the missing `pair<int,int>` info |
| `serialization/clones-array` | Both `TClonesArray` encodings, an empty slot, and a versioned element class from a compiled dictionary |
| `serialization/pairs` | The six shapes a `pair<K,V>` member takes (§8.1), the empty member-wise collection (§4.3), and three distinct pairs sharing one checksum (§8.2) |
| `serialization/collection-forms` | `std::array` of a scalar and of a class (§11), a fixed array of collections (§11.1), and a member-wise collection whose value class has a `ClassDef` (§4) |
| `serialization/pointer-collection` | Pointer content (§3.1): the four nested frames, and all three object-slot forms — a class name, a null pointer, and a class back-reference — in one collection |

Two more cases cover collections from the `TTree` side. `ttree/split-bitset` has
a `std::bitset` as a member of a split branch; it is an ordinary object-wise
collection, and confirms §11's byte-per-bit layout and its bit order against real
bytes. `ttree/split-ptr-collection` has a `std::vector<PHit*>`, a collection of
pointers, which `serialization/pairs` also reaches through a map value.
`ttree/split-stl-pointer` has the converse, pointers to collections (§11.3), and
fixed arrays of both kinds, member-wise (§11.1).

No fixture covers `TClonesArray` at class version 3 or the pre-version-8 layouts;
both need a legacy ROOT (`PLAN.md` §9.1).
