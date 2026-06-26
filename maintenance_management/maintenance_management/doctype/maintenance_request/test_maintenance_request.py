import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import nowdate, flt

from maintenance_management.maintenance_management.doctype.maintenance_request.maintenance_request import (
	PARTS_APPROVAL_THRESHOLD,
	SERVICE_ITEM_CODE,
)


def ensure_test_company():
	"""Ensure a default company exists and is set."""
	company_name = frappe.db.get_single_value("Global Defaults", "default_company")
	if company_name and frappe.db.exists("Company", company_name):
		return company_name

	# Use existing company if any
	existing = frappe.db.get_value("Company", {}, "name")
	if existing:
		frappe.db.set_single_value("Global Defaults", "default_company", existing)
		frappe.db.commit()
		return existing

	# Create one if none exist
	company = frappe.get_doc({
		"doctype": "Company",
		"company_name": "_Test Maintenance Co",
		"abbr": "_TMCO",
		"default_currency": "PKR",
		"country": "Pakistan",
	})
	company.insert(ignore_permissions=True)
	frappe.db.set_single_value("Global Defaults", "default_company", company.name)
	frappe.db.commit()
	return company.name


def ensure_service_item():
	"""Ensure the SVC-MAINTENANCE service item exists."""
	if frappe.db.exists("Item", SERVICE_ITEM_CODE):
		return
	item = frappe.get_doc({
		"doctype": "Item",
		"item_code": SERVICE_ITEM_CODE,
		"item_name": "Maintenance Service Charge",
		"item_group": "All Item Groups",
		"stock_uom": "Nos",
		"is_stock_item": 0,
	})
	item.insert(ignore_permissions=True)
	frappe.db.commit()


def create_test_customer():
	"""Create a test customer."""
	if frappe.db.exists("Customer", "_Test MR Customer"):
		return "_Test MR Customer"

	customer = frappe.get_doc({
		"doctype": "Customer",
		"customer_name": "_Test MR Customer",
		"customer_type": "Company",
		"customer_group": frappe.db.get_single_value("Selling Settings", "customer_group")
			or frappe.db.get_value("Customer Group", {"is_group": 0}),
		"territory": frappe.db.get_single_value("Selling Settings", "territory")
			or frappe.db.get_value("Territory", {"is_group": 0}),
	})
	customer.insert(ignore_permissions=True)
	frappe.db.commit()
	return customer.name


def create_test_item(item_code="_Test MR Part", rate=5000):
	"""Create a test item."""
	if frappe.db.exists("Item", item_code):
		return item_code

	item = frappe.get_doc({
		"doctype": "Item",
		"item_code": item_code,
		"item_name": item_code,
		"item_group": "All Item Groups",
		"stock_uom": "Nos",
		"standard_rate": rate,
	})
	item.insert(ignore_permissions=True)
	frappe.db.commit()
	return item.name


def create_test_employee():
	"""Create a test employee."""
	if frappe.db.exists("Employee", {"employee_name": "_Test MR Technician"}):
		return frappe.db.get_value("Employee", {"employee_name": "_Test MR Technician"})

	company = ensure_test_company()
	employee = frappe.get_doc({
		"doctype": "Employee",
		"first_name": "_Test MR",
		"last_name": "Technician",
		"employee_name": "_Test MR Technician",
		"company": company,
		"status": "Active",
		"gender": "Male",
		"date_of_birth": "1990-01-01",
		"date_of_joining": "2020-01-01",
	})
	employee.insert(ignore_permissions=True)
	frappe.db.commit()
	return employee.name


def create_maintenance_request(**kwargs):
	"""Helper to create a Maintenance Request with defaults."""
	ensure_test_company()
	customer = create_test_customer()

	mr = frappe.get_doc({
		"doctype": "Maintenance Request",
		"customer": kwargs.get("customer", customer),
		"priority": kwargs.get("priority", "Medium"),
		"request_date": kwargs.get("request_date", nowdate()),
		"issue_description": kwargs.get("issue_description", "Test issue description"),
		"status": kwargs.get("status", "Draft"),
	})

	if kwargs.get("technician"):
		mr.technician = kwargs["technician"]

	if kwargs.get("parts"):
		for part in kwargs["parts"]:
			mr.append("parts_used", part)

	if kwargs.get("service_charge"):
		mr.service_charge = kwargs["service_charge"]

	mr.insert(ignore_permissions=True)
	frappe.db.commit()
	return mr


