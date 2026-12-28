from unittest.mock import patch

import frappe
from frappe.printing.page.print.print import get_print_settings_to_show
from frappe.tests import IntegrationTestCase


def print_settings_hook(doc, method=None):
	return ["priority", "with_letterhead", "not_a_field"]


class TestPrintPage(IntegrationTestCase):
	def test_print_settings_leave_the_meta_alone(self):
		todo = frappe.get_doc(doctype="ToDo", description="Test print settings", priority="High").insert()
		hooks = {"ToDo": {"get_print_settings": [f"{__name__}.print_settings_hook"]}}
		with patch.dict(frappe.get_doc_hooks(), hooks):
			fields = get_print_settings_to_show("ToDo", todo.name)

		self.assertEqual([df["fieldname"] for df in fields], ["priority", "with_letterhead"])
		self.assertEqual(fields[0]["default"], "High")
		self.assertEqual(frappe.get_meta("ToDo").get_field("priority").default, "Medium")

	def test_print_settings_hide_whether_document_exists(self):
		error_log = frappe.get_doc({"doctype": "Error Log", "error": "test print settings"}).insert(
			ignore_permissions=True
		)
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": "test_print_settings@example.com",
				"first_name": "Print Settings",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "User", user.name, force=True, ignore_permissions=True)
		self.addCleanup(frappe.set_user, "Administrator")

		frappe.set_user("Administrator")
		self.assertIsInstance(get_print_settings_to_show("Error Log", error_log.name), list)

		frappe.set_user(user.name)
		messages = []
		for docname in (error_log.name, "does-not-exist"):
			with self.assertRaises(frappe.PermissionError) as cm:
				get_print_settings_to_show("Error Log", docname)
			messages.append(str(cm.exception).replace(docname, ""))

		self.assertEqual(messages[0], messages[1])
