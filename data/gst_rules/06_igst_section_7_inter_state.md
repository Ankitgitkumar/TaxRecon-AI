# Section 7 IGST Act: inter-state supply attracts IGST

Summary for learning, not legal advice. Verify on cbic-gst.gov.in.

## What the rule says
Section 7 of the IGST Act treats a supply of goods or services as an inter-state supply when the
location of the supplier and the place of supply are in different states or union territories.
Integrated tax (IGST) is levied on inter-state supplies.

## How this reconciliation checks it
This tool compares the state code in the supplier's GSTIN with the buyer's state code as a simple
proxy for the place of supply. If they differ, it expects only IGST on the invoice. CGST and SGST
on such an invoice are flagged as WRONG_TAX_TYPE. (The true test is the place of supply, which for
goods is usually where the movement of goods ends, so special cases should be checked manually.)

## What to do
Ask the supplier to issue a corrected invoice charging IGST and to report it correctly in GSTR-1.
