import re

import frappe


def execute():
	"""Point the website's home page to /desk. v16 moved the desk there from /app, and the redirect from /app doesn't
	apply to the home page, so "/" would be a 404."""
	home_page = frappe.db.get_single_value("Website Settings", "home_page") or ""
	if match := re.fullmatch(r"/?app(/.*)?", home_page.strip()):
		frappe.db.set_single_value(
			"Website Settings", "home_page", "/desk" + (match[1] or "").rstrip("/"), update_modified=False
		)
