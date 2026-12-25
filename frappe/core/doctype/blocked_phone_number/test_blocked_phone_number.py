# Copyright (c) 2026, Frappe Technologies and Contributors
# See license.txt

from unittest.mock import patch

import frappe
from frappe.core.doctype.sms_queue.sms_queue import queue_sms, send_one
from frappe.core.doctype.sms_settings.sms_settings import queue_or_send_sms
from frappe.email.doctype.email_queue.email_queue import QueueBuilder
from frappe.tests.utils import FrappeTestCase, patch_hooks
from frappe.utils.blocked_recipients import get_blocked_recipients

BLOCKED = "0501234567"
OTHER = "+971507654321"


def block_all(message):
	return message.recipients


def block_example_email(message):
	return [r for r in message.recipients if "blocked@example.com" in r]


class TestBlockedPhoneNumber(FrappeTestCase):
	def setUp(self):
		country = frappe.db.get_default("country")
		frappe.db.set_default("country", "United Arab Emirates")
		self.addCleanup(frappe.db.set_default, "country", country)
		self.addCleanup(frappe.db.rollback)

	def block(self, phone_no=BLOCKED):
		return frappe.get_doc(doctype="Blocked Phone Number", phone_no=phone_no).insert()

	def get_comments(self):
		return frappe.get_all(
			"Comment",
			{
				"reference_doctype": "User",
				"reference_name": "test@example.com",
				"content": ["like", "%do not contact%"],
			},
			pluck="content",
		)

	def test_matches_every_form(self):
		self.block("050-123 4567")
		forms = ["0501234567", "+971501234567", "00971501234567", "971501234567", "+971 50 123 4567"]
		self.assertEqual(get_blocked_recipients([*forms, OTHER], "SMS"), forms)
		self.assertEqual(get_blocked_recipients(forms, "WhatsApp"), forms)

		self.assertRaises(frappe.DuplicateEntryError, self.block, "+971501234567")
		self.assertRaises(frappe.ValidationError, self.block, "not a number")
		self.assertRaises(frappe.ValidationError, self.block, "509999999")

	def test_apps_cannot_block_desk_users(self):
		email = f"{frappe.generate_hash()}@example.com"
		frappe.get_doc(
			doctype="User",
			email=email,
			first_name="_Test Desk User",
			mobile_no="0509999999",
			send_welcome_email=0,
			roles=[{"role": "System Manager"}],
		).insert()

		method = f"{__name__}.block_all"
		with patch_hooks({"get_blocked_recipients": [method]}):
			self.assertEqual(
				get_blocked_recipients([f"Desk <{email}>", "blocked@example.com"], "Email"),
				["blocked@example.com"],
			)
			self.assertEqual(get_blocked_recipients(["+971509999999", OTHER], "SMS"), [OTHER])

			frappe.db.set_default("country", "Pakistan")
			frappe.db.set_value("User", email, "mobile_no", "0300-1234567")
			self.assertFalse(get_blocked_recipients(["+923001234567"], "SMS"))

	@patch("frappe.core.doctype.sms_settings.sms_settings.process_and_send")
	def test_send_sms(self, process_and_send):
		self.block()
		kwargs = {"message": "Test", "reference_doctype": "User", "reference_name": "test@example.com"}

		queue_or_send_sms(receiver_list=[BLOCKED, OTHER], **kwargs)
		self.assertEqual(process_and_send.call_args.args[0].receiver_list, [OTHER])

		process_and_send.reset_mock()
		self.assertRaises(frappe.ValidationError, queue_or_send_sms, receiver_list=[BLOCKED], **kwargs)
		self.assertFalse(self.get_comments())

		queue_or_send_sms(receiver_list=[BLOCKED], automated=True, **kwargs)
		queue_or_send_sms(receiver_list=[BLOCKED], automated=True, **kwargs)
		self.assertEqual(len(self.get_comments()), 1)
		process_and_send.assert_not_called()

	@patch("frappe.are_sms_muted", return_value=False)
	@patch("frappe.core.doctype.sms_queue.sms_queue.process_and_send")
	def test_blocked_after_queueing(self, process_and_send, are_sms_muted):
		def queue(receiver_list):
			message = frappe.generate_hash()
			args = frappe._dict(receiver_list=receiver_list, message=message, is_promotional=1)
			queue_sms(args, delayed=True)
			return frappe.get_last_doc("SMS Queue", {"message": message})

		both, only_blocked = queue([BLOCKED, OTHER]), queue([BLOCKED])
		self.block()
		for sms_queue in (both, only_blocked):
			send_one(sms_queue.name, auto_commit=False)
			sms_queue.reload()

		self.assertEqual((both.status, [d.status for d in both.recipients]), ("Sent", ["Blocked", "Sent"]))
		self.assertEqual(only_blocked.status, "Blocked")
		process_and_send.assert_called_once()
		self.assertEqual(process_and_send.call_args.args[0].receiver_list, [OTHER])
		self.assertEqual(process_and_send.call_args.args[0].is_promotional, 1)

	def test_email(self):
		def get_builder(recipients):
			return QueueBuilder(
				recipients=recipients,
				subject="Test",
				message="Test",
				reference_doctype="User",
				reference_name="test@example.com",
			)

		with patch_hooks({"get_blocked_recipients": [f"{__name__}.block_example_email"]}):
			email_queue = get_builder(["Blocked <blocked@example.com>", "other@example.com"]).process()
			self.assertEqual([d.recipient for d in email_queue.recipients], ["other@example.com"])
			self.assertFalse(get_builder(["blocked@example.com"]).process())

		self.assertEqual(len(self.get_comments()), 2)

	def test_email_notification(self):
		notification = frappe.get_doc(
			doctype="Notification",
			subject="Test",
			message="Test",
			document_type="User",
			event="Custom",
			channel="Email",
			recipients=[{"recipient": "blocked@example.com"}],
		)
		doc = frappe.get_doc("User", "test@example.com")
		filters = {"reference_doctype": "User", "reference_name": doc.name}

		communications = frappe.db.count("Communication", filters)
		with patch_hooks({"get_blocked_recipients": [f"{__name__}.block_example_email"]}):
			notification.send_an_email(doc, {"doc": doc})

		self.assertEqual(frappe.db.count("Communication", filters), communications)
		self.assertEqual(len(self.get_comments()), 1)
