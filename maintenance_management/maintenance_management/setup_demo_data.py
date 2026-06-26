"""
Setup script to create meaningful demo data for Maintenance Management.
Run via: bench --site mysite.localhost execute maintenance_management.maintenance_management.setup_demo_data.setup
"""

import frappe
from frappe.utils import nowdate


def setup():
	"""Main entry point — creates all demo data."""
	frappe.flags.ignore_permissions = True

	company = frappe.db.get_single_value("Global Defaults", "default_company")
	if not company:
		frappe.throw("Please set a default company first.")

	print(f"Setting up demo data for company: {company}")

	create_item_groups()
	create_uoms()
	create_territories()
	create_customer_groups()
	create_service_item(company)
	create_spare_parts(company)
	create_equipment_items(company)
	create_customers()
	create_designations()
	create_department(company)
	users = create_users()
	create_employees(company, users)

	frappe.db.commit()
	print("\n=== Demo data setup complete! ===")
	print_login_credentials(users)


def create_item_groups():
	"""Create item groups: Services, Spare Parts, Equipment."""
	groups = [
		{"item_group_name": "Services", "parent_item_group": "All Item Groups"},
		{"item_group_name": "Spare Parts", "parent_item_group": "All Item Groups"},
		{"item_group_name": "Equipment", "parent_item_group": "All Item Groups"},
	]
	for g in groups:
		if not frappe.db.exists("Item Group", g["item_group_name"]):
			doc = frappe.get_doc({"doctype": "Item Group", **g})
			doc.insert()
			print(f"  Created Item Group: {g['item_group_name']}")


def create_uoms():
	"""Ensure required UOMs exist."""
	for uom in ["Nos", "Hour", "Set", "Liter"]:
		if not frappe.db.exists("UOM", uom):
			frappe.get_doc({"doctype": "UOM", "uom_name": uom}).insert()
			print(f"  Created UOM: {uom}")


def create_territories():
	"""Create territories."""
	if not frappe.db.exists("Territory", "All Territories"):
		frappe.get_doc({
			"doctype": "Territory",
			"territory_name": "All Territories",
			"is_group": 1,
		}).insert()

	territories = ["Karachi", "Lahore", "Islamabad"]
	for t in territories:
		if not frappe.db.exists("Territory", t):
			frappe.get_doc({
				"doctype": "Territory",
				"territory_name": t,
				"parent_territory": "All Territories",
			}).insert()
			print(f"  Created Territory: {t}")


def create_customer_groups():
	"""Create customer groups."""
	if not frappe.db.exists("Customer Group", "All Customer Groups"):
		frappe.get_doc({
			"doctype": "Customer Group",
			"customer_group_name": "All Customer Groups",
			"is_group": 1,
		}).insert()

	groups = ["Commercial", "Residential", "Industrial"]
	for g in groups:
		if not frappe.db.exists("Customer Group", g):
			frappe.get_doc({
				"doctype": "Customer Group",
				"customer_group_name": g,
				"parent_customer_group": "All Customer Groups",
			}).insert()
			print(f"  Created Customer Group: {g}")


SERVICE_ITEM_CODE = "SVC-MAINTENANCE"


def create_service_item(company):
	"""Create the Maintenance Service Charge item."""
	if frappe.db.exists("Item", SERVICE_ITEM_CODE):
		print(f"  Service item already exists: {SERVICE_ITEM_CODE}")
		return

	item = frappe.get_doc({
		"doctype": "Item",
		"item_code": SERVICE_ITEM_CODE,
		"item_name": "Maintenance Service Charge",
		"item_group": "Services",
		"stock_uom": "Nos",
		"is_stock_item": 0,
		"include_item_in_manufacturing": 0,
		"description": "Standard service/labour charge for maintenance work",
		"standard_rate": 2500,
	})
	item.insert()
	print(f"  Created Service Item: {SERVICE_ITEM_CODE} — Maintenance Service Charge")


