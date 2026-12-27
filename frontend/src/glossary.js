// Plain-English help for people who do not work in finance.
// Every word of GST jargon shown in the app has an entry here.

export const GLOSSARY = {
  gst: {
    term: 'GST',
    full: 'Goods and Services Tax',
    text: "India's tax on the sale of goods and services. The seller adds it to the bill and pays it to the government.",
  },
  gstin: {
    term: 'GSTIN',
    full: 'GST Identification Number',
    text: 'The 15-character GST registration number of a business. The first 2 digits are its state code, the next 10 are its PAN, and the last character is a check that catches typing mistakes.',
  },
  gstr2b: {
    term: 'GSTR-2B',
    full: 'Monthly purchase statement from the GST portal',
    text: "Lists every purchase invoice that your suppliers reported for you in a month. It is the government's record of your purchases.",
  },
  gstr1: {
    term: 'GSTR-1',
    full: "Supplier's sales return",
    text: 'The return a supplier files to report their sales. What they report there flows into your GSTR-2B.',
  },
  itc: {
    term: 'ITC',
    full: 'Input Tax Credit',
    text: 'GST you paid on purchases, which you can subtract from the GST you owe on your own sales. It can be claimed only for invoices that appear in your GSTR-2B.',
  },
  itcInBooks: {
    term: 'Credit in your books',
    full: 'ITC in books',
    text: 'The total GST on all the purchase invoices you uploaded.',
  },
  safeToClaim: {
    term: 'Safe to claim',
    text: 'Tax credit from invoices that match GSTR-2B and passed every check.',
  },
  itcAtRisk: {
    term: 'Credit at risk',
    full: 'ITC at risk',
    text: 'Tax credit to hold back for now, because the invoice has a problem that must be fixed first.',
  },
  unclaimed: {
    term: 'Unclaimed credit',
    full: 'Unclaimed ITC',
    text: 'Tax credit shown in your GSTR-2B for invoices that are not in your books yet. Record those invoices to claim it.',
  },
  taxable: {
    term: 'Taxable value',
    text: 'The invoice amount before GST is added.',
  },
  gstAmount: {
    term: 'GST',
    full: 'Tax charged on the invoice',
    text: 'The GST amount on the invoice: CGST + SGST for a supplier in your state, or IGST for a supplier in another state.',
  },
  cgstSgst: {
    term: 'CGST + SGST',
    full: 'Central GST + State GST',
    text: 'Charged together, in two equal halves, when the seller and the buyer are in the same state.',
  },
  igst: {
    term: 'IGST',
    full: 'Integrated GST',
    text: 'Charged instead of CGST + SGST when the seller and the buyer are in different states.',
  },
  books: {
    term: 'Books',
    text: 'Your own record of purchases. Here, that means the invoice PDFs you uploaded.',
  },
  reconciliation: {
    term: 'Reconciliation',
    text: 'Comparing your books with GSTR-2B, invoice by invoice, to find what is missing or different.',
  },
  period: {
    term: 'Return period',
    text: 'The month that the GSTR-2B statement covers.',
  },
}

// What each result means, what to do about it, and who has to act.
export const STATUS_INFO = {
  MATCHED: {
    label: 'Matched',
    tone: 'good',
    meaning: 'Your invoice agrees with what the supplier reported in GSTR-2B, and every check passed.',
    action: 'Nothing to do. This tax credit is safe to claim.',
    owner: null,
    credit: 'Safe to claim',
  },
  DATE_MISMATCH: {
    label: 'Date mismatch',
    tone: 'warning',
    meaning: 'The amounts agree, but the invoice date is different from the date in GSTR-2B.',
    action: 'Check the date in your books and confirm the right one with the supplier.',
    owner: 'You and the supplier',
    credit: 'Not held back',
  },
  AMOUNT_MISMATCH: {
    label: 'Amount mismatch',
    tone: 'serious',
    meaning: 'The amounts on your invoice are different from what the supplier reported in GSTR-2B.',
    action: 'Ask the supplier to correct their GSTR-1, or fix your books if the mistake is on your side.',
    owner: 'Supplier',
    credit: 'The extra tax is at risk',
  },
  INVALID_GSTIN: {
    label: 'Invalid GSTIN',
    tone: 'critical',
    meaning: "The supplier's GST number on the invoice is not valid. Usually one character was typed wrongly.",
    action: 'Ask the supplier for a corrected invoice that shows their right GST number.',
    owner: 'Supplier',
    credit: 'At risk',
  },
  TAX_CALCULATION_ERROR: {
    label: 'Tax calculation error',
    tone: 'critical',
    meaning: 'The tax on the invoice is not equal to the taxable value multiplied by the tax rate.',
    action: 'Ask the supplier for a corrected invoice, or a credit or debit note.',
    owner: 'Supplier',
    credit: 'At risk',
  },
  WRONG_TAX_TYPE: {
    label: 'Wrong tax type',
    tone: 'critical',
    meaning: 'The wrong kind of GST was charged. A supplier in another state must charge IGST; a supplier in your state must charge CGST + SGST.',
    action: 'Ask the supplier to reissue the invoice with the correct type of tax.',
    owner: 'Supplier',
    credit: 'At risk',
  },
  MISSING_IN_2B: {
    label: 'Missing in GSTR-2B',
    tone: 'critical',
    meaning: 'Your supplier has not reported this invoice on the GST portal, so it is not in your GSTR-2B.',
    action: 'Ask the supplier to report it in their GSTR-1. You can claim the credit once it appears in GSTR-2B.',
    owner: 'Supplier',
    credit: 'At risk',
  },
  MISSING_IN_BOOKS: {
    label: 'Missing in books',
    tone: 'neutral',
    meaning: 'The supplier reported this invoice in GSTR-2B, but it is not in your books.',
    action: 'Find this invoice and record it in your books, so you can claim its credit.',
    owner: 'You',
    credit: 'Unclaimed',
  },
  EXTRACTION_FAILED: {
    label: "Couldn't read PDF",
    tone: 'critical',
    meaning: 'The AI could not read this invoice reliably, so it was not checked.',
    action: 'Check this invoice by hand, or upload a clearer, text-based PDF.',
    owner: 'You',
    credit: 'Not checked',
  },
}

