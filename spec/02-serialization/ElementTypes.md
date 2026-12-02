# Element types

Every member of a streamer-info-driven class has a type code, and the code
determines the bytes the member occupies. This document gives the mapping.

Prerequisites: [Conventions](../00-conventions.md),
[Buffer framing](Buffer.md), [Streamer information](StreamerInfo.md). All
integers are big-endian.

Notation: `bc` is a byte count, a `u32` with `kByteCountMask` set; `ver` is an
`i16` version word; `n` is the element's `fArrayLength` (treated as 1 when 0);
`c` is the current value of the counter member named by `fCountName`.

## 1. The type codes

The codes are `TVirtualStreamerInfo::EReadWrite`
(`root/core/meta/inc/TVirtualStreamerInfo.h:124-174`). The offset families are
`kOffsetL = 20` for a fixed array and `kOffsetP = 40` for a counted pointer; both
are added to a base code.

> **Roughly half the enum can never appear in a file.** The third column shows
> which codes a reader needs to implement.

| Code | Name | On disk? |
|---|---|---|
| -3 | `kUnset` | no — a default-constructor value |
| -2 | `kUnsupportedConversion` | no — an `fNewType`, never an `fType` |
| **-1** | **`kNoType`** | **yes** — a suppressed `TObject` base; §6 |
| 0 | `kBase` | yes |
| 1–5 | `kChar` `kShort` `kInt` `kLong` `kFloat` | yes |
| 6 | `kCounter` | yes |
| 7 | `kCharStar` | yes |
| 8, 9 | `kDouble`, `kDouble32` | yes |
| 10 | `kLegacyChar` | no producer and no reader in 6.40.04 |
| 11–14 | `kUChar` `kUShort` `kUInt` `kULong` | yes |
| 15 | `kBits` | yes, but only in `TObject`'s own info |
| 16–19 | `kLong64` `kULong64` `kBool` `kFloat16` | yes |
| 61–67 | `kObject` `kAny` `kObjectp` `kObjectP` `kTString` `kTObject` `kTNamed` | yes |
| 68, 69 | `kAnyp`, `kAnyP` | yes |
| 70 | `kAnyPnoVT` | **no** — a write path with no reader and no producer; §7.3 |
| 71 | `kSTLp` | **no** — written as 500 |
| 100, 120, 140 | `kSkip`, `kSkipL`, `kSkipP` | no |
| 200, 220, 240 | `kConv`, `kConvL`, `kConvP` | no |
| 300 | `kSTL` | **no** — written as 500 |
| 365 | `kSTLstring` | **no** — never an `fType` at all |
| 500, 501 | `kStreamer`, `kStreamLoop` | yes |
| 521 | `kStreamLoop + kOffsetL` | yes — a fixed array of counted object pointers, `T *m[d]; //[n]`; §8.2 |
| 600 | `kCache` | no |
| 1000–1002 | `kArtificial`, `kCacheNew`, `kCacheDelete` | no |
| 99997, 99999 | `kNeedObjectForVirtualBaseClass`, `kMissing` | no — offset sentinels, not types |

### 1.1 Why the in-memory-only codes cannot occur

- **`kSkip*` and `kConv*`** are added to a *compiled* per-member structure, not to
  an element, and only inside `TStreamerInfo::Compile`
  (`root/io/io/src/TStreamerInfoActions.cxx:4317`,
  `root/io/io/src/TStreamerInfoActions.cxx:4323`). That structure is transient
  (`root/io/io/inc/TStreamerInfo.h:97-99`). `kSkipL`, `kSkipP`, `kConvL` and
  `kConvP` are never used as addends anywhere in ROOT; those ranges arise only
  because the element's code already included `kOffsetL` or `kOffsetP`.
- **`kArtificial`, `kCacheNew`, `kCacheDelete`** belong to `TStreamerArtificial`
  elements, which the write path filters out
  (`root/io/io/src/TStreamerInfo.cxx:5699`) and whose streamer is a no-op anyway
  (`root/core/meta/src/TStreamerElement.cxx:2253`).
- **`kCache`** is never assigned anywhere in ROOT; caching is driven by a status
  bit instead.
