# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE
import frappe
from frappe import _
from frappe.utils import cstr, parse_addr


def get_blocked_recipients(
	recipients: list[str],
	medium: str,
	reference_doctype: str | None = None,
	reference_name: str | None = None,
	party_doctype: str | None = None,
	party: str | None = None,
) -> list[str]:
	"""Return the recipients that must not be sent this message.

	Numbers in Blocked Phone Number are always blocked. Apps block more with the `get_blocked_recipients` hook,
	which can't block users of the Desk.

	:param medium: "Email", "SMS", "WhatsApp" or any other phone channel.
	"""
	recipients = list(dict.fromkeys(r for r in recipients or [] if r))
	if not recipients:
		return []

	message = frappe._dict(
		recipients=recipients,
		medium=medium,
		reference_doctype=reference_doctype,
		reference_name=reference_name,
		party_doctype=party_doctype,
		party=party,
	)

	blocked_by_apps = set()
	for method in frappe.get_hooks("get_blocked_recipients"):
		blocked_by_apps.update(frappe.get_attr(method)(message) or [])
	if blocked_by_apps:
		blocked_by_apps -= get_desk_users(blocked_by_apps, medium)

	blocked = blocked_by_apps
	if medium != "Email":
		blocked |= get_blocked_phone_nos(recipients)

	return [r for r in recipients if r in blocked]


def get_blocked_phone_nos(recipients) -> set[str]:
	return match_recipients(
		recipients,
		"SMS",
		lambda formats: frappe.get_all(
			"Blocked Phone Number", filters={"phone_no": ["in", formats]}, pluck="phone_no"
		),
	)


def get_desk_users(recipients, medium: str) -> set[str]:
	def get_contacts(formats):
		filters = {"enabled": 1, "user_type": "System User"}
		if medium == "Email":
			return frappe.get_all("User", filters={**filters, "email": ["in", formats]}, pluck="email")

		users = frappe.get_all(
			"User",
			filters=filters,
			or_filters={"mobile_no": ["in", formats], "phone": ["in", formats]},
			fields=["mobile_no", "phone"],
		)
		return [number for user in users for number in (user.mobile_no, user.phone)]

	return match_recipients(recipients, medium, get_contacts)


def match_recipients(recipients, medium: str, get_contacts) -> set[str]:
	"""Return the recipients found by `get_contacts`, which gets every form they can be stored in and returns the
	stored emails or numbers."""
	recipient_formats = {r: set(get_recipient_formats(r, medium)) for r in recipients}
	all_formats = list(set().union(*recipient_formats.values()))
	if not all_formats:
		return set()

	found = set()
	for contact in get_contacts(all_formats):
		if contact:
			found.update(get_recipient_formats(contact, medium))

	return {r for r, formats in recipient_formats.items() if formats & found}


def get_recipient_formats(recipient: str, medium: str) -> list[str]:
	if medium == "Email":
		email = (parse_addr(cstr(recipient))[1] or cstr(recipient)).strip().lower()
		return [email] if email else []

	return get_phone_no_formats(recipient)


def get_phone_no_formats(number: str) -> list[str]:
	"""Return the local and international forms of a number. SMS gateways can need the international one
	without its +."""
	from frappe.core.doctype.sms_settings.sms_settings import clean_phone_no
	from frappe.regional.regional import get_all_mobile_formats

	number = clean_phone_no(number)
	if not number:
		return []

	if number.startswith("00"):
		number = f"+{number[2:]}"
	elif number[0] not in ("0", "+"):
		number = f"+{number}"

	formats = set(get_all_mobile_formats(number))
	for international_number in [d for d in formats if d.startswith("+")]:
		formats.update([international_number[1:], f"00{international_number[1:]}"])

	# Pakistani mobile numbers are stored with a dash
	if frappe.db.get_default("country") == "Pakistan":
		formats.update([f"{d[:4]}-{d[4:]}" for d in formats if d.startswith("03") and len(d) == 11])

	return list(formats)


def add_blocked_recipients_comment(
	recipients: list[str], medium: str, reference_doctype: str | None, reference_name: str | None
):
	"""Comment on the document which recipients weren't sent the message, once for the same recipients."""
	if not (recipients and reference_doctype and reference_name):
		return

	numbers = ", ".join(frappe.utils.escape_html(r) for r in sorted(recipients)[:10])
	if len(recipients) > 10:
		numbers = _("{0} and {1} more").format(numbers, len(recipients) - 10)

	comment = {
		"comment_type": "Info",
		"reference_doctype": reference_doctype,
		"reference_name": reference_name,
		"content": _("{0} not sent to {1} (do not contact)").format(_(medium), numbers),
	}
	if not frappe.db.exists("Comment", comment):
		frappe.get_doc({"doctype": "Comment", **comment}).insert(ignore_permissions=True, ignore_links=True)
