import re

import frappe


def execute():
	"""Point the website's, the portal's and the roles' home pages to /desk. v16 moved the desk there from /app, and
	the redirect from /app doesn't apply to the home page, so "/" would be a 404."""
	for doctype, field in (("Website Settings", "home_page"), ("Portal Settings", "default_portal_home")):
		if home_page := get_desk_home_page(frappe.db.get_single_value(doctype, field)):
			frappe.db.set_single_value(doctype, field, home_page, update_modified=False)

	for role in frappe.get_all("Role", filters={"home_page": ("is", "set")}, fields=["name", "home_page"]):
		if home_page := get_desk_home_page(role.home_page):
			frappe.db.set_value("Role", role.name, "home_page", home_page, update_modified=False)


def get_desk_home_page(home_page: str | None) -> str | None:
	if match := re.fullmatch(r"/?app(/.*)?", (home_page or "").strip()):
		return "/desk" + (match[1] or "").rstrip("/")
