/// A fixed array of counted basic pointers, `Int_t *fPair[2]; //[fN]`.
///
/// TStreamerBasicPointer::SetArrayDim does not add kOffsetL, so the element
/// keeps code 43 and carries its extent in fArrayLength. The payload is one
/// flag byte for the whole array, then fN values per pointer.
void gen(const char *out)
{
   TFile f(out, "RECREATE", "a fixed array of counted pointers", 0);

   CountedPtrArray c;
   c.fN = 3;
   c.fPair[0] = new Int_t[3]{0x0a0a0a01, 0x0a0a0a02, 0x0a0a0a03};
   c.fPair[1] = new Int_t[3]{0x0b0b0b01, 0x0b0b0b02, 0x0b0b0b03};
   c.fOne = new Int_t[3]{0x0c0c0c01, 0x0c0c0c02, 0x0c0c0c03};
   c.fTail = 0x7e7e7e7e;

   f.WriteObject(&c, "c");
   f.Close();
}
