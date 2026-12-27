# GSTIN structure and checksum

Summary for learning, not legal advice. Verify on cbic-gst.gov.in.

## Structure
A GSTIN (Goods and Services Tax Identification Number) has 15 characters:
the first 2 digits are the state code; the next 10 characters are the holder's PAN; the 13th character
is the entity number for registrations under the same PAN in a state; the 14th character is 'Z' by
default; the 15th character is a check character calculated from the first 14.

## Checksum
The 15th character is computed with a mod-36 algorithm over the first 14 characters. If any single
character is mistyped, the check character no longer matches, so a GSTIN that fails the checksum is
almost certainly a typing error on the invoice.

## What to do with an invalid GSTIN
Verify the supplier's GSTIN on the GST portal (Search Taxpayer). If GSTR-2B shows the same invoice
number under a very similar valid GSTIN, the printed GSTIN is probably a typo and the supplier should
issue a corrected invoice.