- **`kSTL`, `kSTLp`, `kSTLstring`** are replaced with 500 when written; see
  [Streamer information §10](StreamerInfo.md#10-tstreamerstl-stores-a-type-code-it-does-not-mean).

### 1.2 Optimisation does not change the bytes

`Compile` may merge several consecutive same-type scalars into one compiled entry,
adding 20 to its code (`root/io/io/src/TStreamerInfoActions.cxx:4250-4289`). This
affects only the transient compiled array; the bytes are identical either way.

> A specification or a reader must be written against the element list, never
> against the compiled list.

## 2. Scalars

Widths are fixed by the code, not by the element's `fSize`
(`root/io/io/src/TStreamerInfoReadBuffer.cxx:824-836`).

| Code | Name | On disk | Bytes |
|---|---|---|---|
| 1 | `kChar` | signed | 1 |
| 2 | `kShort` | signed | 2 |
| 3 | `kInt` | signed | 4 |
| 4 | `kLong` | signed, **always 8** | 8 |
| 5 | `kFloat` | binary32 | 4 |
| 6 | `kCounter` | signed | 4 |
| 8 | `kDouble` | binary64 | 8 |
| 11 | `kUChar` | unsigned | 1 |
| 12 | `kUShort` | unsigned | 2 |
| 13 | `kUInt` | unsigned | 4 |
| 14 | `kULong` | unsigned, **always 8** | 8 |
| 16 | `kLong64` | signed | 8 |
| 17 | `kULong64` | unsigned | 8 |
| 18 | `kBool` | **any byte**; nonzero is true — §2.5 | 1 |

`kLong` and `kULong` are 8 bytes even where the writer's `long` was 4, with
sign-extension for the signed form
([Conventions §4](../00-conventions.md#4-primitive-types)).

> Demonstrated by `serialization/basic-types`, which contains one member of each
> of these and pins every offset.

> `fSize` is the writer's `sizeof`, not the on-disk width. A reader MUST size
> every member from its code. `serialization/streamer-info` shows `fStr` with
> `fSize` 24 and an on-disk form of 2 bytes.

### 2.1 `kCounter` (6)

An ordinary `i32`. It is marked `kCounter` because some other member's length
refers to it by name.

> **The counter's value is the only source of that length; no length is ever
> written for the member that uses it.** A reader MUST retain every counter value
> it has read in the current object.

**A counter is not always marked.** `kCounter` replaces `kInt` (3) only when the
class that uses the member as a length is built. ROOT notes that "the switch from
`Int_t` (3) to `kCounter` (6) might be triggered by a derived class using the
field as an array size, [so] the class itself has no control on what the field type
really use" (`root/io/io/src/TStreamerInfo.cxx:2967-2972`), and the same code
treats the two as one on-file format. A counter declared as an unsigned integer
keeps `kUInt` (13); `TBits::fNbytes` is one.

A reader resolving `fCountName` must therefore accept 3 and 13 as well as 6.
`TStreamerInfo::Build` discards a counted member whose counter is of any other
type (`root/io/io/src/TStreamerInfo.cxx:624-627`), so all three are a 4-byte value
on disk, and the code describes the writing class, not the bytes.

> Seen on real files: `TBits` declares `UInt_t fNbytes` and counts `fAllBits`
> with it (`root/core/cont/inc/TBits.h:31-32`), and `TIndArray` does the same
> with `UInt_t fElems` and `fArr` (`root/tree/tree/inc/TIndArray.h:40-42`). Both
> counters keep 13, because promotion applies only to a code below 6
> (`root/core/meta/src/TStreamerElement.cxx:99`). Over the fixtures and both
> corpora, 2200 counted members name a counter in their own streamer info: 2196
> name one of code 6, and 4 one of code 13. The four are `TBits.fNbytes` in
> `alice_ESDs.root` (ROOT 5.16/00) and `uproot-issue213.root` (6.14/00), and
> `TIndArray.fElems` in `ttree/branch-first-entry` and
> `ttree/split-ptr-collection`. A third-party writer may also store 3 where ROOT
> stores 6: g4tools does for `TArray::fN`, the counter of `TArrayD`, `TArrayF`
> and `TArrayI`, in both of its files in the foreign corpus. Every counter in a
> ROOT-written file available is 6 or 13, including the 417 in files older than
> ROOT 5.

### 2.2 `kCharStar` (7)

```
n:i32   n bytes
```

There is no terminator and no `255` escape; this is not the counted string of
[Conventions §5.1](../00-conventions.md#51-counted-string)
(`root/io/io/src/TBufferFile.cxx:285-317`). **A null pointer and an empty string
are both four zero bytes** and cannot be distinguished.

> Demonstrated by `serialization/element-types`: `fText` is `00 00 00 02` then
> `68 69`, and `fNull` is `00 00 00 00`, the same bytes an empty string would
> have written.

### 2.3 `kBits` (15)

```
fBits:u32   [pidf:u16 if fBits has kIsReferenced (BIT(4))]
```

`root/io/io/src/TStreamerInfoReadBuffer.cxx:1031-1055`. Since ROOT 6.30 the
writer masks off `kIsOnHeap` and `kNotDeleted`
(`root/io/io/src/TStreamerInfoWriteBuffer.cxx:409-412`), as
[Buffer framing §7](Buffer.md#7-the-tobject-base) describes for the `TObject`
base. Older files have both set: the split `fBits` columns of
`root/roottest/root/treeformula/parse/mksm.root` (ROOT 4.00/08) hold values
such as `0x03000018`, `kIsReferenced` included, each followed by its `pidf`.

This code exists only because `Build` special-cases `TObject::fBits`
(`root/io/io/src/TStreamerInfo.cxx:668-670`), so it appears only in `TObject`'s
own streamer info.

### 2.4 One member, two codes, depending on the writer's standard library

> **The same source code produces `kULong` (14) on one platform and `kULong64`
> (17) on another, for the same member.** The bytes are identical; only the
> streamer info differs.

`std::uint64_t` is a typedef, and ROOT records the type it resolves to rather
than the spelling in the source. On a 64-bit Linux it is `unsigned long`, giving
`fType` 14 and `fTypeName` `unsigned long`; with libc++ it is
`unsigned long long`, giving `fType` 17 and `fTypeName` `ULong64_t`. The same
applies to the signed pair, `kLong` (4) against `kLong64` (16).

Both write eight bytes, so nothing on disk distinguishes them, and a reader that
handles all four codes as 8-byte integers is correct on every platform. What a
reader MUST NOT do is treat `fType` or `fTypeName` as a stable property of a
class: two files holding the same class, written by the same ROOT release from
the same source, can disagree on both.

> Measured on `ROOT::RNTuple`, whose seven seek and length members are declared
> `std::uint64_t`. Regenerating `rntuple/anchor` under libstdc++ moves all seven
> from 17/`ULong64_t` to 14/`unsigned long`, and the streamer info grows by 28
> bytes (seven members times four characters of type name), while all 50 of the
> case's byte assertions still pass. The case therefore declares
> `digest = false`; `PLAN.md` §9.6 has the reasoning.

### 2.5 A value can be `0x99` because nobody wrote one

`kBool` is a single byte and **ROOT does not guarantee it is 0 or 1.** A reader
must take any nonzero byte as true and must not validate the field, because a file
the pinned ROOT wrote can hold `0x99` there.

The value is not random. `TObject::operator new` goes through
`TStorage::ObjectAlloc`, which `memset`s the whole object with
`kObjectAllocMemValue`, `0x99999999`
(`root/core/base/src/TStorage.cxx:291-295`, `root/core/base/inc/TStorage.h:48`).
Only the low byte of that value survives `memset`, so every byte of a freshly
heap-allocated `TObject` is `0x99` before any constructor runs. The pattern is not
a debugging aid: `TStorage::FilledByObjectAlloc` reads it back so that the
`TObject` constructor can tell it is on the heap, which comparing stack addresses
cannot do when there is one stack per thread
(`root/core/base/inc/TStorage.h:93-109`).

As a result, a **persistent member that no code path ever assigns is written out
as `0x99` bytes**, for any type, not only `kBool`:

| Code | Bytes on disk | Reads back as |
|---|---|---|
| `kBool` (18) | `99` | true |
| `kInt` (3) | `99 99 99 99` | −1717986919 |
| `kUInt` (13) | `99 99 99 99` | 2576980377 |
| `kDouble` (8) | `99 99 99 99 99 99 99 99` | ≈ −2.35e−185 |
| `kFloat` (5) | `99 99 99 99` | ≈ −1.59e−23 |

`classes/formula` has one: byte 665 is `TFormula::fAllParametersSetted`, which
`TF1("g", "gaus", -3, 3)` never assigns. Because the value is a `memset` pattern
and not uninitialized heap contents, it is deterministic, and the fixture is
byte-reproducible across platforms. The pattern is also a useful diagnostic:
`0x99999999` in a member almost always means the writer never set it, not that
the reader is out of step.

> This is deliberately not an invariant: a reader that rejected a `kBool` outside
> `{0, 1}` would reject a file ROOT wrote and reads back without complaint.
> `PLAN.md` §7.1 records the underlying `TFormula` bug.

## 3. `kOffsetL + T` (20 + T) — fixed-size array

```
n values of T, back to back
```

**No prefix, no count, no byte count** for a basic type
(`root/io/io/src/TStreamerInfoReadBuffer.cxx:877-897`). `n` is `fArrayLength` and
comes from the streamer info, never from the stream.

A multidimensional array is flat and row-major. `fArrayLength` is the product of
the extents, `fArrayDim` the rank, and `fMaxIndex[0..4]` the extents. On disk a
`[2][2]` array is indistinguishable from a flat array of 4; only the streamer info
records the shape.

> Demonstrated by `serialization/arrays`: `fFixed[3]` is three `i32` with nothing
> around them, and `fGrid[2][2]` is four `f64` in row-major order.

The object codes take `kOffsetL` too, but not uniformly; see §7.2.

## 4. `kOffsetP + T` (40 + T) — counted pointer

```
isArray:i8
if (isArray != 0)  n × c values of T
```

`root/io/io/src/TStreamerInfoReadBuffer.cxx:87-105`, written at
`root/io/io/src/TStreamerInfoWriteBuffer.cxx:64-75`.

Things to get right:

- The flag is a **signed 1-byte value**, not a 4-byte bool.
- **When the flag is 0 the member ends there**: one byte in total, with no length
  and no payload. The flag is written as 0 when the pointer is null or the counter
  is 0.
- There is **only one flag byte** even when `fArrayLength > 1`. `kOffsetL` is not
  added for counted pointers
  (`root/core/meta/src/TStreamerElement.cxx:1022-1025`), and the total element
  count is `max(fArrayLength, 1) × c`: ROOT raises a zero `fArrayLength` to 1
  when it compiles the info (`root/io/io/src/TStreamerInfoActions.cxx:4332-4334`),
  and a scalar counted pointer has `fArrayLength` 0.
- The length comes from the counter, never from the stream (§2.1), and the counter
  may be declared in a base class rather than beside the member (see
  [Streamer-driven reading §3.2](StreamerDriven.md#32-elements-are-not-independent)).
  `fCountClass` names the class that declares it.

- For a fixed array of counted pointers, the payload is the flag, then
  `fArrayLength` runs of `c` values, one per pointer in order. The writer sets
  the flag from the **first** pointer alone
  (`root/io/io/src/TStreamerInfoWriteBuffer.cxx:68-69`), and the reader reads
  every run after a flag of 1
  (`root/io/io/src/TStreamerInfoReadBuffer.cxx:95-100`).

> Demonstrated by `serialization/arrays`: `fVar` has flag byte 1 followed by three
> `i32`, and `fMissing` has flag byte 0 followed by nothing; the record ends
> there.

> Demonstrated for the fixed-array form by `serialization/counted-pointer-array`:
> `Int_t *fPair[2]; //[fN]` is stored as `fType` 43 with `fArrayLength` 2,
> `fArrayDim` 1 and `fMaxIndex[0]` 2, where the scalar `Int_t *fOne; //[fN]`
> beside it is 43 with all three 0. With `fN` 3 the payload is one flag byte 1,
> `fPair[0]`'s three `i32`, then `fPair[1]`'s three with no second flag. ROOT
> reads the file back with every value in place.

## 5. `kDouble32` and `kFloat16`

> **These are the only members whose on-disk width cannot be determined from the
> streamer info's type fields alone. It depends on the element's comment string.**

`fXmin`, `fXmax` and `fFactor` are transient
(`root/core/meta/inc/TStreamerElement.h:44-46`) and are recomputed by parsing
`fTitle`, gated on the `kHasRange` bit (`BIT(6)`) of the element's own `fBits`
(`root/core/meta/src/TStreamerElement.cxx:586`). See
[Streamer information §7.1](StreamerInfo.md#71-the-range-fields-moved-out-of-the-record).

### 5.1 The annotation grammar

An annotation is `[xmin,xmax]` or `[xmin,xmax,nbits]`, parsed by
`root/core/meta/src/TStreamerElement.cxx:118-185`. `xmin` and `xmax` accept the
literals `pi`, `2pi`, `2*pi`, `twopi`, `pi/2` and `pi/4`, case-insensitively and
with spaces stripped; a `-` anywhere in the token negates the result
(`root/core/meta/src/TStreamerElement.cxx:155-162` and `:169-176`). Anything else
goes through `sscanf("%lg")`. Then:

```
if nbits is absent or outside [2, 32]:   nbits = 32
bigint = (nbits < 32) ? (1 << nbits) : 0xffffffff
if xmin < xmax:                          factor = bigint / (xmax - xmin)
if xmin >= xmax and nbits < 15:          xmin = nbits + 0.1
```

The last line is why `fXmin` holds the bit count when no real range was given.
The first bracket in a comment may be an array dimension, in which case the
parser retries after it (`root/core/meta/src/TStreamerElement.cxx:128-134`).

### 5.2 The three encodings

| Case | Condition | On disk | Bytes |
|---|---|---|---|
| Range | `factor != 0` | `aint:u32` | **4** |
| Truncated mantissa | `factor == 0` and `(int)fXmin != 0` | `theExp:u8`, `theMan:u16` | **3** |
| Plain `kDouble32` | `factor == 0` and `(int)fXmin == 0` | binary32 | **4** |
| Plain `kFloat16` | `factor == 0` and `(int)fXmin == 0` | `theExp:u8`, `theMan:u16` with `nbits = 12` | **3** |

Range path (`root/io/io/src/TBufferFile.cxx:492-498`,
`root/io/io/src/TBufferFile.cxx:527-533`):

```
read aint:u32       value = aint / factor + fXmin
write               aint  = u32(0.5 + factor * (clamp(value, fXmin, fXmax) - fXmin))
```

Mantissa path (`root/io/io/src/TBufferFile.cxx:504-521`,
`root/io/io/src/TBufferFile.cxx:539-556`), where `i` is the binary32 bit pattern:

```
read theExp:u8, theMan:u16
i  = theExp << 23
i |= (theMan & ((1 << (nbits + 1)) - 1)) << (23 - nbits)
value = bitcast<float>(i)
if (theMan & (1 << (nbits + 1)))  value = -value      // sign is bit nbits+1
```

### 5.3 Two traps

> **For a `Double32_t`, an annotation of `[0,0,15]` or higher silently produces a
> plain 4-byte float**, because `xmin` is only set to the bit count when
> `nbits < 15` (`root/core/meta/src/TStreamerElement.cxx:184`), and the writer
> falls back to a `float` when the recovered bit count is 0
> (`root/io/io/src/TBufferFile.cxx:703-706`). A 15-bit request is therefore wider
> on disk than a 14-bit one, and the element does not carry `kHasRange`.
>
> **A `Float16_t` behaves differently.** The same `[0,0,15]` still gives a bit
> count of 0, but its writer substitutes 12
> (`root/io/io/src/TBufferFile.cxx:631-634`) and emits the `u8` exponent plus
> `u16` mantissa regardless: 3 bytes, as for `[0,0,12]`, never 4. This is the
> "plain `kFloat16`" row of §5.2's table. Only `kDouble32` has the widening trap.
>
> **The range path always costs 4 bytes**, whatever `nbits` says: `[-1,1,2]` is a
> `u32`, not two bits.

> Both `Double32_t` traps are demonstrated by `serialization/double32`, where the
> six members occupy 4, 4, 3, 3, 4 and 3 bytes: `fBits15` is wider than
> `fBits14`, and `fRange` with a 32-bit factor is the same width as the
> unannotated `fPlain`. A trailing `i32` sentinel pins the last width.

## 6. `kBase` (0) and `kNoType` (-1)

```
kBase:    bc  ver  <the base class's own members>
kNoType:  nothing at all
```

A base class is read by recursing into it
(`root/io/io/src/TStreamerInfoReadBuffer.cxx:1400-1412`). That goes through the
ordinary streamer-info-driven path, so the base has a byte count and a version
word of its own.

> **A `TObject` or `TNamed` base does not have code 0.** `TStreamerBase`'s
> constructor rewrites the code by name
> (`root/core/meta/src/TStreamerElement.cxx:667-668`).

| Base | Code | Byte count | Version word |
|---|---|---|---|
| `TObject` | 66 | **no** | yes |
| `TNamed` | 67 | yes | yes |
| anything else, generated streamer | 0 | yes | yes |
| anything else, hand-written streamer | 0 | **whatever that streamer writes** |
| `TObject`, suppressed | **-1** | — | — (nothing written) |

> **The framing of a `kBase` element belongs to the base class, not to the
> element.** Code 0 recurses into the base, and the bytes are whatever that
> class's streamer writes. For the common case, a class with a generated
> streamer, that is a byte count and a version word. For a base with a
> hand-written streamer it can be neither: a `TArray` base is a bare `fN` and its
> values, with nothing in front
> ([TArray §3.1](../03-classes/TArray.md#31-as-a-base-class)).
>
> The same holds for the object-valued codes in §7. Their byte-count and version
> columns describe what a generated streamer writes, which is almost always what a
> reader will find, but the member class determines the framing, not the code.

`kNoType` arises when the class sets `kIgnoreTObjectStreamer`, and a reader MUST
consume **nothing** for it rather than treating it as an error
(`root/io/io/src/TStreamerInfo.cxx:518-522`,
`root/io/io/src/TStreamerInfoReadBuffer.cxx:1702-1704`).

> Demonstrated by `serialization/version-zero`: `TH1L`'s `TH1` base has code 0
> with a byte count, and inside `TNamed` the `TObject` base has code 66 and only a
> version word.

## 7. Object-valued codes, 61 to 71

| Code | Name | Byte count | Version | Class record | Null form |
|---|---|---|---|---|---|
| 61 | `kObject` | yes | yes | no | n/a |
| 62 | `kAny` | yes | yes | no | n/a |
| 63 | `kObjectp` (`->`) | yes | yes | **no** | **never null** |
| 64 | `kObjectP` | yes | yes | **yes** | four zero bytes |
| 65 | `kTString` | **no** | **no** | no | n/a |
| 66 | `kTObject` | **no** | yes | no | n/a |
| 67 | `kTNamed` | yes | yes | no | n/a |
| 68 | `kAnyp` (`->`) | yes | yes | **no** | **never null** |
| 69 | `kAnyP` | yes | yes | **yes** | four zero bytes |
| 70 | `kAnyPnoVT` | after the flag | yes | no | a 1-byte flag |
| 71 | `kSTLp` | yes | yes | no | n/a |

The `p`/`P` pairs differ only in nullability, and only the comment string
determines which a member gets (`root/core/meta/src/TStreamerElement.cxx:1527`,
`root/core/meta/src/TStreamerElement.cxx:1630`):

- `kObjectp` (63) and `kAnyp` (68) come from a `->` annotation. The pointer is
  promised non-null, so no class record and no null check are written and the
  object follows the byte count directly.
- `kObjectP` (64) and `kAnyP` (69) get the full object-slot protocol of
  [Buffer framing §6](Buffer.md#6-object-slots), including a class record, because
  the pointer may be null or may refer to a derived class.

The choice between `kObject`/`kObjectp`/`kObjectP` and `kAny`/`kAnyp`/`kAnyP` is
whether the member's class derives from `TObject`.

> **The byte count and version columns depend on the member class.** A class with
> a generated streamer always writes them; for one with a hand-written streamer
> they are whatever that streamer writes. `TH1::fContour` is a `TArrayD` held by
> value, so its code is 62 and its entire on-disk form is four bytes of `fN`
> ([TArray §3.2](../03-classes/TArray.md#32-as-a-member-by-value)). The class
> record column, by contrast, is a property of the code, because the element layer
> writes it.

> Demonstrated by `serialization/pointer-forms`, whose `fArrow` and `fPlainP` have
> the same C++ type and differ only by the `->` comment: `fArrow` is 14 bytes with
> no class record, `fPlainP` is 26 bytes with one.
>
> `serialization/objects` demonstrates 62 (embedded, no class record), 69 and 64
> (class records), and a null pointer as four zero bytes.

### 7.1 The three fast paths

`kTString`, `kTObject` and `kTNamed` bypass the generic path, and each is framed
differently (`root/io/io/src/TStreamerInfoReadBuffer.cxx:1070-1072`):

- **`kTString` (65)** is a bare counted string: no byte count, no version word,
  no class record.
- **`kTObject` (66)** is `TObject::Streamer` alone: a version word and then 8 or
  10 bytes, 10 or 12 in all, with **no byte count**. A reader that assumes every
  object-valued member begins with a byte count desynchronises on the first
  `TObject` base.
- **`kTNamed` (67)** does have a byte count, because it is an ordinary
  streamer-info-driven read.

> Demonstrated by `serialization/objects` (`fStr` at 345 is a bare counted string)
> and `serialization/object-tags` (a `TObject` base at 369 with only a version
> word).

### 7.2 The array forms are not uniform

> **Adding `kOffsetL` to an object code does not simply repeat the scalar form.**

| Scalar | Array | Framing of the array form |
|---|---|---|
| 61 `kObject` | 81 | `n` objects back to back, **no outer framing** |
| 62 `kAny` | 82 | `n` objects back to back, **no outer framing** |
| 65 `kTString` | 85 | **`bc ver`**, then `n` strings |
| 66 `kTObject` | 86 | **`bc ver`**, then `n` `TObject`s |
| 67 `kTNamed` | 87 | **`bc ver`**, then `n` `TNamed`s |
| 63, 64, 68, 69 | unchanged | `kOffsetL` is **not** added; `fArrayLength > 1` instead |

`root/io/io/src/TStreamerInfoReadBuffer.cxx:1380-1397` for 81/82 and
`root/io/io/src/TStreamerInfoReadBuffer.cxx:1414-1433` for 85/86/87. The pointer
codes omit `kOffsetL` deliberately
(`root/core/meta/src/TStreamerElement.cxx:1578-1581`,
`root/core/meta/src/TStreamerElement.cxx:1681-1684`), while the base class adds it
for everything else (`root/core/meta/src/TStreamerElement.cxx:510-515`).

**Two legacy branches of this table**, both in ROOT's reader and both
unwitnessed. In a file whose header `fVersion` is below 30208 (ROOT 3.02/08),
code 81 is read as 500, `kStreamer`: a `bc ver` frame around the objects
(`root/io/io/src/TStreamerInfoReadBuffer.cxx:1380-1387`). And for an info at
`TStreamerInfo` version below 3, an 85, 86 or 87 element whose byte count is 0,
or whose version word differs from the info's own version, is taken as not
written at all: ROOT rewinds to where the frame began and the next element reads
from there
(`root/io/io/src/TStreamerInfoReadBuffer.cxx:1420-1425`). Over both corpora and
`root/roottest/`, no file below 3.02/08 has a code-81 element, and none of the 754
infos at version 2 has an 85, 86 or 87 element (measured 2026-09-24).

> **A reader MUST take the element count from `fArrayLength`, never from whether
> the code includes `kOffsetL`.** The last row shows why: the code alone does not
> say whether the member is an array.
>
> Demonstrated by `serialization/element-types`: `fObjArr` (81, two elements) and
> `fAnyArr` (82, three) are bare sequences of self-framing objects, while
> `fPtrArr` is declared `EPoint *fPtrArr[2]`, keeps the scalar code 69, and still
> occupies two object slots, the second of them a null (four zero bytes).

> **The version word in the 85/86/87 form is `TStreamerInfo`'s own class
> version**, not the member class's version and not a count. It is the
> `TStreamerInfo` version of the ROOT that wrote the file, so it is not a constant
> (§8.1).
>
> Demonstrated by `serialization/pointer-forms`: `fS1` is code 65 and occupies 2
> bytes, while `fS2`, code 85 with two elements, is `40 00 00 06 00 0a` followed
> by the two strings. Treating 85 as "65, twice" loses six bytes.

### 7.3 `kAnyPnoVT` (70) has no producer

The code is listed for completeness; a reader will never meet it. ROOT has a
write path for it (`root/io/io/src/TStreamerInfoWriteBuffer.cxx:456-457`) and no
read path, and **nothing constructs an element with `fType` 70**. The only class
that could is `TStreamerObjectAnyPointer`, whose constructor sets 69, or 68 for a
`->` comment, and never anything else
(`root/core/meta/src/TStreamerElement.cxx:1628-1630`). `Build` uses that class for
every non-`TObject` pointer member without a counter
(`root/io/io/src/TStreamerInfo.cxx:744`).

Its documented meaning, a pointer to a class with no virtual table
(`root/core/meta/inc/TVirtualStreamerInfo.h:115`), is therefore not a case a
reader has to distinguish. `serialization/element-types` declares such a member
and gets 69.

## 8. `kStreamer` (500) and `kStreamLoop` (501)

Both are framed `bc ver`, where `ver` is `TStreamerInfo`'s own class version,
which is not a constant (§8.1).

**`kStreamer` (500)** marks a member serialized by C++ code the reader does not
have (`root/io/io/src/TStreamerInfoReadBuffer.cxx:1436-1460`). The payload is
opaque, and the only correct action is to seek past it using the byte count.

> **On disk, code 500 usually means "STL container", not "custom streamer".**
> Every `TStreamerSTL` and `TStreamerSTLstring` stores 500
> ([Streamer information §10](StreamerInfo.md#10-tstreamerstl-stores-a-type-code-it-does-not-mean)).
> A reader MUST first check the element's concrete class: 500 on a `TStreamerSTL`
> or `TStreamerSTLstring` is a collection, and 500 on anything else is a genuine
> custom streamer.

**`kStreamLoop` (501)** is a counted array of objects
(`root/io/io/src/TStreamerInfoReadBuffer.cxx:1462-1697`):

```
bc  ver
for each of max(fArrayLength, 1) blocks:  c objects, or c object slots if
                                          fTypeName contains "**"
```

`fArrayLength` is 0 for 501, so 501 is one block; ROOT raises a zero length to 1
when it compiles the info (`root/io/io/src/TStreamerInfoActions.cxx:4332-4334`),
and the loop runs over that (`root/io/io/src/TStreamerInfoReadBuffer.cxx:1523`).

`c` comes from the counter member, and as with `kOffsetP` no length is stored.
The commented-out length write is still visible in ROOT's source
(`root/io/io/src/TStreamerInfoWriteBuffer.cxx:731`).

The two payload forms are chosen by a `strstr` for `**` in `fTypeName`
(`root/io/io/src/TStreamerInfoWriteBuffer.cxx:700`), so `Cls *m; //[n]` is *c*
objects and `Cls **m; //[n]` is *c* object slots, except in a file older than
5.16/00, where both are *c* objects (§8.3). Each object's framing comes from
its own class: a `TString*` loop is *c* bare counted strings, because
`TString::Streamer` writes no version word and no byte count (§7.1).

**A count of zero writes the frame and nothing else.** ROOT's writer guards the
whole loop with `if (vlen)` (`root/io/io/src/TStreamerInfoWriteBuffer.cxx:732`),
so the byte count is 2, covering only the version word.

> Demonstrated by `serialization/element-types`, which has all three forms:
> `fLoop` (`EPoint*`) is two framed objects with no count between them, `fLoopP`
> (`EPoint**`) is two object slots with a class record and a back-reference, and
> `fEmptyLoop` is `40 00 00 02 00 0a` and nothing more.

### 8.1 The version word is not a constant

`b.WriteVersion(this->IsA(), kTRUE)` writes the `TStreamerInfo` class version of
the ROOT that wrote the file, and that number has changed:

| Written by | `ver` |
|---|---|
| ROOT 6.36.00 and later | 10 |
| ROOT 5.27/02 to 6.35 | 9 |
| earlier | 8 or less |

Version 10 arrived in `a5d03de7e67` (2024-11-25), first released in 6.36.00;
version 9 in `40d8dd3552d` (2010-04-24), first released in 5.27/02. All three
appear in the corpora: 8 in a 5.21 file, 9 in files from 5.34 to 6.26, and 10
only in the one 6.36 file and in the fixtures. **Every real-world file predating
6.36 therefore has 9 or less, not 10.**

> **A reader MUST mask `kStreamedMemberWise` and treat the rest as a version
> number, never compare the word to 10.** The same applies to the 85/86/87 form
> of §7.2 and to the collection frames of
> [Collections §2](Collections.md#2-the-frame).

### 8.2 A fixed array of loops is 521

A member `Cls *m[d]; //[n]` is `d` pointers, each to a counted array of `Cls`.
`TStreamerInfo::Build` makes a `TStreamerLoop` for a counted pointer to a class
(`root/io/io/src/TStreamerInfo.cxx:737-739`) and then calls `SetArrayDim` on it
(`root/io/io/src/TStreamerInfo.cxx:777`). `TStreamerLoop` does not override
`SetArrayDim` (`root/core/meta/inc/TStreamerElement.h:233-265`), so the base
adds `kOffsetL` (`root/core/meta/src/TStreamerElement.cxx:510-517`), and the
stored code is 501 + 20 = **521**. The three pointer classes that do override
it, at `root/core/meta/inc/TStreamerElement.h:223`, `:348` and `:370`, are the
reason codes 40–59 (§4) and the object pointers of §7.2 never gain `kOffsetL`.

Both read paths and the writer handle 521 as a `kStreamLoop`
(`root/io/io/src/TStreamerInfoReadBuffer.cxx:1467`,
`root/io/io/src/TStreamerInfoActions.cxx:3723`,
`root/io/io/src/TStreamerInfoWriteBuffer.cxx:689`). The whole array shares one
frame: the loop over its `fArrayLength` blocks runs between one `ReadVersion`
and one `CheckByteCount`
(`root/io/io/src/TStreamerInfoReadBuffer.cxx:1505`, `:1523`, `:1695`):

```
bc  ver
for each of fArrayLength blocks:  c objects, or c object slots if
                                  fTypeName contains "**" (§8.3)
```

This is the 501 layout with `fArrayLength` blocks instead of one; for 521
`fArrayLength` is the fixed extent `d`, always positive (§11 invariant 4).

Every block has the same length `c`, because one object has one counter.

> Byte-verified on `root/roottest/root/io/vararyobj/varyingArray_51508.root`
> (ROOT 5.15/08). Branch `A.fFixedTable[5]` holds a `B *fFixedTable[5]; //[fN]`,
> and its entry 0 is 642 bytes: the frame `40 00 02 7e 00 05`, then 15 framed
> `B` objects, `Entry1` to `Entry15`, which is 5 blocks of `fN` = 3. ROOT 6.40.04
> still writes the code: a compiled class with `P *fFix[2]; //[fN]` records a
> `TStreamerLoop` with `fType` 521 and `fArrayLength` 2. No fixture has one yet.

### 8.3 Before 5.16/00 a loop of pointers held bare objects

The payload of a `Cls **m; //[n]` loop, 501 or 521, depends on the version of
the file being read. Both read paths take it from the buffer's file, the raw
header `fVersion` (`root/io/io/src/TFile.cxx:734`; a basket's buffer has its
file as parent, `root/tree/tree/src/TBasket.cxx:262`):

| File `fVersion` | `Cls *m; //[n]` | `Cls **m; //[n]` |
|---|---|---|
| above 51508 | *c* framed objects | *c* object slots |
| 51508 or below | *c* framed objects | ***c* framed objects**, with no class record |

The first row is `root/io/io/src/TStreamerInfoReadBuffer.cxx:1506-1592`, which
reads the slots with `ReadFastArray` of `void**`; the second is `:1593-1694`,
which calls the class's `Streamer` once per object. The action-based reader
branches the same way (`root/io/io/src/TStreamerInfoActions.cxx:1961-1971`).
Object slots, which allow a derived class per element, arrived with root commit
`556a8af3e3d` (2007-06-16), first in 5.16/00. Its message says the switch is
keyed on the file version, so a 5.15/09 development build from before the
commit wrote the old layout under a version the new rule reads as slots, and
nothing in such a file tells the two apart.

The test is on the raw `fVersion`, which carries the 1000000 flag in a large
file ([File header §3](../01-container/FileHeader.md#3-fversion-and-the-large-file-flag)),
so ROOT would read a pre-5.16/00 file past 2 GB with the new rule. No such file
is known.

> Byte-verified on `varyingArray_51508.root`, whose `fVersion` is 51508. Entry 0
> of `A.fPtrTable`, a `B **fPtrTable; //[fN]`, is 131 bytes: the frame
> `40 00 00 7f 00 05`, then `40 00 00 25 00 01 40 00 00 13 00 01 …`, a framed
> `B` named `Dopey` with `fX` 247 and no `kNewClassTag` before it. Its
> `A.fFixedPtrTable[5]` likewise holds 15 bare objects.
>
> A byte-span check alone does not catch a reader that reads these as slots.
> Read as a slot, each bare object is a byte count followed by an object
> reference, its version word and the next two bytes taken as the tag
> ([Buffer framing §6.1](Buffer.md#61-object-references)). A slot reader skips
> it by that byte count, so the span still matches. Only decoding the object's
> members tells the readings apart.

> **ROOT 6.36 and later write default objects into such a file.** The
> action-based writer's branch for a file at 51508 or below calls
> `ReadStreamerLoopStatic`, a read function, where `WriteStreamerLoopStatic`
> exists beside it and is never called
> (`root/io/io/src/TStreamerInfoActions.cxx:1699-1708`, `:1625`, `:1815`). Given
> a writing buffer, that function deletes the member's array, allocates `c` new
> default-constructed objects in its place, and hands each to the class's
> `Streamer`, which writes it because the buffer is writing
> (`root/io/io/src/TStreamerInfoActions.cxx:1846-1922`). The older
> `WriteBufferAux` path writes the bare objects as the table says
> (`root/io/io/src/TStreamerInfoWriteBuffer.cxx:758-797`), and so did the
> action until root commit `1755b9c020f` (2024-11-15) moved its loop into the
> collection loopers and called the wrong function. 6.36.00 is the first release
> with it.
> A file opened for update keeps the `fVersion` in its header
> (`root/io/io/src/TFile.cxx:734`), so the branch is reached by writing such a
> member into a pre-5.16/00 file.
>
> Measured with ROOT 6.40.04: `varyingArray_51508.root` opened in `UPDATE` and
> given a new `A` (all four loop members, `fN` 3, every `B` named and valued)
> gets a 1340-byte record whose loops are well formed in the old layout, frame
> `40 00 00 6e 00 0a` and then framed `B` objects with no class tag, but every
> `B` is `B()`: an empty name, `fX` 10 (`00 00 00 0a`) and `fY` 20.0
> (`40 34 00 00 00 00 00 00`). No message is printed, the caller's object is
> overwritten with the same defaults in memory, and ROOT reads the record back
> without complaint. Written to a new file instead, the same object round-trips.
> **A reader cannot detect this**: the bytes are a valid record of default
> objects, and the header's `fVersion` stays 51508 after the update.

## 9. `kSTL` (300) and `kSTLstring` (365) — framing only

The contents belong in [Collections](Collections.md). The framing is:

```
bc  ver
```

read with the element's class known
(`root/io/io/src/TStreamerInfoReadBuffer.cxx:1151`,
`root/io/io/src/TStreamerInfoReadBuffer.cxx:1255`).

**The member-wise flag is in that version word**: `kStreamedMemberWise`
(`0x4000`), as described in
[Buffer framing §3.1](Buffer.md#31-kbytecountvmask-and-kstreamedmemberwise-are-the-same-number).
When it is set, a second version word, for the value class, follows from
`TStreamerInfo` version 8 for a collection (`kSTL`,
`root/io/io/src/TStreamerInfoReadBuffer.cxx:1273`) and from version 9 for a
pointer to one (`kSTLp`, `root/io/io/src/TStreamerInfoReadBuffer.cxx:1168`); the
two thresholds differ ([Collections §6](Collections.md#6-older-files)). When it is clear, the
collection is written object-wise and `ver` is the writer's `TStreamerInfo` class
version (§8.1).

The stored `fType` is 500, and `fSTLtype` and `fCtype` are the element's trailing
members.

## 10. Reading

Given a streamer info and a buffer positioned at an object's first content byte:

1. Iterate the elements in order.
2. Do not skip an element because of its `fBits`. ROOT's read loop skips
   `kWrite` elements (`root/io/io/src/TStreamerInfoReadBuffer.cxx:791`), but that
   bit marks an in-memory copy, and one in a file would be the member's only
   element ([Streamer-driven reading §3](StreamerDriven.md#3-the-element-loop)).
3. For each element, consume the bytes its code specifies, per §2 to §9. Retain
   the value of every member of code 3, 6 or 13 for later `kOffsetP` and
   `kStreamLoop` members: a counter is not always marked `kCounter` (§2.1).
4. For a code the reader does not implement, seek to the end of the enclosing byte
   count ([Buffer framing §2.1](Buffer.md#21-a-byte-count-is-authoritative)).
   Most nested objects have one, and each is a resynchronisation point; 65, 66
   and 70 do not (§7), nor does an object of a class whose `Streamer` writes
   none (§6), so the reader must implement those.
5. At the end, seek to the object's own byte-count end regardless of how much was
   consumed.

A member present on file but absent in the reader's target is consumed and
discarded; a member absent on file is left at its default. ROOT implements those
two as separate skip and convert paths, but they change no bytes.

> Step 4 lets a reader get past an unknown class, and step 5 lets it recover when
> the bytes consumed disagree with the byte count. A reader that omits either will
> fail on files ROOT reads without complaint.

## 11. Invariants

1. Every element's `fType` is in the on-disk set of §1.
2. No element has `fType` in the `kSkip`, `kConv`, `kCache` or `kArtificial`
   families, or equal to 71, 300 or 365.
3. `fType` **500** belongs to a `TStreamerSTL` or a `TStreamerSTLstring`, and
   **501** and **521** to a `TStreamerLoop`, the counted pointer to objects of
   §8 and its fixed-array form (§8.2). Measured over `data/` and both corpora:
   1264, 226 and 13 elements, with no other element class carrying any of these
   codes; all 13 `TStreamerLoop` elements there are 501. `root/roottest/` adds
   13 more, 11 at 501 and 2 at 521, both of those in `varyingArray_51508.root`.
   The 18 elements that carry 300 instead are all `TStreamerSTL`, and all
   written by g4tools.
4. `fArrayLength` is the **fixed** extent and nothing else, so it is positive for
   every `kOffsetL` form: a basic code in `[20, 39]`, the object codes 81, 82,
   85, 86 and 87 (§7), and 521 (§8.2). It is **0** for 501 and for a scalar
   `kOffsetP` code in `[40, 59]`, whose length is a counter's value at read time;
   a fixed array of counted pointers, `Int_t *m[2]; //[n]`, keeps its `[40, 59]`
   code with no `kOffsetL` and carries its extent here (§4,
   `root/core/meta/src/TStreamerElement.cxx:1022-1025`). On a
   `TStreamerSTL` it is the number of collections in the frame, 0 for one
   (`Collections.md` §11.1): code 500 carries no `kOffsetL` on disk, which ROOT
   adds only when reading (`root/core/meta/src/TStreamerElement.cxx:2126-2128`).
   It is 0 for a scalar, with one exception: an object-pointer code (63, 64, 68 or 69)
   represents a fixed array as `fArrayLength > 1` with **no** `kOffsetL` added
   (§7), so those have an extent while looking scalar, as a counted pointer
   does. Measured over `data/` and both corpora: 651
   basic `kOffsetL` elements, all positive; 2229 `kOffsetP` elements, all 0; and of the
   28 856 remaining, exactly one with an extent, `ElementZoo.fPtrArr`, an
   `EPoint*[2]` in `serialization/element-types`. The two 521 elements of
   `varyingArray_51508.root` have `fArrayLength` 5. The fixed array of counted
   pointers was not among them; `serialization/counted-pointer-array`, added
   after that measurement, has the one `[40, 59]` element with `fArrayLength` 2.
5. An element with `fType` in `[40, 59]` is a `TStreamerBasicPointer` and names a
   counter in `fCountName`.
6. An element with `fType` -1 is a `TStreamerBase` named `TObject`.
7. An element with `fType` 66 or 67 is a `TStreamerBase`, or a member whose type is
   exactly `TObject` or `TNamed`.
8. `kHasRange` is set only on an element whose `fType` is 9 or 19, modulo
   `kOffsetL` and `kOffsetP`.

Invariants 1 and 2 hold on every ROOT-written file available, from ROOT 3.04 on.
Until 2026-09-23 §1 left out 521, and invariant 1 failed on the two elements of
`varyingArray_51508.root` that carry it. A third-party writer may break them:
g4tools stores 300, the real STL code, where ROOT stores 500
([Streamer information §10.1](StreamerInfo.md#101-where-the-stored-code-is-not-500)).
No release writes 365 as an `fType`: `TStreamerSTLstring`'s constructor sets
`kSTL` (or `kSTLp` for a pointer) and puts 365 in `fSTLtype` and `fCtype`
(`root/core/meta/src/TStreamerElement.cxx:2186-2194`).

## 12. Errata

Against `root/io/doc/TFile/streamerinfo.md`, which documents release 3.02.06:

| # | Claim | Actually |
|---|---|---|
| 1 | The type list omits codes 7, 9, 10, 16, 17, 18, 19 | `kCharStar`, `kDouble32`, `kLegacyChar`, `kLong64`, `kULong64`, `kBool` and `kFloat16` all exist, and all but 10 are routine (§1) |
| 2 | The list omits 68, 69, 70, 71 | `kAnyp` and `kAnyP` are very common: any pointer to a non-`TObject` class (§7) |
| 3 | "Arrays: 20 + fType of array element", with no exceptions | `kOffsetL` is not added for counted pointers or for object pointers, and for 65/66/67 the array form gains a byte count and a version word the scalar form does not have (§4, §7.2) |
| 4 | "500: an STL string or container", listed beside 501 with no note | The value is right but the meaning is not: a reader must discard the stored 500 and recompute the real code, and 500 is also the genuine custom-streamer code (§8) |
| 5 | "0: base class (other than TObject or TNamed)", without saying what those two use | A `TObject` base is 66 and a `TNamed` base is 67 (§6) |
| 6 | — | `fType` of -1 is legal and means "consume nothing" (§6) |
| 7 | `fSize` is "size of built in type or of pointer to built in type, 0 otherwise" | It is non-zero for every element class and is the writer's `sizeof` (§2) |
| 8 | "4: long" and "14: unsigned long" with no width given | Always 8 bytes on disk (§2) |
| 9 | "6: an array dimension (counter)" | Correct, but nothing says the counter's value is the only source of length for the members naming it, and that no length is ever written for them (§2.1, §4) |
| 10 | — | Nothing describes `kDouble32`/`kFloat16` at all: that their width is 3 or 4 bytes, that it depends on parsing the comment string, or that a `Double32_t` annotated `[0,0,15]` silently degrades to a plain float while a `Float16_t` does not (§5.3) |
| 11 | — | Nothing distinguishes `->` from an ordinary pointer, though the byte layouts differ completely (§7) |
| 12 | *This document, until 2026-09-23*: ROOT 4 wrote 300 for an STL element, and wrote a `TArray` counter as 3 | Both came from two files written by g4tools, whose headers claim ROOT 4.00/00. Every ROOT-written file available stores 500 there, and 6 or 13 for a counter (§2.1, §11) |
| 13 | *This document, until 2026-09-23*: 521 was not in the on-disk set, and 501 was the only `TStreamerLoop` code | `T *m[d]; //[n]` is stored as 521, `kStreamLoop + kOffsetL`, and ROOT 6.40.04 still writes it (§8.2) |
| 14 | — | Nothing states that a `T **m; //[n]` loop in a file before 5.16/00 holds bare objects rather than object slots (§8.3) |
| 15 | — | **A ROOT bug that loses data.** Since 6.36.00, writing an object with a `kStreamLoop` member into a file whose header `fVersion` is 51508 or below, which means updating a pre-5.16/00 file, writes `c` default-constructed objects in place of the member's contents and resets them in memory too, with no message, because the write action calls `ReadStreamerLoopStatic` (§8.3). The record is well formed; nothing in it shows the loss |

## 13. Reference files

| Case | Exercises |
|---|---|
| `serialization/basic-types` | Every fixed-width scalar, codes 1–18 |
| `serialization/arrays` | `kCounter`, `kOffsetL` including two dimensions, and `kOffsetP` both present and absent |
| `serialization/objects` | 62, 64, 65, 69, and a null pointer |
| `serialization/pointer-forms` | 68 versus 69 by comment alone, and 65 versus 85 |
| `serialization/double32` | All three quantised encodings and the `nbits >= 15` cliff |
| `serialization/streamer-info` | The element records that carry these codes, and `fType` 500 on a collection |
| `serialization/version-zero` | `kBase` with a byte count, and code 66 without one |
| `serialization/element-types` | 7 including a null, 501 in all three forms, 81 and 82, and 69 with `fArrayLength` 2 |
| `serialization/counted-pointer-array` | 43 with `fArrayLength` 2 and no `kOffsetL` beside a scalar 43, and the one flag byte before both runs (§4, §11 invariant 4) |
| `ttree/split-tbits` | A counter left at 13 (§2.1), and code 15 on a split `fBits` column (§2.3) |

`kBits` (15) is covered from the `TTree` side rather than here. A split branch
turns a `TObject` base into `fUniqueID` and `fBits` sub-branches whose elements
have code 15, as in `ttree/split-bitset` and `ttree/split-double32`. The encoding
itself, `fBits` plus a `pidf` when `kIsReferenced` is set, is asserted through the
`TObject` base in eleven cases, `serialization/references` among them.

`kAnyPnoVT` (70) has no fixture because it has no producer (§7.3).

521 (§8.2) and the pre-5.16/00 loop of pointers (§8.3) have no fixture either.
Both are in `varyingArray_51508.root` of `root/roottest/`, where
`tools/check_invariants.py` decodes them.
