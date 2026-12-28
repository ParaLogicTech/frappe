import frappe


def execute():
	"""Clear Email Templates that weren't in use, and move the text of System Notification rules to Subject and Message.

	v16 always sends the Email Template when one is set, and only accepts one on the Email channel; v15 had Use Email
	Template. v15 also had Notification Title and Notification Message for system notifications."""
	if frappe.db.has_column("Notification", "use_email_template"):
		frappe.db.set_value(
			"Notification", {"use_email_template": 0}, "email_template", None, update_modified=False
		)
	frappe.db.set_value(
		"Notification",
		{"channel": ("!=", "Email"), "email_template": ("is", "set")},
		"email_template",
		None,
		update_modified=False,
	)

	for old_field, field in (("notification_title", "subject"), ("notification_message", "message")):
		if not frappe.db.has_column("Notification", old_field):
			continue
		notification = frappe.qb.DocType("Notification")
		(
			frappe.qb.update(notification)
			.set(notification[field], notification[old_field])
			.where((notification.channel == "System Notification") & (notification[old_field] != ""))
		).run()