def create_spare_parts(company):
	"""Create realistic spare part items."""
	parts = [
		{"item_code": "SP-AIR-FILTER", "item_name": "Air Filter", "rate": 1200, "description": "HVAC air filter replacement cartridge"},
		{"item_code": "SP-COMPRESSOR-OIL", "item_name": "Compressor Oil (5L)", "rate": 3500, "description": "Synthetic compressor lubricant oil, 5 litre can", "stock_uom": "Liter"},
		{"item_code": "SP-BELT-DRIVE", "item_name": "Drive Belt", "rate": 2800, "description": "V-belt for motor drive systems"},
		{"item_code": "SP-BEARING-6205", "item_name": "Ball Bearing 6205", "rate": 950, "description": "Deep groove ball bearing, 25x52x15mm"},
		{"item_code": "SP-THERMOSTAT", "item_name": "Digital Thermostat", "rate": 4500, "description": "Programmable digital thermostat for HVAC"},
		{"item_code": "SP-PUMP-SEAL", "item_name": "Pump Mechanical Seal", "rate": 6200, "description": "Mechanical seal kit for water/coolant pumps"},
		{"item_code": "SP-CONTROL-BOARD", "item_name": "Electronic Control Board", "rate": 15000, "description": "Main PCB control board for chiller units"},
		{"item_code": "SP-REFRIGERANT", "item_name": "Refrigerant R410A (10kg)", "rate": 8500, "description": "R410A refrigerant gas cylinder, 10kg"},
		{"item_code": "SP-CONTACTOR", "item_name": "AC Contactor 40A", "rate": 3200, "description": "3-pole AC magnetic contactor, 40 Amp"},
		{"item_code": "SP-FAN-MOTOR", "item_name": "Condenser Fan Motor", "rate": 12000, "description": "Replacement fan motor for outdoor condenser unit"},
	]

	for p in parts:
		if frappe.db.exists("Item", p["item_code"]):
			continue
		item = frappe.get_doc({
			"doctype": "Item",
			"item_code": p["item_code"],
			"item_name": p["item_name"],
			"item_group": "Spare Parts",
			"stock_uom": p.get("stock_uom", "Nos"),
			"is_stock_item": 1,
			"standard_rate": p["rate"],
			"description": p["description"],
		})
		item.insert()
		print(f"  Created Part: {p['item_code']} — {p['item_name']} (PKR {p['rate']})")


def create_equipment_items(company):
	"""Create equipment items (the machines being maintained)."""
	equipment = [
		{"item_code": "EQ-CHILLER-500TR", "item_name": "Chiller Unit 500TR", "description": "500-ton industrial water chiller"},
		{"item_code": "EQ-AHU-CENTRAL", "item_name": "Central Air Handling Unit", "description": "Central AHU for commercial HVAC systems"},
		{"item_code": "EQ-GENERATOR-250KVA", "item_name": "Diesel Generator 250KVA", "description": "250 KVA standby diesel generator"},
		{"item_code": "EQ-ELEVATOR-PASSENGER", "item_name": "Passenger Elevator", "description": "12-person passenger elevator system"},
		{"item_code": "EQ-FIRE-PUMP", "item_name": "Fire Fighting Pump", "description": "Centrifugal fire pump system"},
	]

	for eq in equipment:
		if frappe.db.exists("Item", eq["item_code"]):
			continue
		item = frappe.get_doc({
			"doctype": "Item",
			"item_code": eq["item_code"],
			"item_name": eq["item_name"],
			"item_group": "Equipment",
			"stock_uom": "Nos",
			"is_stock_item": 0,
			"description": eq["description"],
		})
		item.insert()
		print(f"  Created Equipment: {eq['item_code']} — {eq['item_name']}")


def create_customers():
	"""Create realistic facility management customers."""
	customers = [
		{
			"customer_name": "Al-Faisal Commercial Tower",
			"customer_type": "Company",
			"customer_group": "Commercial",
			"territory": "Karachi",
		},
		{
			"customer_name": "Bahria Heights Residential Complex",
			"customer_type": "Company",
			"customer_group": "Residential",
			"territory": "Islamabad",
		},
		{
			"customer_name": "Packages Industrial Estate",
			"customer_type": "Company",
			"customer_group": "Industrial",
			"territory": "Lahore",
		},
		{
			"customer_name": "City Hospital & Medical Center",
			"customer_type": "Company",
			"customer_group": "Commercial",
			"territory": "Karachi",
		},
		{
			"customer_name": "Pearl Continental Hotel",
			"customer_type": "Company",
			"customer_group": "Commercial",
			"territory": "Lahore",
		},
	]

	for c in customers:
		if frappe.db.exists("Customer", {"customer_name": c["customer_name"]}):
			continue
		doc = frappe.get_doc({"doctype": "Customer", **c})
		doc.insert()
		print(f"  Created Customer: {c['customer_name']} ({c['territory']})")


