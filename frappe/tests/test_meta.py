# Copyright (c) 2024, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE

import frappe
from frappe.tests import IntegrationTestCase


def grant_level_1(meta):
	"""Give the roles that read the DocType read at level 1 too, as an app's hook function would."""
	return [{"role": p.role, "permlevel": 1, "read": 1} for p in meta.permissions if not p.permlevel]


def grant_nothing(meta):
	return None


class TestAdditionalDocTypePermissions(IntegrationTestCase):
	"""fork: the `additional_doctype_permissions` hook (frappe/model/meta.py)"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		from frappe.core.doctype.doctype.test_doctype import new_doctype

		cls.doctype = (
			new_doctype(
				fields=[{"label": "Secret", "fieldname": "secret", "fieldtype": "Data", "permlevel": 1}],
				permissions=[{"role": "Desk User", "read": 1}],
			)
			.insert()
			.name
		)

	def get_meta(self, hooks):
		with self.patch_hooks({"additional_doctype_permissions": {self.doctype: hooks}}):
			meta = frappe.get_meta(self.doctype, cached=False)
		self.addCleanup(frappe.clear_cache, doctype=self.doctype)
		return meta

	def test_function_returns_rows(self):
		meta = self.get_meta(["frappe.tests.test_meta.grant_level_1", {"role": "System Manager", "read": 1}])

		self.assertEqual(
			[(p.role, p.permlevel or 0) for p in meta.permissions],
			[("Desk User", 0), ("Desk User", 1), ("System Manager", 0)],
		)
		self.assertEqual(meta.permissions[1].doctype, "Custom DocPerm")
		self.assertIn(1, meta.get_permlevel_access("read", user="test@example.com"))

	def test_function_returning_nothing_adds_no_rows(self):
		meta = self.get_meta(["frappe.tests.test_meta.grant_nothing"])
		self.assertEqual([(p.role, p.permlevel or 0) for p in meta.permissions], [("Desk User", 0)])