class TestMaintenanceRequest(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# Deactivate workflow for direct status testing
		wf = frappe.db.exists("Workflow", "Maintenance Request Workflow")
		if wf:
			frappe.db.set_value("Workflow", wf, "is_active", 0)
			frappe.db.commit()
			frappe.clear_cache()

		ensure_test_company()
		ensure_service_item()

	@classmethod
	def tearDownClass(cls):
		# Re-activate workflow
		wf = frappe.db.exists("Workflow", "Maintenance Request Workflow")
		if wf:
			frappe.db.set_value("Workflow", wf, "is_active", 1)
			frappe.db.commit()
			frappe.clear_cache()

		super().tearDownClass()

	def test_create_maintenance_request(self):
		"""Test basic creation of a Maintenance Request."""
		mr = create_maintenance_request()
		self.assertTrue(mr.name)
		self.assertEqual(mr.status, "Draft")
		self.assertEqual(mr.priority, "Medium")
		self.assertIsNotNone(mr.request_date)

	def test_parts_cost_calculation(self):
		"""Test that parts cost is calculated correctly."""
		item1 = create_test_item("_Test MR Part A", 500)
		item2 = create_test_item("_Test MR Part B", 3000)

		mr = create_maintenance_request(
			parts=[
				{"item": item1, "quantity": 2, "rate": 500},
				{"item": item2, "quantity": 1, "rate": 3000},
			]
		)

		self.assertEqual(mr.parts_used[0].amount, 1000)
		self.assertEqual(mr.parts_used[1].amount, 3000)
		self.assertEqual(mr.total_parts_cost, 4000)

	def test_total_amount_with_service_charge(self):
		"""Test total amount = parts cost + service charge."""
		item = create_test_item("_Test MR Part C", 2000)

		mr = create_maintenance_request(
			parts=[{"item": item, "quantity": 3, "rate": 2000}],
			service_charge=5000,
		)

		self.assertEqual(mr.total_parts_cost, 6000)
		self.assertEqual(mr.total_amount, 11000)

	def test_approval_not_required_below_threshold(self):
		"""Test that approval is not required when parts cost <= PKR 10,000."""
		item = create_test_item("_Test MR Part D", 2000)

		mr = create_maintenance_request(
			parts=[{"item": item, "quantity": 2, "rate": 2000}],
		)

		self.assertEqual(mr.total_parts_cost, 4000)
		self.assertEqual(mr.requires_approval, 0)

	def test_approval_required_above_threshold(self):
		"""Test that approval is required when parts cost > PKR 10,000."""
		item = create_test_item("_Test MR Part E", 6000)

		mr = create_maintenance_request(
			parts=[{"item": item, "quantity": 2, "rate": 6000}],
		)

		self.assertEqual(mr.total_parts_cost, 12000)
		self.assertEqual(mr.requires_approval, 1)

	def test_approval_gate_allows_saving_in_progress(self):
		"""Test that technician can save parts in In Progress even without approval."""
		item = create_test_item("_Test MR Part F", 6000)

		mr = create_maintenance_request(
			parts=[{"item": item, "quantity": 2, "rate": 6000}],
		)

		self.assertEqual(mr.requires_approval, 1)
		self.assertEqual(mr.parts_approved, 0)

		# Technician can save while In Progress — this must NOT throw
		mr.status = "In Progress"
		mr.save(ignore_permissions=True)
		self.assertEqual(mr.status, "In Progress")

		# But cannot move to Completed without approval
		mr.status = "Completed"
		self.assertRaises(frappe.ValidationError, mr.save)

	def test_approval_gate_allows_progress_when_approved(self):
		"""Test that moving to In Progress is allowed after manager approval."""
		item = create_test_item("_Test MR Part G", 6000)
		technician = create_test_employee()

		mr = create_maintenance_request(
			parts=[{"item": item, "quantity": 2, "rate": 6000}],
			technician=technician,
		)

		self.assertEqual(mr.requires_approval, 1)

		# Approve parts
		mr.parts_approved = 1
		mr.status = "In Progress"
		mr.save(ignore_permissions=True)

		self.assertEqual(mr.status, "In Progress")
		self.assertTrue(mr.approved_by)
		self.assertTrue(mr.approval_date)

	def test_approval_gate_blocks_completed(self):
		"""Test that Completed status is also blocked without approval."""
		item = create_test_item("_Test MR Part H", 8000)

		mr = create_maintenance_request(
			parts=[{"item": item, "quantity": 2, "rate": 8000}],
		)

		mr.status = "Completed"
		self.assertRaises(frappe.ValidationError, mr.save)

	def test_approval_not_needed_at_threshold(self):
		"""Test that exactly PKR 10,000 does not require approval."""
		item = create_test_item("_Test MR Part I", 5000)

		mr = create_maintenance_request(
			parts=[{"item": item, "quantity": 2, "rate": 5000}],
		)

		self.assertEqual(mr.total_parts_cost, 10000)
		self.assertEqual(mr.requires_approval, 0)

	def test_assigned_date_set_on_assignment(self):
		"""Test that assigned_date is populated when status changes to Assigned."""
		technician = create_test_employee()

		mr = create_maintenance_request(technician=technician)
		mr.status = "Assigned"
		mr.save(ignore_permissions=True)

		self.assertEqual(mr.assigned_date, nowdate())

	def test_completion_date_set(self):
		"""Test that completion_date is set when status = Completed."""
		mr = create_maintenance_request()
		mr.status = "Completed"
		mr.work_done = "Fixed the issue"
		mr.hours_spent = 3
		mr.save(ignore_permissions=True)

		self.assertEqual(mr.completion_date, nowdate())

	def test_signoff_date_set(self):
		"""Test that signoff_date and signed_off_by are set on Sign Off."""
		mr = create_maintenance_request()
		mr.status = "Signed Off"
		mr.work_done = "Fixed the issue"
		mr.hours_spent = 3
		mr.save(ignore_permissions=True)

		self.assertEqual(mr.signoff_date, nowdate())
		self.assertTrue(mr.signed_off_by)

	def test_create_sales_invoice(self):
		"""Test Sales Invoice creation from a signed-off request."""
		ensure_test_company()
		item = create_test_item("_Test MR Part J", 1000)

		mr = create_maintenance_request(
			parts=[{"item": item, "quantity": 2, "rate": 1000}],
			service_charge=1500,
		)
		mr.status = "Signed Off"
		mr.work_done = "Replaced parts"
		mr.hours_spent = 2
		mr.save(ignore_permissions=True)

		# Create Sales Invoice
		si_name = mr.create_sales_invoice()
		self.assertTrue(si_name)

		si = frappe.get_doc("Sales Invoice", si_name)
		self.assertEqual(si.customer, mr.customer)

		# Check items - should have parts + service charge
		self.assertEqual(len(si.items), 2)  # 1 part + 1 service charge
		self.assertEqual(si.items[0].item_code, item)
		self.assertEqual(si.items[0].qty, 2)
		self.assertEqual(si.items[0].rate, 1000)

		# Service charge line
		self.assertEqual(si.items[1].qty, 1)
		self.assertEqual(si.items[1].rate, 1500)

		# Check back-link
		mr.reload()
		self.assertEqual(mr.sales_invoice, si_name)
		self.assertEqual(mr.status, "Billed")

	def test_create_sales_invoice_only_from_signed_off(self):
		"""Test that invoice can only be created from Signed Off status."""
		mr = create_maintenance_request()

		self.assertRaises(frappe.ValidationError, mr.create_sales_invoice)

	def test_duplicate_invoice_prevented(self):
		"""Test that a second invoice cannot be created for the same request."""
		ensure_test_company()
		item = create_test_item("_Test MR Part K", 500)

		mr = create_maintenance_request(
			parts=[{"item": item, "quantity": 1, "rate": 500}],
		)
		mr.status = "Signed Off"
		mr.work_done = "Done"
		mr.hours_spent = 1
		mr.save(ignore_permissions=True)

		mr.create_sales_invoice()
		mr.reload()

		# Try to create again - should fail (already has invoice)
		self.assertRaises(frappe.ValidationError, mr.create_sales_invoice)

	def test_invoice_auto_created_on_billed_status(self):
		"""Test that Sales Invoice is auto-created when status changes to Billed via workflow."""
		ensure_test_company()
		item = create_test_item("_Test MR Part N", 1500)

		mr = create_maintenance_request(
			parts=[{"item": item, "quantity": 1, "rate": 1500}],
			service_charge=500,
		)
		mr.work_done = "Fixed"
		mr.hours_spent = 1

		# Simulate workflow directly setting status to Billed (as the workflow action does)
		mr.status = "Billed"
		mr.save(ignore_permissions=True)

		mr.reload()
		self.assertTrue(mr.sales_invoice)
		self.assertEqual(mr.status, "Billed")

		si = frappe.get_doc("Sales Invoice", mr.sales_invoice)
		self.assertEqual(si.customer, mr.customer)
		self.assertEqual(len(si.items), 2)  # part + service charge

	def test_no_parts_no_approval_required(self):
		"""Test that no parts means no approval required."""
		mr = create_maintenance_request()
		self.assertEqual(mr.total_parts_cost, 0)
		self.assertEqual(mr.requires_approval, 0)

	def test_service_charge_only_invoice(self):
		"""Test invoice with only service charge (no parts)."""
		ensure_test_company()
		mr = create_maintenance_request(service_charge=5000)
		mr.status = "Signed Off"
		mr.work_done = "Inspection completed"
		mr.hours_spent = 1
		mr.save(ignore_permissions=True)

		si_name = mr.create_sales_invoice()
		si = frappe.get_doc("Sales Invoice", si_name)

		# Only service charge line
		self.assertEqual(len(si.items), 1)
		self.assertEqual(si.items[0].rate, 5000)

	def test_status_transitions_full_flow(self):
		"""Test the complete happy-path flow: Draft -> Assigned -> In Progress -> Completed -> Signed Off -> Billed."""
		ensure_test_company()
		item = create_test_item("_Test MR Part L", 2000)
		technician = create_test_employee()

		# Step 1: Create in Draft
		mr = create_maintenance_request(
			parts=[{"item": item, "quantity": 1, "rate": 2000}],
			technician=technician,
		)
		self.assertEqual(mr.status, "Draft")

		# Step 2: Assign
		mr.status = "Assigned"
		mr.save(ignore_permissions=True)
		self.assertEqual(mr.status, "Assigned")
		self.assertEqual(mr.assigned_date, nowdate())

		# Step 3: Start Work
		mr.status = "In Progress"
		mr.save(ignore_permissions=True)
		self.assertEqual(mr.status, "In Progress")

		# Step 4: Complete (no approval needed as cost <= 10,000)
		mr.work_done = "Replaced filter"
		mr.hours_spent = 2
		mr.status = "Completed"
		mr.save(ignore_permissions=True)
		self.assertEqual(mr.status, "Completed")

		# Step 5: Sign Off
		mr.customer_remarks = "Good work"
		mr.status = "Signed Off"
		mr.save(ignore_permissions=True)
		self.assertEqual(mr.status, "Signed Off")

		# Step 6: Create Invoice -> Billed
		si_name = mr.create_sales_invoice()
		mr.reload()
		self.assertEqual(mr.status, "Billed")
		self.assertTrue(mr.sales_invoice)

	def test_approval_flow(self):
		"""Test the approval flow with parts > PKR 10,000."""
		item = create_test_item("_Test MR Part M", 6000)
		technician = create_test_employee()

		mr = create_maintenance_request(
			parts=[{"item": item, "quantity": 2, "rate": 6000}],
			technician=technician,
		)
		self.assertEqual(mr.requires_approval, 1)

		# Technician can save in In Progress (to add parts)
		mr.status = "In Progress"
		mr.save(ignore_permissions=True)
		self.assertEqual(mr.status, "In Progress")

		# But cannot complete without approval
		mr.work_done = "Replaced expensive parts"
		mr.hours_spent = 5
		mr.status = "Completed"
		self.assertRaises(frappe.ValidationError, mr.save)

		# Reload after failed save
		mr.reload()

		# Go to Awaiting Approval
		mr.status = "Awaiting Approval"
		mr.save(ignore_permissions=True)
		self.assertEqual(mr.status, "Awaiting Approval")

		# Manager approves
		mr.parts_approved = 1
		mr.status = "In Progress"
		mr.save(ignore_permissions=True)
		self.assertEqual(mr.status, "In Progress")
		self.assertTrue(mr.approved_by)

		# Now complete works
		mr.work_done = "Replaced expensive parts"
		mr.hours_spent = 5
		mr.status = "Completed"
		mr.save(ignore_permissions=True)
		self.assertEqual(mr.status, "Completed")
