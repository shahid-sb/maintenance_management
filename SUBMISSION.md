# Gulf Desk Services — Practical Test Assignment Submission

**Candidate:** Shahid Kaleem
**Date:** June 2026
**Repository:** [maintenance_management](https://github.com/ShahidKaleem/maintenance_management)

---

## 1. Doctype Structure

### Parent Doctype: Maintenance Request

| Field | Type | Link To | Purpose |
|---|---|---|---|
| customer | Link | Customer | The client who raised the request |
| customer_name | Data (read-only) | — | Auto-fetched from Customer |
| equipment | Link | Item | The machine/asset being serviced |
| priority | Select | — | Low / Medium / High / Urgent |
| request_date | Date | — | Defaults to today |
| status | Select (read-only) | — | Controlled by workflow |
| issue_description | Text Editor | — | Detailed problem description |
| technician | Link | Employee | The assigned field technician |
| assigned_date | Date (read-only) | — | Auto-set on assignment |
| parts_used | Table | Parts Used | Child table of spare parts |
| total_parts_cost | Currency (read-only) | — | Sum of all part amounts |
| requires_approval | Check (read-only) | — | Auto-set when parts > PKR 10,000 |
| parts_approved | Check | — | Manager checks this to approve |
| approved_by | Link (read-only) | User | Auto-captured on approval |
| approval_date | Date (read-only) | — | Auto-captured on approval |
| work_done | Text Editor | — | Technician describes completed work |
| hours_spent | Float | — | Labour hours |
| completion_date | Date (read-only) | — | Auto-set on completion |
| customer_remarks | Small Text | — | Customer feedback at sign-off |
| signoff_date | Date (read-only) | — | Auto-set on sign-off |
| signed_off_by | Data (read-only) | — | Auto-captured |
| service_charge | Currency | — | Labour/callout fee |
| total_amount | Currency (read-only) | — | parts_cost + service_charge |
| sales_invoice | Link (read-only) | Sales Invoice | Back-link to generated invoice |

**Naming:** `MR-.YYYY.-.#####` (e.g., MR-2026-00001)

### Child Doctype: Parts Used

| Field | Type | Link To | Purpose |
|---|---|---|---|
| item | Link | Item | The spare part |
| item_name | Data (read-only) | — | Auto-fetched from Item |
| quantity | Float | — | How many units used |
| rate | Currency | — | Per-unit cost (auto-fills from Item standard_rate) |
| amount | Currency (read-only) | — | quantity × rate (auto-calculated) |

### Why this structure

- **Single parent doctype** — the entire request lifecycle lives in one document, making it easy to audit, search, and report on. No need to jump between multiple linked documents.
- **Child table for parts** — mirrors how ERPNext handles line items in Sales Invoice and Quotation, making the billing bridge natural. Each part links to a real Item in the Item master.
- **Links to standard ERPNext doctypes** — Customer, Item, Employee, Sales Invoice, User. No custom master data doctypes were created because ERPNext already has the right masters. Equipment is linked to Item (ERPNext tracks assets/equipment as Items with serial numbers).
- **Computed fields** (total_parts_cost, total_amount, requires_approval) are set server-side in `validate()` so they cannot be manipulated from the client.

---

## 2. Workflow

### States and Transitions

| # | State | Style | Editable By | Next Actions |
|---|---|---|---|---|
| 1 | Draft | Red | Maintenance User | Assign, Cancel |
| 2 | Assigned | Blue | Maintenance Manager | Start Work, Cancel |
| 3 | In Progress | Yellow | Maintenance User | Request Approval, Complete |
| 4 | Awaiting Approval | Orange | Maintenance Manager | Approve Parts |
| 5 | Completed | Info | Maintenance User | Sign Off |
| 6 | Signed Off | Green | Maintenance Manager | Create Invoice |
| 7 | Billed | Green | Maintenance Manager | (terminal) |
| 8 | Cancelled | Grey | Maintenance Manager | (terminal) |

### Transition Details

| From | Action | To | Allowed Role | Condition |
|---|---|---|---|---|
| Draft | Assign | Assigned | Maintenance Manager | Technician must be selected |
| Assigned | Start Work | In Progress | Maintenance User | — |
| In Progress | Request Approval | Awaiting Approval | Maintenance User | Parts > PKR 10,000 and not yet approved |
| Awaiting Approval | Approve Parts | In Progress | Maintenance Manager | — |
| In Progress | Complete | Completed | Maintenance User | work_done and hours_spent filled |
| Completed | Sign Off | Signed Off | Maintenance Manager | — |
| Signed Off | Create Invoice | Billed | Maintenance Manager | Auto-generates Sales Invoice |
| Draft/Assigned | Cancel | Cancelled | Maintenance Manager | — |

### Role-based Permissions

**Maintenance Manager:** Full access to all fields. Can assign technicians, approve parts, sign off, create invoices, cancel requests. Has `select` permission on Employee (can see all employees in dropdown but cannot open their profiles or see salary data).

**Maintenance User (Technician):** Restricted field access.
- Can edit request details (customer, equipment, priority, description) only in **Draft**
- Can add/edit parts only in **In Progress** and **Awaiting Approval**
- Can edit work done and hours only in **In Progress**
- Cannot touch manager fields: technician assignment, parts approval, customer remarks, service charge

### Native Frappe Features Used

- **Frappe Workflow** — all state transitions, conditions, and role gates are handled natively
- **Frappe Roles** — Maintenance Manager and Maintenance User control who sees and does what
- **Custom DocPerm** — `select`-only permission on Employee for both roles (dropdown access without record access)
- **Workspace** — custom sidebar workspace with shortcuts for pending requests, awaiting approvals, etc.

---

## 3. The Approval Gate

### Implementation: Server Script + Client Script

**Server-side** (`maintenance_request.py`, `validate_approval_gate` method):

```python
def validate_approval_gate(self):
    if self.requires_approval and not self.parts_approved:
        if self.status in ("Completed", "Signed Off", "Billed"):
            frappe.throw(
                "Total parts cost exceeds PKR 10,000. "
                "Manager approval is required before the work can proceed."
            )
```

- The `requires_approval` flag is auto-set in `validate()` when `total_parts_cost > 10,000`
- The gate **allows saving** in "In Progress" (so the technician can add parts and the manager can see them)
- The gate **blocks** moving to "Completed" and beyond without `parts_approved = 1`
- This runs server-side, so it cannot be bypassed via API calls or direct database access

**Client-side** (`maintenance_request.js`, `check_approval_requirement` function):

- Shows an orange warning message when parts exceed the threshold
- Informs the technician that approval is needed — a UX hint, not a hard block
- The hard block is always server-side

### Approval Flow

1. Technician adds parts in "In Progress" → saves → total exceeds PKR 10,000
2. `requires_approval` flag auto-sets to 1
3. Technician clicks **Request Approval** → status changes to "Awaiting Approval"
4. Manager reviews parts, checks **Parts Approved** checkbox
5. `approved_by` and `approval_date` auto-captured
6. Manager clicks **Approve Parts** → status returns to "In Progress"
7. Technician can now click **Complete**

---

## 4. Billing Logic

### How the Sales Invoice is Created

The invoice is generated automatically when the workflow transitions from **Signed Off → Billed** via the `on_update` hook:

```python
def on_update(self):
    if self.status == "Billed" and not self.sales_invoice:
        self._generate_sales_invoice()
```

A manual **"Create Sales Invoice"** button is also available in the "Signed Off" state as an alternative.

### What the Invoice Contains

- **One line item per part** — linked to the actual Item code, with quantity and rate from the Parts Used table
- **One line item for service charge** — uses a real Item (`SVC-MAINTENANCE`) in the Item master, so the invoice saves and submits cleanly
- **Customer, company, currency, debit account, income account, and cost center** are all set from company defaults

### GL / Accounting Considerations

| Aspect | How It's Handled |
|---|---|
| Revenue recognition | Revenue hits the company's default income account (e.g., Sales - ABC) |
| Cost center tracking | Each invoice line uses the company's default cost center for departmental P&L |
| Receivables | Debit goes to the company's default receivable account (e.g., Debtors - ABC) |
| Currency | Uses the company's default currency (PKR), conversion rate set to 1 |
| Tax | Not hardcoded — standard ERPNext tax templates can be applied on the Sales Invoice before submission |
| Payment reconciliation | Since we use a native Sales Invoice, all standard ERPNext payment flows (Payment Entry, Payment Reconciliation) work automatically |
| Duplicate prevention | The system prevents creating a second invoice for the same request |
| Back-linking | A custom field `maintenance_request` on Sales Invoice links back to the originating request |

---

## 5. Written Explanation

### How the Flow Works

A maintenance request follows this lifecycle:

**Intake →** A Maintenance User logs a request with customer, equipment, priority, and issue description. The request is saved in Draft status.

**Assignment →** A Maintenance Manager selects a technician from the Employee dropdown and clicks the "Assign" workflow action. The assigned date is auto-stamped.

**Work & Parts →** The technician clicks "Start Work" and begins adding parts to the child table. Rates auto-fill from the Item master. Totals calculate in real time.

**Approval Gate →** If parts exceed PKR 10,000, the technician clicks "Request Approval". The manager reviews the parts list, checks "Parts Approved", and clicks "Approve Parts". The request returns to "In Progress" and the technician can now complete.

**Completion →** The technician fills in work done and hours spent, then clicks "Complete".

**Sign-Off →** The manager records customer remarks and clicks "Sign Off".

**Billing →** The manager clicks "Create Invoice". A Sales Invoice is auto-generated with all parts and service charge as line items. The request moves to "Billed" and links to the invoice.

### Design Choices

1. **Single doctype, not a chain** — The entire lifecycle is one document. This is simpler to audit, search, and report on than a chain of linked documents (e.g., separate Issue → Work Order → Invoice).

2. **Server-side validation, not just UI** — The PKR 10,000 approval gate is enforced in Python, not just JavaScript. API calls and imports cannot bypass it.

3. **Real Items for service charges** — Instead of a description-only invoice line, we use a real `SVC-MAINTENANCE` item. This means the invoice saves, submits, and integrates with ERPNext's accounting without errors.

4. **select-only Employee permission** — Managers can see all technicians in the dropdown but cannot open Employee records (no access to salary, personal data). This is the principle of least privilege.

5. **Role-based field restrictions** — The client script locks fields based on role and state. Technicians cannot touch manager fields (assignment, approval, service charge). Managers have full access.

### How AI Was Used

This solution was built using **Claude Code** (Anthropic's AI coding assistant). AI was used throughout:

- **Scaffolding** — generated the initial app structure, doctype JSON, controllers, and client scripts
- **Business logic** — implemented the approval gate, billing logic, and workflow transitions
- **Testing** — wrote 20 test cases covering all scenarios
- **Debugging** — diagnosed and fixed ERPNext compatibility issues:
  - MariaDB 12 `to_date` reserved word conflict in ERPNext's Loyalty Program query
  - Missing database columns (`is_billing_contact` on Contact table)
  - Currency exchange rate errors when generating Sales Invoices
  - Frappe test framework savepoint/rollback behavior
- **Demo data** — created realistic Pakistani business data (customers, parts, equipment, employees)
- **Documentation** — generated README, this submission document, and the end-user manual

When AI-generated code didn't work (which happened multiple times), the issues were diagnosed by reading error traces and understanding the underlying Frappe/ERPNext framework behavior, then applying targeted fixes. For example, the initial approval gate blocked saving in "In Progress", which meant technicians couldn't add parts for the manager to review — this was caught during testing and fixed by narrowing the gate to only block "Completed" and beyond.

---

## Test Coverage

20 automated tests covering:

| Category | Tests |
|---|---|
| Basic CRUD | Create request, verify defaults |
| Calculations | Parts cost, service charge, total amount |
| Approval gate | Below threshold, above threshold, at exact threshold, blocks completion, allows after approval |
| Status transitions | Assigned date, completion date, sign-off date auto-set |
| Billing | Invoice creation, duplicate prevention, service-charge-only invoice, invoice via workflow |
| Full flow | Happy path (Draft → Billed), approval flow with parts > PKR 10,000 |

Run with:
```bash
bench --site mysite.localhost run-tests --app maintenance_management
```
