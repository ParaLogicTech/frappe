"""Tells the user who started a background task how it ended"""

from contextlib import contextmanager

from rq import get_current_job
from rq.timeouts import JobTimeoutException
from rq.utils import utcnow

import frappe
from frappe import _
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.utils.data import escape_html, quoted, slug

LONG_TASK_SECONDS = 30


@contextmanager
def notify_if_task_fails(
	task: str, doctype: str | None = None, name: str | None = None, link: str | None = None
):
	""":param task: What was being done, e.g. "Updating BOM costs" """
	try:
		yield
	except Exception as e:
		# outside a job, the request shows the error
		if get_current_job():
			notify_task_result(
				_("{0} failed").format(task),
				details=get_error_message(e),
				indicator="red",
				doctype=doctype,
				name=name,
				link=link,
				after_commit=False,
			)
		raise


def notify_task_result(
	message: str,
	details: str | None = None,
	indicator: str = "green",
	doctype: str | None = None,
	name: str | None = None,
	link: str | None = None,
	after_commit: bool = True,
):
	"""Shows it on screen. If the task took long, also sends a notification, as the page may be closed.

	:param details: Errors, or what wasn't done
	:param link: Opened instead of the document. Without either, the notification opens itself
	"""
	if not link and doctype and name:
		link = f"/app/{quoted(slug(doctype))}/{quoted(name)}"

	screen_message = {
		"message": get_screen_message(message, details, link),
		"indicator": indicator,
		"alert": not details,
	}
	job = get_current_job()
	if not job:
		frappe.msgprint(screen_message["message"], indicator=indicator, alert=screen_message["alert"])
		return

	user = frappe.session.user
	is_long_task = (utcnow() - job.enqueued_at).total_seconds() > LONG_TASK_SECONDS

	def notify():
		frappe.publish_realtime("msgprint", screen_message, user=user)
		if is_long_task:
			enqueue_create_notification(
				[frappe.db.get_value("User", user, "email")],
				{
					"type": "Alert",
					"document_type": doctype,
					"document_name": name,
					"subject": message,
					"email_content": details,
					"link": link,
				},
				enqueue_after_commit=False,
			)

	if after_commit:
		frappe.db.after_commit.add(notify)
	else:
		notify()


def get_screen_message(message: str, details: str | None, link: str | None) -> str:
	if link:
		message += f' <a href="{link}"><b>{_("View")}</b></a>'
	if details:
		message += f"<br><br>{details}"
	return message


def get_error_message(error: Exception, messages_before: int = 0) -> str:
	""":param messages_before: Number of messages in the message log before the code that failed"""
	if isinstance(error, JobTimeoutException):
		return _("It took longer than the time limit")

	# their own text is technical, the user's is in the message log
	if isinstance(error, frappe.MandatoryError | frappe.UniqueValidationError | frappe.DuplicateEntryError):
		messages = [d.get("message") for d in frappe.message_log[messages_before:]]
		if messages and str(error) not in messages:
			return "<br>".join(messages)

	if isinstance(error, frappe.ValidationError) and str(error):
		return str(error)
	return escape_html(f"{type(error).__name__}: {error}")
