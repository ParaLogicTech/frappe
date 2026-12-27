import frappe


def execute():
	"""Delete v15's Welcome Workspace: v16 no longer has it, but would list the leftover record for everyone."""
	frappe.delete_doc("Workspace", "Welcome Workspace", force=True, ignore_missing=True)
