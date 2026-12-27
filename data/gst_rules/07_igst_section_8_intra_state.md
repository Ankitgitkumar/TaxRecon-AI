# Section 8 IGST Act: intra-state supply attracts CGST + SGST

Summary for learning, not legal advice. Verify on cbic-gst.gov.in.

## What the rule says
Section 8 of the IGST Act treats a supply as intra-state when the location of the supplier and the
place of supply are in the same state or union territory. Intra-state supplies attract central tax
(CGST) and state tax (SGST) or union territory tax (UTGST), normally in equal halves of the total rate.

## How this reconciliation checks it
When the supplier's GSTIN state code equals the buyer's state code, the tool expects equal CGST and
SGST and no IGST. IGST on such an invoice, or unequal CGST and SGST, is flagged as WRONG_TAX_TYPE.

## What to do
Ask the supplier to correct the invoice so the tax is split into CGST and SGST.
