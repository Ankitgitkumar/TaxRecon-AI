# Invoice date differences between books and GSTR-2B

Summary for learning, not legal advice. Verify on cbic-gst.gov.in.

## Why dates matter
The invoice date is a required field under Rule 46. It decides the financial year an invoice belongs
to, which in turn decides the Section 16(4) time limit for ITC and the Section 37(3) limit for the
supplier's corrections.

## Typical causes
A DATE_MISMATCH usually comes from a typing error in the supplier's GSTR-1 or in the buyer's books.
When the amounts and GSTIN match, ITC is usually not at risk, which is why this tool reports zero ITC
at risk for a date-only mismatch, but the record should still be corrected.

## What to do
Confirm the date printed on the invoice. If the supplier's GSTR-1 is wrong, ask them to amend it; if
the books are wrong, correct the purchase register.
