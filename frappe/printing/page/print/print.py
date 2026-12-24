import frappe
from frappe import _


@frappe.whitelist()
def get_print_styles():
	return frappe.get_all("Print Style", filters={"disabled": 0}, pluck="name", order_by="creation asc")


@frappe.whitelist()
def get_print_settings_to_show(doctype: str, docname: str):
	# a missing document gets the same error as a forbidden one, so callers can't probe which exist
	try:
		doc = frappe.get_doc(doctype, docname)
	except frappe.DoesNotExistError:
		frappe.clear_last_message()
		doc = None

	if not doc or not doc.has_permission("read"):
		frappe.throw(_("No permission to read {0} {1}").format(_(doctype), docname), frappe.PermissionError)
	print_settings = frappe.get_single("Print Settings")

	fields = doc.run_method("get_print_settings") or []

	print_settings_fields = []
	for fieldname in fields:
		df = doc.meta.get_field(fieldname)
		if df:
			df.default = doc.get(fieldname)

		if not df:
			df = print_settings.meta.get_field(fieldname)
			df.default = print_settings.get(fieldname)

		if not df:
			continue

		print_settings_fields.append(df)

	return print_settings_fields
