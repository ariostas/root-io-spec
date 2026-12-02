// Compiled by gen/common/aclic.C before gen.C is loaded; see gen/common/README.md.
// A dictionary is needed for the //[fN] annotation on a fixed array of pointers.
#ifndef COUNTED_POINTER_ARRAY_CLASSES_H
#define COUNTED_POINTER_ARRAY_CLASSES_H

#include "Rtypes.h"

/// A fixed array of counted basic pointers, next to a scalar one for contrast.
class CountedPtrArray {
public:
   Int_t  fN = 0;        ///< 6   kCounter for fPair and fOne
   Int_t *fPair[2];      ///<[fN] 43 kOffsetP + kInt, fArrayLength 2, no kOffsetL
   Int_t *fOne;          ///<[fN] 43 kOffsetP + kInt, fArrayLength 0
   Int_t  fTail = 0;     ///< a marker after the counted members

   CountedPtrArray() : fOne(nullptr)
   {
      fPair[0] = nullptr;
      fPair[1] = nullptr;
   }

   ClassDef(CountedPtrArray, 1)
};

#endif
