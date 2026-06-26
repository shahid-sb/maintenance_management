frappe.ui.form.on("Maintenance Request", {
	refresh(frm) {
		// --- Action Buttons ---
		if (frm.doc.status === "Signed Off" && !frm.doc.sales_invoice) {
			frm.add_custom_button(__("Create Sales Invoice"), function () {
				frappe.call({
					method: "create_sales_invoice",
					doc: frm.doc,
					freeze: true,
					freeze_message: __("Creating Sales Invoice..."),
					callback: function (r) {
						if (r.message) {
							frm.reload_doc();
						}
					},
				});
			}, __("Actions"));
		}

		if (frm.doc.sales_invoice) {
			frm.add_custom_button(__("View Sales Invoice"), function () {
				frappe.set_route("Form", "Sales Invoice", frm.doc.sales_invoice);
			}).addClass("btn-primary-dark");

			frm.dashboard.add_indicator(
				__("Sales Invoice: {0}", [frm.doc.sales_invoice]),
				"green"
			);
		}

		if (frm.doc.status === "Billed" && !frm.doc.sales_invoice) {
			frm.reload_doc();
		}

		// --- Role-based field restrictions ---
		apply_field_restrictions(frm);
	},

	validate(frm) {
		calculate_totals(frm);
		check_approval_requirement(frm);
	},

	service_charge(frm) {
		calculate_totals(frm);
	},
});

frappe.ui.form.on("Parts Used", {
	quantity(frm, cdt, cdn) {
		calculate_row_amount(frm, cdt, cdn);
	},

	rate(frm, cdt, cdn) {
		calculate_row_amount(frm, cdt, cdn);
	},

	item(frm, cdt, cdn) {
		let row = locals[cdt][cdn];
		if (row.item) {
			frappe.db.get_value("Item", row.item, "standard_rate", (r) => {
				if (r && r.standard_rate) {
					frappe.model.set_value(cdt, cdn, "rate", r.standard_rate);
				}
			});
		}
	},

	parts_used_remove(frm) {
		calculate_totals(frm);
	},
});

// ===== Field restriction logic =====

function apply_field_restrictions(frm) {
	const is_manager = frappe.user.has_role("Maintenance Manager");
	const is_user = frappe.user.has_role("Maintenance User");
	const status = frm.doc.status;

	// All fields that are always read-only (computed or system-set)
	const always_readonly = [
		"customer_name", "equipment_name", "technician_name",
		"total_parts_cost", "requires_approval", "approved_by",
		"approval_date", "assigned_date", "completion_date",
		"signoff_date", "signed_off_by", "total_amount", "sales_invoice",
	];
	always_readonly.forEach((f) => frm.set_df_property(f, "read_only", 1));

	// ---------- Billed / Cancelled = everything locked ----------
	if (["Billed", "Cancelled"].includes(status)) {
		frm.disable_form();
		return;
	}

	// ---------- Manager: full unrestricted access ----------
	if (is_manager) {
		frm.toggle_reqd("technician", !["Draft", "Cancelled"].includes(status));
		frm.toggle_reqd("work_done", ["Completed", "Signed Off", "Billed"].includes(status));
		frm.toggle_reqd("hours_spent", ["Completed", "Signed Off", "Billed"].includes(status));
		return;
	}

	// ---------- Maintenance User (technician) restrictions ----------
	// Technician field: always read-only for user (manager assigns)
	frm.set_df_property("technician", "read_only", 1);

	// Parts approval: always read-only for user (manager approves)
	frm.set_df_property("parts_approved", "read_only", 1);

	// Customer remarks: read-only for user (manager fills during sign-off)
	frm.set_df_property("customer_remarks", "read_only", 1);

	// Service charge: read-only for user (manager sets)
	frm.set_df_property("service_charge", "read_only", 1);

	// Request details: User can edit in Draft only
	const can_edit_request = status === "Draft";
	["customer", "equipment", "priority", "request_date", "issue_description"].forEach((f) => {
		frm.set_df_property(f, "read_only", can_edit_request ? 0 : 1);
	});

	// Parts: User can add/edit in In Progress or Awaiting Approval
	const can_edit_parts = ["In Progress", "Awaiting Approval"].includes(status);
	frm.set_df_property("parts_used", "read_only", can_edit_parts ? 0 : 1);

	// Work done & hours: User can edit in In Progress
	const can_edit_work = status === "In Progress";
	["work_done", "hours_spent"].forEach((f) => {
		frm.set_df_property(f, "read_only", can_edit_work ? 0 : 1);
	});

	// --- Required field indicators ---
	frm.toggle_reqd("technician", !["Draft", "Cancelled"].includes(status));
	frm.toggle_reqd("work_done", ["Completed", "Signed Off", "Billed"].includes(status));
	frm.toggle_reqd("hours_spent", ["Completed", "Signed Off", "Billed"].includes(status));
}

function calculate_row_amount(frm, cdt, cdn) {
	let row = locals[cdt][cdn];
	row.amount = flt(row.quantity) * flt(row.rate);
	frm.refresh_field("parts_used");
	calculate_totals(frm);
}

function calculate_totals(frm) {
	let total_parts = 0;
	(frm.doc.parts_used || []).forEach((row) => {
		total_parts += flt(row.amount);
	});
	frm.set_value("total_parts_cost", total_parts);
	frm.set_value("total_amount", total_parts + flt(frm.doc.service_charge));
}

function check_approval_requirement(frm) {
	const threshold = 10000;
	if (flt(frm.doc.total_parts_cost) > threshold) {
		frm.set_value("requires_approval", 1);
		if (!frm.doc.parts_approved) {
			frappe.msgprint({
				title: __("Manager Approval Required"),
				indicator: "orange",
				message: __(
					"Total parts cost ({0}) exceeds PKR {1}. Manager approval is required before work can proceed.",
					[format_currency(frm.doc.total_parts_cost), format_currency(threshold)]
				),
			});
		}
	} else {
		frm.set_value("requires_approval", 0);
	}
}
