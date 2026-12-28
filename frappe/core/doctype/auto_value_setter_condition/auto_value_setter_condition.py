# Copyright (c) 2019, Frappe Technologies and contributors
# For license information, please see license.txt

# import frappe
from frappe.model.document import Document


class AutoValueSetterCondition(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		condition: DF.Code | None
		parent: DF.Data
		parentfield: DF.Data
		parenttype: DF.Data
		value: DF.Code | None
	# end: auto-generated types
