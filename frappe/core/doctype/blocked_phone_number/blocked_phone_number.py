# Copyright (c) 2026, Frappe Technologies and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.core.doctype.sms_settings.sms_settings import clean_phone_no
from frappe.model.document import Document
from frappe.regional.regional import mobile_international_prefix
from frappe.utils.blocked_recipients import get_phone_no_formats


class BlockedPhoneNumber(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		phone_no: DF.Data
		reason: DF.SmallText | None

	# end: auto-generated types
	def validate(self):
		self.phone_no = clean_phone_no(self.phone_no)
		if not self.phone_no.removeprefix("+").isdigit():
			frappe.throw(_("{0} is not a valid phone number").format(frappe.bold(self.phone_no)))

		# without a leading 0 or +, only a number with the country code is clear
		country_code = mobile_international_prefix()
		if self.phone_no[0] not in ("0", "+") and country_code and not self.phone_no.startswith(country_code):
			frappe.throw(_("Please start {0} with 0 or a country code").format(frappe.bold(self.phone_no)))

		duplicate = frappe.db.get_value(
			"Blocked Phone Number",
			{"phone_no": ["in", get_phone_no_formats(self.phone_no)], "name": ["!=", self.name]},
			"phone_no",
		)
		if duplicate:
			frappe.throw(_("{0} is already blocked").format(duplicate), frappe.DuplicateEntryError)
