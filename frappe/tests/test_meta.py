# Copyright (c) 2024, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE

import frappe
from frappe.model.meta import get_field_precision
from frappe.tests.utils import FrappeTestCase, change_settings, patch_hooks


class TestFieldPrecision(FrappeTestCase):
	def setUp(self):
		for currency, number_format in (("BHD", "#,###.###"), ("AED", "#,###.##")):
			if frappe.db.exists("Currency", currency):
				frappe.db.set_value("Currency", currency, "number_format", number_format)
			else:
				frappe.get_doc(
					doctype="Currency", currency_name=currency, number_format=number_format
				).insert()

		self.df = frappe._dict(fieldtype="Currency", fieldname="grand_total", options="currency")

	def invoice(self, currency):
		return frappe._dict(doctype="Sales Invoice", name=f"ACC-SINV-2024-{currency}", currency=currency)

	@change_settings(
		"System Settings",
		{"currency_precision": "", "number_format": "#,###.##", "use_number_format_from_currency": 1},
	)
	def test_precision_from_row_currency(self):
		self.assertEqual(get_field_precision(self.df, self.invoice("BHD")), 3)
		self.assertEqual(get_field_precision(self.df, self.invoice("AED")), 2)
		self.assertEqual(get_field_precision(self.df, None, currency="BHD"), 3)

	@change_settings(
		"System Settings",
		{"currency_precision": "", "number_format": "#,###.##", "use_number_format_from_currency": 0},
	)
	def test_global_number_format_when_currency_format_is_not_used(self):
		self.assertEqual(get_field_precision(self.df, self.invoice("BHD")), 2)

	@change_settings(
		"System Settings",
		{"currency_precision": 2, "number_format": "#,###.##", "use_number_format_from_currency": 1},
	)
	def test_currency_precision_takes_precedence(self):
		self.assertEqual(get_field_precision(self.df, self.invoice("BHD")), 2)


def grant_level_1(meta):
	"""Give the roles that read the DocType read at level 1 too, as an app's hook function would."""
	return [{"role": p.role, "permlevel": 1, "read": 1} for p in meta.permissions if not p.permlevel]


def grant_nothing(meta):
	return None


class TestAdditionalDocTypePermissions(FrappeTestCase):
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
		with patch_hooks({"additional_doctype_permissions": {self.doctype: hooks}}):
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
