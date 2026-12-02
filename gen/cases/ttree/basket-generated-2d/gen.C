/// kGenerateOffsetMap on a counted leaf with a fixed inner dimension, a[n][3]/F.
///
/// The leaf has a fLeafCount, so CanGenerateOffsetArray says yes, the basket
/// gets flag 80 and no entry-offset array, and a reader must regenerate the
/// offsets. Each entry holds fLen x n = 3n floats, but ROOT's recurrence in
/// TLeaf::GenerateOffsetArrayBase steps by fLenType x n, without fLen, so ROOT
/// reads entries 1 and 2 of this file from the wrong place. TBasket.md 5.2.1.
///
/// Otherwise the same tree as ttree/basket-iofeatures: three entries with n =
/// 1, 2, 3, so the two files differ only in the inner dimension.
void gen(const char *out)
{
   TFile f(out, "RECREATE", "generated offset map, fixed inner dimension", 0);

   TTree t("t", "a tree");
   ROOT::TIOFeatures features;
   features.Set(ROOT::Experimental::EIOFeatures::kGenerateOffsetMap);
   t.SetIOFeatures(features);

   Int_t n;
   Float_t a[3][3];
   t.Branch("n", &n, "n/I");
   t.Branch("a", a, "a[n][3]/F");

   // a[j][k] = 10 i + j + 0.25 k: entry, row and column readable from the value
   for (int i = 0; i < 3; ++i) {
      n = i + 1;
      for (int j = 0; j < n; ++j)
         for (int k = 0; k < 3; ++k)
            a[j][k] = 10.f * i + j + 0.25f * k;
      t.Fill();
   }

   t.Write();
   f.Close();
}
