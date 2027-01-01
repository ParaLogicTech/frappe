# Copyright (c) 2020, Frappe Technologies and Contributors
# License: MIT. See LICENSE
from unittest.mock import patch

import frappe
from frappe.core.doctype.user.test_user import test_user
from frappe.desk.doctype.number_card.number_card import (
	get_cards_for_user,
	get_permission_query_conditions,
	get_result,
)
from frappe.tests.utils import FrappeTestCase


class TestNumberCard(FrappeTestCase):
	def get_user_result(self, function, fieldname):
		doc = {"function": function, "document_type": "User", "aggregate_function_based_on": fieldname}
		return get_result(doc, [["User", "name", "=", frappe.session.user]])

	def test_get_result_aggregates_numeric_field(self):
		frappe.set_user("Administrator")
		self.assertEqual(self.get_user_result("Sum", "enabled"), 1)

	def test_get_result_rejects_sql_expression(self):
		frappe.set_user("Administrator")
		for fieldname in ("length(name)", "ascii(substring(api_key,1,1))", "enabled) + (1", "name", ""):
			with self.subTest(fieldname=fieldname), self.assertRaises(frappe.PermissionError):
				self.get_user_result("Sum", fieldname)

	def test_get_result_rejects_field_above_permlevel(self):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": "test_number_card_permlevel@example.com",
				"first_name": "Number Card",
				"user_type": "System User",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "User", user.name, force=True, ignore_permissions=True)
		self.addCleanup(frappe.set_user, "Administrator")

		frappe.set_user(user.name)
		self.assertEqual(self.get_user_result("Sum", "enabled"), 1)
		# login_after is permlevel 1, which only System Manager can read
		with self.assertRaises(frappe.PermissionError):
			self.get_user_result("Sum", "login_after")

	def test_permission_condition_escapes_report_names(self):
		report_name = "Test Backslash Report\\"
		hook = "frappe.desk.doctype.number_card.number_card.get_allowed_report_names"

		with (
			test_user(roles=["Desk User"]) as user,
			self.set_user(user.name),
			patch(hook, return_value={report_name}),
		):
			condition = get_permission_query_conditions()

		self.assertIn(frappe.db.escape(report_name, percent=False), condition)
		frappe.db.sql(f"select name from `tabNumber Card` where {condition}")

	def test_link_search_hides_cards_from_blocked_modules(self):
		user = "test2@example.com"
		blocked_module = "Contacts"
		blocked_card_name = "Test Blocked Module Card"
		allowed_card_name = "Test No Module Card"

		frappe.set_user("Administrator")

		admin_blocked = frappe.get_cached_doc("User", "Administrator").get_blocked_modules()
		self.assertNotIn(blocked_module, admin_blocked, f"{blocked_module} globally blocked — test invalid")

		for card_name in (blocked_card_name, allowed_card_name):
			frappe.delete_doc("Number Card", card_name, ignore_missing=True, force=True)
			self.addCleanup(
				lambda c=card_name: frappe.delete_doc("Number Card", c, ignore_missing=True, force=True)
			)

		user_doc = frappe.get_doc("User", user)
		if blocked_module not in {d.module for d in user_doc.block_modules}:
			user_doc.append("block_modules", {"module": blocked_module})
			user_doc.save(ignore_permissions=True)
			frappe.clear_document_cache("User", user)

		def restore_blocks():
			doc = frappe.get_doc("User", user)
			doc.block_modules = {d for d in doc.block_modules if d.module != blocked_module}
			doc.save(ignore_permissions=True)
			frappe.clear_document_cache("User", user)

		self.addCleanup(restore_blocks)

		frappe.get_doc(
			{
				"doctype": "Number Card",
				"label": blocked_card_name,
				"type": "Document Type",
				"document_type": "ToDo",
				"function": "Count",
				"is_public": 1,
				"module": blocked_module,
			}
		).insert(ignore_permissions=True)

		frappe.get_doc(
			{
				"doctype": "Number Card",
				"label": allowed_card_name,
				"type": "Document Type",
				"document_type": "ToDo",
				"function": "Count",
				"is_public": 1,
			}
		).insert(ignore_permissions=True)

		frappe.set_user(user)
		try:
			blocked_results = get_cards_for_user(
				doctype="Number Card",
				txt=blocked_card_name,
				searchfield="name",
				start=0,
				page_len=20,
				filters={},
			)
			allowed_results = get_cards_for_user(
				doctype="Number Card",
				txt=allowed_card_name,
				searchfield="name",
				start=0,
				page_len=20,
				filters={},
			)
		finally:
			frappe.set_user("Administrator")

		self.assertEqual([row[0] for row in blocked_results], [])
		self.assertEqual([row[0] for row in allowed_results], [allowed_card_name])
