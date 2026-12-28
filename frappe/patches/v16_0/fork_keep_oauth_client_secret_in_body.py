import frappe


def execute():
	"""Existing OAuth clients had to send their secret in the request body, so keep that as their method."""
	frappe.db.set_value(
		"OAuth Client",
		{"token_endpoint_auth_method": "Client Secret Basic"},
		"token_endpoint_auth_method",
		"Client Secret Post",
		update_modified=False,
	)
