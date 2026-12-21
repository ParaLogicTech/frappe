import frappe


def execute():
	# The fork kept uploads private on v15 without a setting; on v16 that rule follows this setting
	frappe.db.set_single_value("System Settings", "only_allow_system_managers_to_upload_public_files", 1)
