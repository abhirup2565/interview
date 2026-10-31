/** Fictional records for checking the DataTable layout. Not connected to any API. */
export interface DemoRecord {
  id: string
  reference: string
  name: string
  category: string
  amount: number
  currency: 'INR' | 'USD' | 'EUR'
  /** ISO 8601 date (YYYY-MM-DD). null = not set; may also be invalid on purpose. */
  createdAt: string | null
  owner: string | null
  status: 'Approved' | 'Pending' | 'Rejected' | 'Draft' | 'Submitted'
}

/** Hand-written records with deliberate edge cases (long text, nulls, invalid date, refund). */
const handcraftedRecords: DemoRecord[] = [
  {
    id: 'rec-001',
    reference: 'REQ-1001',
    name: 'Laptops for new engineering hires',
    category: 'Hardware',
    amount: 1845000,
    currency: 'INR',
    createdAt: '2026-01-14',
    owner: 'Priya Raman',
    status: 'Approved',
  },
  {
    id: 'rec-002',
    reference: 'REQ-1002',
    name: 'Office chairs',
    category: 'Furniture',
    amount: 96500,
    currency: 'INR',
    createdAt: '2026-01-21',
    owner: 'Arjun Mehta',
    status: 'Pending',
  },
  {
    id: 'rec-003',
    reference: 'SVC-2026-00045-RENEWAL',
    name: 'Annual renewal of the applicant tracking system licence, including premium support and two additional recruiter seats for the Bengaluru and Pune offices',
    category: 'Software',
    amount: 24000,
    currency: 'USD',
    createdAt: '2026-02-02',
    owner: 'Fatima Sheikh',
    status: 'Approved',
  },
  {
    id: 'rec-004',
    reference: 'TRV-77',
    name: 'Campus hiring drive travel',
    category: 'Travel',
    amount: 142300.5,
    currency: 'INR',
    createdAt: '2026-02-11',
    owner: null,
    status: 'Draft',
  },
  {
    id: 'rec-005',
    reference: 'REQ-1005',
    name: 'Background verification services',
    category: 'Services',
    amount: 58000,
    currency: 'INR',
    createdAt: '2026-02-19',
    owner: 'Kavya Nair',
    status: 'Rejected',
  },
  {
    id: 'rec-006',
    reference: 'EVT-3',
    name: 'Leadership offsite venue',
    category: 'Events',
    amount: 7250000,
    currency: 'INR',
    createdAt: '2026-03-03',
    owner: 'Rohan Gupta',
    status: 'Pending',
  },
  {
    id: 'rec-007',
    reference: 'REQ-1007',
    name: 'Monitors (27-inch) for design team',
    category: 'Hardware',
    amount: 312000,
    currency: 'INR',
    createdAt: null,
    owner: 'Priya Raman',
    status: 'Draft',
  },
  {
    id: 'rec-008',
    reference: 'SUB-ENG-2026-Q2',
    name: 'Online interview platform subscription',
    category: 'Software',
    amount: 4800,
    currency: 'EUR',
    createdAt: '2026-03-28',
    owner: 'Daniel Fernandes',
    status: 'Approved',
  },
  {
    id: 'rec-009',
    reference: 'REQ-1009',
    name: 'Standing desks',
    category: 'Furniture',
    amount: 0,
    currency: 'INR',
    createdAt: '2026-04-06',
    owner: 'Arjun Mehta',
    status: 'Rejected',
  },
  {
    id: 'rec-010',
    reference: 'TRN-12',
    name: 'Interviewer training workshop for hiring managers across all business units',
    category: 'Training',
    amount: 185000,
    currency: 'INR',
    createdAt: '2026-04-15',
    owner: 'Sneha Kulkarni',
    status: 'Approved',
  },
  {
    id: 'rec-011',
    reference: 'REQ-1011',
    name: 'Job board premium listings',
    category: 'Marketing',
    amount: 99999.99,
    currency: 'INR',
    createdAt: 'not-a-date',
    owner: 'Fatima Sheikh',
    status: 'Submitted',
  },
  {
    id: 'rec-012',
    reference: 'X1',
    name: 'Pantry supplies',
    category: 'Facilities',
    amount: 12450,
    currency: 'INR',
    createdAt: '2026-05-02',
    owner: 'Vikram Singh Rathore',
    status: 'Approved',
  },
  {
    id: 'rec-013',
    reference: 'REQ-1013',
    name: 'Relocation support for senior hires',
    category: 'Services',
    amount: 1250000,
    currency: 'INR',
    createdAt: '2026-05-18',
    owner: null,
    status: 'Submitted',
  },
  {
    id: 'rec-014',
    reference: 'REQ-1014',
    name: 'Ergonomic keyboards and mice',
    category: 'Hardware',
    amount: 68900,
    currency: 'INR',
    createdAt: '2026-06-01',
    owner: 'Kavya Nair',
    status: 'Draft',
  },
  {
    id: 'rec-015',
    reference: 'CRN-0042',
    name: 'Refund: cancelled offsite venue deposit',
    category: 'Events',
    amount: -450000,
    currency: 'INR',
    createdAt: '2026-06-09',
    owner: 'Rohan Gupta',
    status: 'Approved',
  },
]

