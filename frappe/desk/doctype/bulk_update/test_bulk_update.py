# Copyright (c) 2023, Frappe Technologies and Contributors
# See LICENSE

import time
from datetime import timedelta
from unittest.mock import patch

from rq.timeouts import JobTimeoutException
from rq.utils import utcnow

import frappe
from frappe import _
from frappe.core.doctype.doctype.test_doctype import new_doctype
from frappe.desk.doctype.bulk_update.bulk_update import (
	_bulk_action,
	_bulk_action_in_background,
	submit_cancel_or_update_docs,
)
from frappe.model.document import Document
from frappe.tests.utils import FrappeTestCase, timeout


class TestBulkUpdate(FrappeTestCase):
	@classmethod
	def setUpClass(cls) -> None:
		super().setUpClass()
		cls.doctype = new_doctype(is_submittable=1, custom=1).insert().name
		frappe.db.commit()
		for _i in range(50):
			frappe.new_doc(cls.doctype, some_fieldname=frappe.mock("name")).insert()

	@timeout()
	def wait_for_assertion(self, assertion):
		"""Wait till an assertion becomes True"""
		while True:
			if assertion():
				break
			time.sleep(0.2)

	def test_bulk_submit_in_background(self):
		unsubmitted = frappe.get_all(self.doctype, {"docstatus": 0}, limit=5, pluck="name")
		failed = submit_cancel_or_update_docs(self.doctype, unsubmitted, action="submit")
		self.assertEqual(failed, [])

		def check_docstatus(docs, status):
			frappe.db.rollback()
			matching_docs = frappe.get_all(
				self.doctype, {"docstatus": status, "name": ("in", docs)}, pluck="name"
			)
			return set(matching_docs) == set(docs)

		unsubmitted = frappe.get_all(self.doctype, {"docstatus": 0}, limit=20, pluck="name")
		submit_cancel_or_update_docs(self.doctype, unsubmitted, action="submit")

		self.wait_for_assertion(lambda: check_docstatus(unsubmitted, 1))

		submitted = frappe.get_all(self.doctype, {"docstatus": 1}, limit=20, pluck="name")
		submit_cancel_or_update_docs(self.doctype, submitted, action="cancel")
		self.wait_for_assertion(lambda: check_docstatus(submitted, 2))

	def test_background_failures_are_notified(self):
		submitted, draft = frappe.get_all(self.doctype, {"docstatus": 0}, limit=2, pluck="name")
		frappe.get_doc(self.doctype, submitted).submit()

		with patch(
			"frappe.utils.task_notification.get_current_job",
			return_value=frappe._dict({"enqueued_at": utcnow() - timedelta(minutes=2)}),
		):
			_bulk_action_in_background(self.doctype, [submitted, draft], "submit", None)
			frappe.db.after_commit.run()

		notification = frappe.get_last_doc("Notification Log", {"for_user": frappe.session.user})
		self.assertIn("1 of 2 documents submitted", notification.title)
		self.assertIn(submitted, notification.description)
		self.assertIn("Document is Submitted", notification.description)
		self.assertNotIn(draft, notification.description)

	def test_bulk_action_returns_reasons(self):
		names = [frappe.get_doc(doctype="ToDo", description=f"Test {i}").insert().name for i in range(3)]
		frappe.db.set_value("ToDo", names[1], "description", "")
		frappe.msgprint(_("Not about these documents"))

		failed = _bulk_action("ToDo", names, "update", {"priority": "High"})
		self.assertEqual(list(failed), [names[1]])
		self.assertIn("Value missing for ToDo: Description", failed[names[1]])
		self.assertNotIn(_("Not about these documents"), failed[names[1]])
		self.assertTrue(frappe.db.exists("Error Log", {"reference_name": names[1]}))

	def test_time_limit_stops_bulk_action(self):
		names = frappe.get_all(self.doctype, {"docstatus": 0}, limit=3, pluck="name")
		with patch.object(Document, "submit", side_effect=[None, JobTimeoutException]) as submit:
			failed = _bulk_action(self.doctype, names, "submit", None)
		self.assertEqual(submit.call_count, 2)
		self.assertEqual(failed, dict.fromkeys(names[1:], "Not done before the time limit"))

	def test_deleted_document_does_not_stop_bulk_action(self):
		first, last = (frappe.get_doc(doctype="ToDo", description="Test").insert().name for _i in range(2))
		failed = _bulk_action("ToDo", [first, "deleted", last], "update", {"priority": "High"})
		self.assertEqual(list(failed), ["deleted"])
		self.assertIn("not found", failed["deleted"])
		self.assertEqual(frappe.db.get_value("ToDo", last, "priority"), "High")

	def test_bulk_update_conditions(self):
		"""Test the whitelisted bulk update method"""
		todo_names = []
		for i in range(5):
			doc = frappe.get_doc(
				{
					"doctype": "ToDo",
					"description": f"Bulk Update Status Test {i}",
					"status": "Open" if i < 3 else "Closed",
				}
			).insert()
			todo_names.append(doc.name)

		try:
			condition_json = frappe.as_json({"status": "Open", "name": ["in", todo_names]})

			bulk_upd = frappe.get_doc(
				{
					"doctype": "Bulk Update",
					"document_type": "ToDo",
					"field": "status",
					"update_value": "Closed",
					"condition": condition_json,
					"limit": 5,
				}
			)

			bulk_upd.bulk_update()

			updated_docs = frappe.get_all("ToDo", filters={"name": ["in", todo_names]}, fields=["status"])

			for doc in updated_docs:
				self.assertEqual(doc.status, "Closed")

			remaining_open_count = frappe.db.count("ToDo", {"name": ["in", todo_names], "status": "Open"})
			self.assertEqual(remaining_open_count, 0)

		finally:
			for name in todo_names:
				frappe.delete_doc("ToDo", name)
			frappe.db.commit()
