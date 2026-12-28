# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE
from unittest.mock import patch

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

	def test_no_copy_on_either_side(self):
		todo = frappe.get_doc(doctype="ToDo", description="Copied", title="Copied")
		table_maps = {"ToDo": {"doctype": "Note"}}
		self.assertEqual(get_mapped_doc("ToDo", todo, table_maps).title, "Copied")

		for doctype in ("ToDo", "Note"):
			with patch.object(frappe.get_meta(doctype).get_field("title"), "no_copy", 1):
				self.assertFalse(get_mapped_doc("ToDo", todo, table_maps).title)

				# an explicit field map still wins
				mapped = {"ToDo": {"doctype": "Note", "field_map": {"description": "title"}}}
				self.assertEqual(get_mapped_doc("ToDo", todo, mapped).title, "Copied")
