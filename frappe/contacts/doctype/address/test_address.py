# Copyright (c) 2015, Frappe Technologies and Contributors
# License: MIT. See LICENSE
from functools import partial
from unittest.mock import patch

import frappe
from frappe.contacts.doctype.address.address import (
	address_query,
	get_address_display,
	get_address_list,
	get_default_address,
	get_list_context,
)
from frappe.permissions import add_permission, update_permission_property
from frappe.tests import IntegrationTestCase


class TestAddress(IntegrationTestCase):
	def create_test_address(self, address_title="_Test Address", address_type="Office"):
		if not frappe.db.exists("Address Template", "India"):
			frappe.get_doc({"doctype": "Address Template", "country": "India", "is_default": 1}).insert()

		address = frappe.db.get_value(
			"Address", {"address_title": address_title, "address_type": address_type}
		)
		if not address:
			address = (
				frappe.get_doc(
					{
						"address_line1": "_Test Address Line 1",
						"address_title": address_title,
						"address_type": address_type,
						"city": "_Test City",
						"state": "Test State",
						"country": "India",
						"doctype": "Address",
						"is_primary_address": 1,
						"phone": "+91 0000000000",
					}
				)
				.insert()
				.name
			)

		return address

	def test_template_works(self):
		self.create_test_address()

		address = frappe.get_list("Address")[0].name
		display = get_address_display(frappe.get_doc("Address", address).as_dict())
		self.assertTrue(display)

	def link_to_session_user(self, *addresses):
		"""The portal list shows the addresses of the parties the user's contacts are linked to."""
		user = frappe.session.user
		link = {"link_doctype": "User", "link_name": user}
		frappe.get_doc(doctype="Contact", first_name="_Test Address List", user=user, links=[link]).insert()
		for address in addresses:
			frappe.get_doc("Address", address).append("links", link).save()

	def test_get_address_list_sets_display(self):
		address = self.create_test_address()
		self.link_to_session_user(address)

		rows = get_address_list("Address", None, [["name", "=", address]], 0)

		self.assertEqual(rows[0].name, address)
		self.assertEqual(rows[0].address_display, get_address_display(rows[0]))

	def test_get_address_list_accepts_dict_filters(self):
		address = self.create_test_address()
		self.link_to_session_user(address)

		rows = get_address_list("Address", None, frappe._dict(name=address), 0)

		self.assertEqual(rows[0].name, address)
		self.assertEqual(rows[0].address_display, get_address_display(rows[0]))

	def test_get_address_list_reuses_address_templates(self):
		addresses = {
			self.create_test_address(),
			self.create_test_address(address_title="_Test Address Two"),
		}
		self.link_to_session_user(*addresses)

		with patch.object(frappe.db, "get_value", wraps=frappe.db.get_value) as get_value:
			rows = get_address_list("Address", None, [["name", "in", list(addresses)]], 0)

		self.assertEqual({row.name for row in rows}, addresses)
		address_template_calls = [
			call for call in get_value.call_args_list if call.args and call.args[0] == "Address Template"
		]
		self.assertEqual(address_template_calls, [])

	def test_get_address_list_only_shows_the_users_parties(self):
		address = self.create_test_address(address_title="_Test Unlinked Address")
		self.assertNotIn(address, [row.name for row in get_address_list("Address", None, [], 0)])

	def test_get_list_context_preserves_page_template(self):
		context = get_list_context(frappe._dict(template="www/portal.html"))

		self.assertEqual(context.template, "www/portal.html")
		self.assertEqual(context.list_template, "templates/includes/list/list.html")

	def test_address_query(self):
		def query(doctype="Address", txt="", searchfield="name", start=0, page_len=20, filters=None):
			if filters is None:
				filters = {"link_doctype": "User", "link_name": "Administrator"}
			return address_query(doctype, txt, searchfield, start, page_len, filters)

		frappe.get_doc(
			{
				"address_title": "Administrator",
				"address_type": "Billing",
				"address_line1": "1",
				"city": "Mumbai",
				"state": "Maharashtra",
				"country": "India",
				"doctype": "Address",
				"links": [
					{
						"link_doctype": "User",
						"link_name": "Administrator",
					}
				],
			}
		).insert()

		self.assertGreaterEqual(len(query(txt="Admin")), 1)
		self.assertEqual(len(query(txt="what_zyx")), 0)
		self.assertEqual(len(query(filters={"link_doctype": "User", "link_name": "_Test No Address"})), 0)

	def test_address_query_with_only_select_permission(self):
		address = frappe.get_doc(
			{
				"address_title": "_Test Select Only Address",
				"address_line1": "1",
				"city": "Mumbai",
				"country": "India",
				"doctype": "Address",
				"links": [{"link_doctype": "User", "link_name": "Administrator"}],
			}
		).insert()

		role = frappe.new_doc("Role", role_name=frappe.generate_hash()).insert().name
		add_permission("Address", role, 0, ptype="select")
		update_permission_property("Address", role, 0, "read", 0, validate=False)
		# "All" grants owner-only read, which would lift the user above select
		update_permission_property("Address", "All", 0, "read", 0, validate=False)
		user = frappe.get_doc(
			doctype="User",
			email=f"select-{frappe.generate_hash(length=8)}@example.com",
			first_name="Select Only",
			send_welcome_email=0,
			roles=[{"role": role}],
		).insert()

		filters = {"link_doctype": "User", "link_name": "Administrator"}
		with self.set_user(user.name):
			results = address_query("Address", address.name, "name", 0, 10, filters)
		self.assertEqual(results[0][0], address.name)

	def test_default_address_is_not_a_disabled_one(self):
		todo = frappe.get_doc({"doctype": "ToDo", "description": "_Test default address"}).insert()

		def make_address(**kwargs):
			return frappe.get_doc(
				{
					"doctype": "Address",
					"address_title": "_Test Default Address",
					"address_type": "Billing",
					"address_line1": "Line 1",
					"city": "City",
					"country": "India",
					"links": [{"link_doctype": "ToDo", "link_name": todo.name}],
					**kwargs,
				}
			).insert()

		disabled = make_address(is_primary_address=1)
		disabled.db_set("disabled", 1)
		self.assertIsNone(get_default_address("ToDo", todo.name))

		enabled = make_address()
		self.assertEqual(get_default_address("ToDo", todo.name), enabled.name)
