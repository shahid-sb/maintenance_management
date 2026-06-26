# Maintenance Management

A custom ERPNext application for facilities and equipment-maintenance companies. It manages the complete lifecycle of a service request — from intake to billing — within a single, auditable workflow.

Built as a submission for the **Gulf Desk Services — ERPNext Functional Consultant Practical Test Assignment**.

---

## Features

- **Maintenance Request** doctype with a **Parts Used** child table
- Full **workflow** with 8 states and role-based transitions
- **PKR 10,000 approval gate** — parts exceeding the threshold require manager approval before completion
- **Automatic Sales Invoice** generation on sign-off (via workflow action or button)
- **Role-based field restrictions** — technicians and managers see only what they need
- **Workspace** with shortcuts for quick access to pending requests, approvals, and billing
- **20 automated tests** covering CRUD, calculations, approval logic, billing, and full-flow scenarios
- **Demo data setup script** with realistic customers, parts, equipment, employees, and users

---

## Prerequisites

| Requirement | Version |
|---|---|
| Python | 3.12+ |
| MariaDB | 10.6+ |
| Redis | 6+ |
| Node.js | 18+ |
| Frappe Bench | latest |
| Frappe | v15 |
| ERPNext | v15 |

---

## Installation

### 1. Set up a Frappe Bench (if you don't have one)

```bash
bench init frappe-bench --frappe-branch version-15
cd frappe-bench
```

### 2. Create a site

```bash
bench new-site mysite.localhost --mariadb-root-password YOUR_DB_PASSWORD --admin-password admin
bench --site mysite.localhost set-config developer_mode 1
bench use mysite.localhost
```

### 3. Install ERPNext

```bash
bench get-app erpnext --branch version-15
bench --site mysite.localhost install-app erpnext
```

### 4. Complete ERPNext Setup Wizard

Start the bench and complete the setup wizard in the browser:

```bash
bench start
```

Open `http://mysite.localhost:8000`, log in as **Administrator / admin**, and complete the setup wizard:
- Company Name: any name
- Country: Pakistan
- Currency: PKR
- Complete all steps

### 5. Install Maintenance Management

```bash
bench get-app https://github.com/ShahidKaleem/maintenance_management.git
bench --site mysite.localhost install-app maintenance_management
bench --site mysite.localhost migrate
```

### 6. Load Demo Data

This creates realistic customers, spare parts, equipment, employees, and user accounts:

```bash
bench --site mysite.localhost execute maintenance_management.maintenance_management.setup_demo_data.setup
```

### 7. Create Fiscal Year (if needed)

```bash
bench --site mysite.localhost console
```
```python
import datetime
year = str(datetime.date.today().year)
if not frappe.db.exists("Fiscal Year", year):
    frappe.get_doc({"doctype": "Fiscal Year", "year": year,
        "year_start_date": f"{year}-01-01", "year_end_date": f"{year}-12-31"}).insert()
    frappe.db.commit()
```

### 8. Start the bench

```bash
bench start
```

Open `http://mysite.localhost:8000` and log in.

---

## Demo User Credentials

| Email | Name | Role | Password |
|---|---|---|---|
| `manager@maintenance.local` | Ahmed Khan | Maintenance Manager + User | `admin@123` |
| `technician1@maintenance.local` | Bilal Hussain | Maintenance User | `admin@123` |
| `technician2@maintenance.local` | Farhan Ahmed | Maintenance User | `admin@123` |

---

## Workflow

```
Draft ──(Assign)──> Assigned ──(Start Work)──> In Progress
                                                    |
                                         [parts > PKR 10,000?]
                                           /              \
                                         Yes               No
                                          |                 |
                                    (Request Approval)   (Complete)
                                          |                 |
                                   Awaiting Approval        |
                                          |                 |
                                   (Approve Parts)          |
                                          |                 |
                                    In Progress             |
                                          |                 |
                                       (Complete) ──────────+
                                          |
                                      Completed
                                          |
                                      (Sign Off)
                                          |
                                      Signed Off
                                          |
                                   (Create Invoice)
                                          |
                                        Billed
```

---

## Running Tests

```bash
bench --site mysite.localhost set-config allow_tests true
bench --site mysite.localhost run-tests --app maintenance_management
```

---

## Project Structure

```
maintenance_management/
  hooks.py                          # App config, fixtures, dependencies
  maintenance_management/
    doctype/
      maintenance_request/          # Main doctype
        maintenance_request.json    # Field definitions
        maintenance_request.py      # Server-side logic (approval gate, billing)
        maintenance_request.js      # Client-side logic (field restrictions, UI)
        test_maintenance_request.py # 20 automated tests
      parts_used/                   # Child table doctype
        parts_used.json
        parts_used.py
    fixtures/
      workflow.json                 # Workflow definition
    workspace/
      maintenance_management/       # Sidebar workspace
    setup_demo_data.py              # Demo data creation script
```

---

## License

MIT
