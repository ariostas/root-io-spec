/// The three column types narrower than a byte: Bit, Real32Trunc, Real32Quant.
///
/// Ten entries, so the Bit page's element count is not a multiple of 8 and its
/// last byte has six unused bits. Compression is off, so each page is raw.
/// NOTES.md 10 says how the three are packed; the case.toml asserts it.
void gen(const char *out)
{
   auto model = ROOT::RNTupleModel::Create();
   auto fBit = model->MakeField<bool>("fBit");

   auto trunc = std::make_unique<ROOT::RField<float>>("fTrunc");
   trunc->SetTruncated(12);
   model->AddField(std::move(trunc));

   auto quant = std::make_unique<ROOT::RField<float>>("fQuant");
   quant->SetQuantized(-1.0, 1.0, 3);
   model->AddField(std::move(quant));

   ROOT::RNTupleWriteOptions opts;
   opts.SetCompression(0);
   auto writer = ROOT::RNTupleWriter::Recreate(std::move(model), "packed", out, opts);

   auto &entry = writer->GetModel().GetDefaultEntry();
   auto fTrunc = entry.GetPtr<float>("fTrunc");
   auto fQuant = entry.GetPtr<float>("fQuant");

   const bool bits[10] = {1, 0, 1, 0, 1, 1, 0, 1, 0, 1};
   const float tv[10] = {1.0f, -2.5f, 3.14159f, 0.1f, 100.f, -0.0f, 1e-3f, 7.f, 8.f, 9.f};
   const float qv[10] = {-1.f, 1.f, 0.f, 0.5f, -0.5f, 0.3f, 0.9f, -0.9f, 0.142857f, 0.07f};
   for (int i = 0; i < 10; ++i) {
      *fBit = bits[i];
      *fTrunc = tv[i];
      *fQuant = qv[i];
      writer->Fill();
   }
}