def create_designations():
	"""Create designations for employees."""
	for d in ["Maintenance Technician", "Senior Technician", "Maintenance Supervisor"]:
		if not frappe.db.exists("Designation", d):
			frappe.get_doc({"doctype": "Designation", "designation_name": d}).insert()
			print(f"  Created Designation: {d}")


def create_department(company):
	"""Create Maintenance department."""
	abbr = frappe.get_cached_value("Company", company, "abbr")
	dept_name = f"Maintenance - {abbr}"
	if not frappe.db.exists("Department", dept_name):
		frappe.get_doc({
			"doctype": "Department",
			"department_name": "Maintenance",
			"company": company,
			"parent_department": f"All Departments",
		}).insert()
		print(f"  Created Department: {dept_name}")


def create_users():
	"""Create user accounts for manager and technicians."""
	users_data = [
		{
			"email": "manager@maintenance.local",
			"first_name": "Ahmed",
			"last_name": "Khan",
			"roles": ["Maintenance Manager", "Maintenance User"],
		},
		{
			"email": "technician1@maintenance.local",
			"first_name": "Bilal",
			"last_name": "Hussain",
			"roles": ["Maintenance User"],
		},
		{
			"email": "technician2@maintenance.local",
			"first_name": "Farhan",
			"last_name": "Ahmed",
			"roles": ["Maintenance User"],
		},
	]

	created = {}
	for u in users_data:
		if frappe.db.exists("User", u["email"]):
			print(f"  User exists: {u['email']}")
			created[u["email"]] = u
			continue

		user = frappe.get_doc({
			"doctype": "User",
			"email": u["email"],
			"first_name": u["first_name"],
			"last_name": u["last_name"],
			"enabled": 1,
			"user_type": "System User",
			"send_welcome_email": 0,
			"new_password": "admin@123",
		})
		for role in u["roles"]:
			user.append("roles", {"role": role})

		user.insert()
		print(f"  Created User: {u['email']} ({u['first_name']} {u['last_name']}) — Roles: {', '.join(u['roles'])}")
		created[u["email"]] = u

	return created


def create_employees(company, users):
	"""Create employee records linked to user accounts."""
	abbr = frappe.get_cached_value("Company", company, "abbr")

	employees = [
		{
			"first_name": "Ahmed",
			"last_name": "Khan",
			"user_id": "manager@maintenance.local",
			"designation": "Maintenance Supervisor",
			"department": f"Maintenance - {abbr}",
		},
		{
			"first_name": "Bilal",
			"last_name": "Hussain",
			"user_id": "technician1@maintenance.local",
			"designation": "Senior Technician",
			"department": f"Maintenance - {abbr}",
		},
		{
			"first_name": "Farhan",
			"last_name": "Ahmed",
			"user_id": "technician2@maintenance.local",
			"designation": "Maintenance Technician",
			"department": f"Maintenance - {abbr}",
		},
	]

	for emp in employees:
		if frappe.db.exists("Employee", {"user_id": emp["user_id"]}):
			print(f"  Employee exists for: {emp['user_id']}")
			continue

		doc = frappe.get_doc({
			"doctype": "Employee",
			"first_name": emp["first_name"],
			"last_name": emp["last_name"],
			"employee_name": f"{emp['first_name']} {emp['last_name']}",
			"company": company,
			"status": "Active",
			"gender": "Male",
			"date_of_birth": "1990-01-15",
			"date_of_joining": "2023-01-01",
			"user_id": emp["user_id"],
			"designation": emp["designation"],
			"department": emp["department"],
		})
		doc.insert()
		print(f"  Created Employee: {emp['first_name']} {emp['last_name']} — {emp['designation']} (User: {emp['user_id']})")


def print_login_credentials(users):
	"""Print login details for testing."""
	print("\n--- Login Credentials for Testing ---")
	print(f"{'Email':<35} {'Name':<20} {'Roles':<40} {'Password'}")
	print("-" * 110)
	for email, u in users.items():
		name = f"{u['first_name']} {u['last_name']}"
		roles = ", ".join(u["roles"])
		print(f"{email:<35} {name:<20} {roles:<40} admin@123")
	print("-" * 110)
	print("Use these credentials to log in and test the workflow at each role level.")
