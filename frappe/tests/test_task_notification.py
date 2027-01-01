from datetime import timedelta
from unittest.mock import patch

from rq.timeouts import JobTimeoutException
from rq.utils import utcnow

import frappe
from frappe import _
from frappe.tests.utils import FrappeTestCase
from frappe.utils.task_notification import (
	LONG_TASK_SECONDS,
	get_error_message,
	notify_if_task_fails,
	notify_task_result,
)


class TestTaskNotification(FrappeTestCase):
	def setUp(self):
		frappe.clear_messages()
		frappe.db.delete("Notification Log")

	def run_in_job(self, fn, seconds=0):
		"""Returns the on-screen messages"""
		job = frappe._dict({"enqueued_at": utcnow() - timedelta(seconds=seconds)})
		with (
			patch("frappe.utils.task_notification.get_current_job", return_value=job),
			patch("frappe.publish_realtime") as publish_realtime,
		):
			fn()
			calls = [d for d in publish_realtime.call_args_list if d.args[0] == "msgprint"]
		return [d.args[1] for d in calls]

	def get_notifications(self):
		return frappe.get_all("Notification Log", fields=["title", "description", "link", "for_user"])

	def test_success(self):
		def task():
			notify_task_result("240 BOMs updated", link="/app/bom")
			frappe.db.after_commit.run()

		(message,) = self.run_in_job(task)
		self.assertIn("240 BOMs updated", message["message"])
		self.assertIn("/app/bom", message["message"])
		self.assertTrue(message["alert"])
		self.assertFalse(self.get_notifications())

		self.assertEqual(len(self.run_in_job(task, LONG_TASK_SECONDS + 5)), 1)
		(notification,) = self.get_notifications()
		self.assertEqual(notification.title, "240 BOMs updated")
		self.assertEqual(notification.link, "/app/bom")
		self.assertEqual(notification.for_user, frappe.session.user)

	def test_success_is_not_sent_without_commit(self):
		def task():
			notify_task_result("240 BOMs updated")
			frappe.db.after_commit.reset()

		self.assertFalse(self.run_in_job(task, LONG_TASK_SECONDS + 5))
		self.assertFalse(self.get_notifications())

	def test_partly_done(self):
		def task():
			notify_task_result("1 of 2 renamed", details="A: not found", indicator="orange")
			frappe.db.after_commit.run()

		(message,) = self.run_in_job(task)
		self.assertIn("A: not found", message["message"])
		self.assertFalse(message["alert"])
		self.assertFalse(self.get_notifications())

		self.run_in_job(task, LONG_TASK_SECONDS + 5)
		self.assertIn("A: not found", self.get_notifications()[0].description)

	def test_failure(self):
		def fail_with(error):
			def task():
				with self.assertRaises(type(error)), notify_if_task_fails("Updating BOM costs"):
					raise error

			frappe.db.delete("Notification Log")
			self.assertEqual(len(self.run_in_job(task)), 1)
			self.assertFalse(self.get_notifications())

			self.assertEqual(len(self.run_in_job(task, LONG_TASK_SECONDS + 5)), 1)
			(notification,) = self.get_notifications()
			self.assertEqual(notification.title, "Updating BOM costs failed")
			return notification.description

		self.assertIn("Not enough stock", fail_with(frappe.ValidationError("Not enough stock")))
		self.assertIn("time limit", fail_with(JobTimeoutException("Task exceeded maximum timeout value")))
		self.assertIn("KeyError", fail_with(KeyError("item_code")))

	def test_error_message(self):
		def fail(task):
			frappe.clear_messages()
			try:
				task()
			except Exception as e:
				return get_error_message(e)

		def without_permission():
			frappe.msgprint(["Row 1", "Row 2"], as_list=True)
			raise frappe.PermissionError

		self.assertEqual(fail(without_permission), "Row 1<br>Row 2")
		self.assertEqual(
			fail(lambda: frappe.throw(_("Not allowed for <b>A</b>"), frappe.PermissionError)),
			_("Not allowed for <b>A</b>"),
		)
		self.assertEqual(fail(lambda: frappe.throw(["A", "B"], as_list=True)), "A<br>B")

		frappe.clear_messages()
		self.assertEqual(get_error_message(frappe.PermissionError()), "PermissionError")

	def test_outside_a_job(self):
		notify_task_result("Done")
		self.assertEqual(frappe.message_log[-1].get("message"), "Done")

		with self.assertRaises(frappe.ValidationError), notify_if_task_fails("Updating BOM costs"):
			raise frappe.ValidationError
		self.assertEqual(len(frappe.message_log), 1)
		self.assertFalse(self.get_notifications())
