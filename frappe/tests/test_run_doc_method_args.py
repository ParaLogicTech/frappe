from unittest.mock import patch

import frappe
from frappe.handler import run_doc_method
from frappe.model.document import Document
from frappe.tests import IntegrationTestCase


class TestRunDocMethodArgs(IntegrationTestCase):
	def setUp(self):
		request_patcher = patch.object(frappe.local, "request", frappe._dict(method="POST"), create=True)
		request_patcher.start()
		self.addCleanup(request_patcher.stop)

		self.todo = frappe.get_doc({"doctype": "ToDo", "description": "Doc method arguments"}).insert()

	def add_comment(self, **args):
		run_doc_method(
			"add_comment",
			dt="ToDo",
			dn=self.todo.name,
			args={"comment_type": "Comment", "text": "Hello", **args},
		)

	def test_ignore_permissions_flags_and_unknown_arguments_are_dropped(self):
		with patch.object(Document, "run_method", autospec=True) as run_method:
			self.add_comment(ignore_permissions=1, flags={"ignore_permissions": 1}, unknown_argument=1)

		run_method.assert_called_once()
		self.assertEqual(run_method.call_args.kwargs, {"comment_type": "Comment", "text": "Hello"})

	def test_no_arguments_use_the_method_defaults(self):
		with patch.object(Document, "run_method", autospec=True) as run_method:
			run_doc_method("add_comment", dt="ToDo", dn=self.todo.name)

		run_method.assert_called_once()
		self.assertEqual(run_method.call_args.args[1:], ("add_comment",))
		self.assertEqual(run_method.call_args.kwargs, {})

	def test_doc_method_runs_with_unknown_arguments(self):
		self.add_comment(unknown_argument=1)

		self.assertTrue(
			frappe.db.exists(
				"Comment",
				{"reference_doctype": "ToDo", "reference_name": self.todo.name, "content": "Hello"},
			)
		)
