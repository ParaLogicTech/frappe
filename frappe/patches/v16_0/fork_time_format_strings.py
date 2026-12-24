import frappe

# The fork's v15 System Settings stored a choice; v16 stores a format string that the browser uses directly
TIME_FORMATS = {"12 Hour": "hh:mm:ss a", "24 Hour": "HH:mm:ss"}


def execute():
	singles = frappe.qb.DocType("Singles")
	country = frappe.qb.DocType("Country")
	for old, new in TIME_FORMATS.items():
		frappe.qb.update(singles).set(singles.value, new).where(
			(singles.doctype == "System Settings") & (singles.field == "time_format") & (singles.value == old)
		).run()

		frappe.qb.update(country).set(country.time_format, new).where(country.time_format == old).run()

		if frappe.db.get_default("time_format") == old:
			frappe.db.set_default("time_format", new)

	frappe.clear_cache()
