# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
import frappe
from frappe.model.mapper import get_mapped_doc
from frappe.tests import IntegrationTestCase


class TestMapper(IntegrationTestCase):
	def test_source_document(self):
		todo = frappe.get_doc(doctype="ToDo", description="Saved").insert()
		todo.description = "Not saved"
		table_maps = {"ToDo": {"doctype": "Note", "field_map": {"description": "title"}}}

		# a document is used as it is, a name is loaded
		for cached in (False, True):
			self.assertEqual(get_mapped_doc("ToDo", todo, table_maps, cached=cached).title, "Not saved")
			self.assertEqual(get_mapped_doc("ToDo", todo.name, table_maps, cached=cached).title, "Saved")
