# Copyright (c) 2022, Frappe Technologies and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class SMSLog(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		communication: DF.Link | None
		message: DF.SmallText | None
		no_of_requested_sms: DF.Int
		no_of_sent_sms: DF.Int
		reference_doctype: DF.Link | None
		reference_name: DF.Data | None
		requested_numbers: DF.Code | None
		sender: DF.Data | None
		sent_on: DF.Datetime | None
		sent_to: DF.SmallText | None
	# end: auto-generated types

	def on_trash(self):
		if frappe.session.user != "Administrator":
			frappe.throw(_("Only Administrator can delete SMS Log"))
