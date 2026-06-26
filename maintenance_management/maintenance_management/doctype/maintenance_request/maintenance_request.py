import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import nowdate, flt


PARTS_APPROVAL_THRESHOLD = 10000
SERVICE_ITEM_CODE = "SVC-MAINTENANCE"


class MaintenanceRequest(Document):
	def validate(self):
		self.calculate_totals()
		self.check_approval_requirement()
		self.validate_approval_gate()

	def calculate_totals(self):
		"""Calculate amount for each part row and total parts cost."""
		total_parts = 0
		for row in self.parts_used:
			row.amount = flt(row.quantity) * flt(row.rate)
			total_parts += row.amount

		self.total_parts_cost = total_parts
		self.total_amount = flt(self.total_parts_cost) + flt(self.service_charge)

	def check_approval_requirement(self):
		"""Set requires_approval flag if total parts cost exceeds threshold."""
		self.requires_approval = 1 if flt(self.total_parts_cost) > PARTS_APPROVAL_THRESHOLD else 0

	def validate_approval_gate(self):
		"""Enforce the PKR 10,000 rule: cannot complete without approval.

		The technician can save parts while In Progress (so the manager can
		review them). Only block forward movement to Completed and beyond.
		"""
		if self.requires_approval and not self.parts_approved:
			if self.status in ("Completed", "Signed Off", "Billed"):
				frappe.throw(
					_(
						"Total parts cost ({0}) exceeds PKR {1}. "
						"Manager approval is required before the work can proceed."
					).format(
						frappe.format_value(self.total_parts_cost, {"fieldtype": "Currency"}),
						frappe.format_value(PARTS_APPROVAL_THRESHOLD, {"fieldtype": "Currency"}),
					)
				)

	def before_save(self):
		if self.parts_approved and not self.approved_by:
			self.approved_by = frappe.session.user
			self.approval_date = nowdate()

		if self.status == "Assigned" and self.technician and not self.assigned_date:
			self.assigned_date = nowdate()

		if self.status == "Completed" and not self.completion_date:
			self.completion_date = nowdate()

		if self.status == "Signed Off" and not self.signoff_date:
			self.signoff_date = nowdate()
			self.signed_off_by = frappe.session.user

	def on_update(self):
		"""Auto-create Sales Invoice when workflow transitions to Billed."""
		if self.status == "Billed" and not self.sales_invoice:
			self._generate_sales_invoice()

	def _generate_sales_invoice(self):
		"""Internal method to generate the Sales Invoice."""
		company = (
			frappe.defaults.get_defaults().get("company")
			or frappe.db.get_single_value("Global Defaults", "default_company")
		)
		if not company:
			frappe.throw(_("Please set a default company in Global Defaults."))

		income_account = frappe.get_cached_value(
			"Company", company, "default_income_account"
		)
		cost_center = frappe.get_cached_value(
			"Company", company, "cost_center"
		)
		currency = frappe.get_cached_value("Company", company, "default_currency")
		debit_to = frappe.get_cached_value("Company", company, "default_receivable_account")

		si = frappe.new_doc("Sales Invoice")
		si.customer = self.customer
		si.posting_date = nowdate()
		si.due_date = nowdate()
		si.company = company
		si.currency = currency
		si.conversion_rate = 1
		si.debit_to = debit_to
		si.maintenance_request = self.name

		# Add parts as invoice items
		for part in self.parts_used:
			si.append("items", {
				"item_code": part.item,
				"item_name": part.item_name,
				"qty": part.quantity,
				"rate": part.rate,
				"amount": part.amount,
				"income_account": income_account,
				"cost_center": cost_center,
			})

		# Add service charge using the real SVC-MAINTENANCE item
		if flt(self.service_charge) > 0:
			self._ensure_service_item()
			si.append("items", {
				"item_code": SERVICE_ITEM_CODE,
				"item_name": "Maintenance Service Charge",
				"description": "Service charge for " + self.name,
				"qty": 1,
				"rate": self.service_charge,
				"amount": self.service_charge,
				"income_account": income_account,
				"cost_center": cost_center,
			})

		si.flags.ignore_permissions = True
		si.save()

		# Update self directly in DB to avoid recursion
		frappe.db.set_value("Maintenance Request", self.name, "sales_invoice", si.name)
		self.sales_invoice = si.name

		frappe.msgprint(
			_("Sales Invoice {0} created successfully.").format(
				frappe.utils.get_link_to_form("Sales Invoice", si.name)
			),
			alert=True,
		)

	@staticmethod
	def _ensure_service_item():
		"""Create the service charge item if it doesn't exist."""
		if frappe.db.exists("Item", SERVICE_ITEM_CODE):
			return

		item_group = "Services" if frappe.db.exists("Item Group", "Services") else "All Item Groups"
		item = frappe.get_doc({
			"doctype": "Item",
			"item_code": SERVICE_ITEM_CODE,
			"item_name": "Maintenance Service Charge",
			"item_group": item_group,
			"stock_uom": "Nos",
			"is_stock_item": 0,
			"description": "Standard service/labour charge for maintenance work",
		})
		item.flags.ignore_permissions = True
		item.insert()

	@frappe.whitelist()
	def create_sales_invoice(self):
		"""Create a Sales Invoice from a signed-off Maintenance Request (button action)."""
		if self.status not in ("Signed Off", "Billed"):
			frappe.throw(_("Sales Invoice can only be created for Signed Off requests."))

		if self.sales_invoice:
			frappe.throw(
				_("Sales Invoice {0} already exists for this request.").format(self.sales_invoice)
			)

		self._generate_sales_invoice()

		if self.status == "Signed Off":
			frappe.db.set_value("Maintenance Request", self.name, "status", "Billed")
			self.status = "Billed"

		return self.sales_invoice
