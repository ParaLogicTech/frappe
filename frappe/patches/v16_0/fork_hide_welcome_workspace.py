import frappe


def execute():
	"""Hide v15's Welcome Workspace. v15 only used it when a user had no other workspace; v16 no longer has it, but
	would list the record left on migrated sites for everyone."""
	if frappe.db.exists("Workspace", {"name": "Welcome Workspace", "is_hidden": 0}):
		frappe.db.set_value("Workspace", "Welcome Workspace", "is_hidden", 1, update_modified=False)