// ---------- Generated records (for pagination) ----------
// Built once from fixed formulas, so the data is identical on every load and render.

const ITEM_NAMES = [
  'Office chairs',
  'Laptop docking stations',
  'Interview room booking',
  'Recruitment agency fee',
  'Employee onboarding kits',
  'Video conferencing licences',
  'Team offsite catering',
  'Printer maintenance contract',
  'Graduate hiring fair stall',
  'Payroll software add-on',
  'Coworking day passes',
  'Ergonomic assessment',
  'Security badge printer',
  'Learning platform seats',
  'Referral bonus payout',
  'Visa processing services',
  'Office plants service',
  'Assessment test credits',
]
const CATEGORIES = ['Hardware', 'Furniture', 'Software', 'Travel', 'Services', 'Events', 'Training', 'Marketing', 'Facilities']
const OWNERS = [
  'Priya Raman',
  'Arjun Mehta',
  'Fatima Sheikh',
  'Kavya Nair',
  'Rohan Gupta',
  'Daniel Fernandes',
  'Sneha Kulkarni',
  'Vikram Singh Rathore',
  null,
]
const STATUSES: DemoRecord['status'][] = ['Approved', 'Pending', 'Rejected', 'Draft', 'Submitted']
const FIRST_DAY = Date.UTC(2025, 0, 1)
const DAY_MS = 86_400_000

function generatedRecord(i: number): DemoRecord {
  const createdAt = i % 17 === 5 ? null : new Date(FIRST_DAY + ((i * 37) % 540) * DAY_MS).toISOString().slice(0, 10)
  return {
    id: `rec-${String(i + 16).padStart(3, '0')}`,
    reference: `REQ-${1100 + i}`,
    name: ITEM_NAMES[i % ITEM_NAMES.length] + (i % 4 === 0 ? ` (batch ${Math.floor(i / 4) + 1})` : ''),
    category: CATEGORIES[(i * 5) % CATEGORIES.length]!,
    amount: Math.round(((i * 104_729) % 4_000_000) / 50) * 50 + 500,
    currency: i % 11 === 0 ? 'USD' : i % 13 === 0 ? 'EUR' : 'INR',
    createdAt,
    owner: OWNERS[(i * 3 + Math.floor(i / 9)) % OWNERS.length]!,
    status: STATUSES[(i * 2 + Math.floor(i / 3)) % STATUSES.length]!,
  }
}

export const demoRecords: DemoRecord[] = [
  ...handcraftedRecords,
  ...Array.from({ length: 70 }, (_, i) => generatedRecord(i)),
]

let largeDataset: DemoRecord[] | null = null

/**
 * 5,000 generated records for checking performance. Built once, on first use,
 * from the same fixed formulas, so it's identical on every call.
 */
export function getLargeDataset(): DemoRecord[] {
  largeDataset ??= Array.from({ length: 5000 }, (_, i) => ({
    ...generatedRecord(i),
    id: `big-${String(i + 1).padStart(4, '0')}`,
    reference: `BIG-${String(i + 1).padStart(4, '0')}`,
  }))
  return largeDataset
}