const RUN_AND_EMAIL_STATUS = {
  PENDING: { label: 'Queued', tone: 'neutral' },
  PROCESSING: { label: 'Working on it', tone: 'info' },
  AWAITING_REVIEW: { label: 'Check the invoices', tone: 'warning' },
  AWAITING_APPROVAL: { label: 'Needs your approval', tone: 'warning' },
  COMPLETED: { label: 'Completed', tone: 'good' },
  FAILED: { label: 'Failed', tone: 'critical' },
  DRAFT: { label: 'Draft', tone: 'neutral' },
  APPROVED: { label: 'Approved', tone: 'good' },
}

// The agent is still working while a run is in one of these.
export const ACTIVE_RUN = new Set(['PENDING', 'PROCESSING'])

export function statusInfo(code) {
  return STATUS_INFO[code] || RUN_AND_EMAIL_STATUS[code] || {
    label: String(code || 'Unknown').replaceAll('_', ' ').toLowerCase().replace(/^\w/, (c) => c.toUpperCase()),
    tone: 'neutral',
  }
}

// Most urgent first; used to order filters and results.
const TONE_RANK = { critical: 0, serious: 1, warning: 2, neutral: 3, info: 4, good: 5 }
export const severityRank = (code) => TONE_RANK[statusInfo(code).tone] ?? 6

// GST state codes: the first two digits of every GSTIN.
export const STATE_NAMES = {
  '01': 'Jammu and Kashmir', '02': 'Himachal Pradesh', '03': 'Punjab', '04': 'Chandigarh',
  '05': 'Uttarakhand', '06': 'Haryana', '07': 'Delhi', '08': 'Rajasthan', '09': 'Uttar Pradesh',
  10: 'Bihar', 11: 'Sikkim', 12: 'Arunachal Pradesh', 13: 'Nagaland', 14: 'Manipur', 15: 'Mizoram',
  16: 'Tripura', 17: 'Meghalaya', 18: 'Assam', 19: 'West Bengal', 20: 'Jharkhand', 21: 'Odisha',
  22: 'Chhattisgarh', 23: 'Madhya Pradesh', 24: 'Gujarat', 25: 'Daman and Diu',
  26: 'Dadra and Nagar Haveli and Daman and Diu', 27: 'Maharashtra', 28: 'Andhra Pradesh (old)',
  29: 'Karnataka', 30: 'Goa', 31: 'Lakshadweep', 32: 'Kerala', 33: 'Tamil Nadu', 34: 'Puducherry',
  35: 'Andaman and Nicobar Islands', 36: 'Telangana', 37: 'Andhra Pradesh', 38: 'Ladakh',
  97: 'Other territory', 99: 'Centre jurisdiction',
}

export const stateOf = (gstin) => (gstin && gstin.length >= 2 ? STATE_NAMES[gstin.slice(0, 2)] || null : null)

// The parts of a GSTIN, used to space it out and to explain it.
export const GSTIN_PARTS = [
  { start: 0, end: 2, name: 'State code', text: 'Where the business is registered.' },
  { start: 2, end: 12, name: 'PAN', text: "The business's Permanent Account Number." },
  { start: 12, end: 13, name: 'Entity number', text: 'Which registration this is, for the same PAN in the same state.' },
  { start: 13, end: 14, name: 'Default letter', text: 'Always Z for now.' },
  { start: 14, end: 15, name: 'Check character', text: 'Calculated from the other 14. A typo makes it fail.' },
]
