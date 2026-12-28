import frappe


def execute():
	# v15 always hid them; on v16 a setting does, which is off on sites that come from v15
	frappe.db.set_single_value("System Settings", "hide_empty_read_only_fields", 1)
	frappe.db.set_default("hide_empty_read_only_fields", 1)
