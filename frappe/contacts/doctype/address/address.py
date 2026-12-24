# Copyright (c) 2015, Frappe Technologies and contributors
# License: MIT. See LICENSE

from typing import Any

from jinja2 import TemplateSyntaxError

import frappe
from frappe import _
from frappe.contacts.address_and_contact import set_link_title
from frappe.core.doctype.dynamic_link.dynamic_link import deduplicate_dynamic_links
from frappe.model.document import Document
from frappe.utils import cint, clean_whitespace


class Address(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.core.doctype.dynamic_link.dynamic_link import DynamicLink
		from frappe.types import DF

		address_line1: DF.Data
		address_line2: DF.Data | None
		address_title: DF.Data | None
		address_type: DF.Literal[
			"Billing",
			"Shipping",
			"Office",
			"Personal",
			"Plant",
			"Postal",
			"Shop",
			"Subsidiary",
			"Warehouse",
			"Current",
			"Permanent",
			"Other",
		]
		city: DF.Data
		country: DF.Link
		county: DF.Data | None
		disabled: DF.Check
		email_id: DF.Data | None
		fax: DF.Data | None
		is_primary_address: DF.Check
		is_shipping_address: DF.Check
		links: DF.Table[DynamicLink]
		phone: DF.Data | None
		pincode: DF.Data | None
		state: DF.Data | None
	# end: auto-generated types

	def __setup__(self):
		self.flags.linked = False

	def validate(self):
		self.clean_address()
		self.link_address()
		self.validate_preferred_address()
		set_link_title(self)
		deduplicate_dynamic_links(self)

	def before_save(self):
		if not self.address_title:
			if self.links:
				self.address_title = self.links[0].link_title or self.links[0].link_name
				self.address_title = clean_whitespace(self.address_title)

	def on_update(self):
		self.update_primary_address_in_linked_docs()

	def clean_address(self):
		fields = [
			"address_title",
			"address_line1",
			"address_line2",
			"address_line3",
			"city",
			"state",
			"pincode",
		]

		for f in fields:
			if self.meta.has_field(f) and self.get(f):
				self.set(f, clean_whitespace(self.get(f)))

	def update_primary_address_in_linked_docs(self):
		from frappe.model.base_document import get_controller

		for d in self.links:
			if d.link_doctype and self.flags.from_linked_document != (d.link_doctype, d.link_name):
				try:
					if hasattr(get_controller(d.link_doctype), "update_primary_address"):
						doc = frappe.get_doc(d.link_doctype, d.link_name)
						doc.flags.from_address = True
						doc.flags.pull_address = True
						doc.update_primary_address()
						doc.notify_update()
				except ImportError:
					pass

	def link_address(self):
		"""Link address based on owner"""
		if not self.links:
			contact_name = frappe.db.get_value("Contact", {"email_id": self.owner})
			if contact_name:
				contact = frappe.get_cached_doc("Contact", contact_name)
				for link in contact.links:
					self.append("links", dict(link_doctype=link.link_doctype, link_name=link.link_name))
				return True

		return False

	def validate_preferred_address(self):
		preferred_fields = ["is_primary_address", "is_shipping_address"]

		for field in preferred_fields:
			if self.get(field):
				for link in self.links:
					address = get_preferred_address(link.link_doctype, link.link_name, field)

					if address:
						update_preferred_address(address, field)

	def get_display(self):
		return render_address(self.as_dict())

	def add_link(self, doctype, name, update=False):
		if not doctype or not name:
			return
		if self.has_link(doctype, name):
			return

		row = self.append("links", {"link_doctype": doctype, "link_name": name})
		if update:
			row.db_insert()

	def has_link(self, doctype, name):
		for link in self.links:
			if link.link_doctype == doctype and link.link_name == name:
				return True

		return False

	def has_common_link(self, doc):
		reference_links = [(link.link_doctype, link.link_name) for link in doc.links]
		for link in self.links:
			if (link.link_doctype, link.link_name) in reference_links:
				return True

		return False


def get_preferred_address(doctype, name, preferred_key="is_primary_address"):
	if preferred_key in ["is_shipping_address", "is_primary_address"]:
		address = frappe.db.sql(
			""" SELECT
				addr.name
			FROM
				`tabAddress` addr, `tabDynamic Link` dl
			WHERE
				dl.parent = addr.name and dl.link_doctype = {} and
				dl.link_name = {} and ifnull(addr.disabled, 0) = 0 and
				{} = {}
			""".format("%s", "%s", preferred_key, "%s"),
			(doctype, name, 1),
			as_dict=1,
		)

		if address:
			return address[0].name

	return


@frappe.whitelist()
def get_default_address(
	doctype: str | None, name: str | None, sort_key: str = "is_primary_address", primary_only: bool = False
) -> str | None:
	"""Returns default Address name for the given doctype, name"""

	if not doctype or not name:
		return None

	if sort_key not in ["is_shipping_address", "is_primary_address"]:
		return None

	shipping_order_by = ""
	if sort_key == "is_shipping_address":
		shipping_order_by = ", addr.address_type = 'Shipping' desc"

	primary_condition = ""
	if cint(primary_only):
		primary_condition = f" and addr.`{sort_key}` = 1"

	out = frappe.db.sql_list(
		f"""
		select addr.name
		from `tabDynamic Link` dl
		inner join `tabAddress` addr on addr.name = dl.parent and dl.parenttype = 'Address'
		where dl.link_doctype = %s and dl.link_name = %s and ifnull(addr.disabled, 0) = 0 {primary_condition}
		order by addr.`{sort_key}` desc {shipping_order_by}, addr.creation asc
		limit 1
	""",
		(doctype, name),
		as_dict=True,
	)

	return out[0] if out else None


@frappe.whitelist()
def get_address_display(address_dict: dict | str | None) -> str | None:
	return render_address(address_dict, check_permissions=True)


def render_address(address: dict | str | None, check_permissions=False, address_template=None) -> str | None:
	if not address:
		return None

	if not isinstance(address, dict):
		address = frappe.get_cached_doc("Address", address)
		if check_permissions:
			address.check_permission()
		address = address.as_dict()

	name, template = address_template or get_address_templates(address)

	try:
		return frappe.render_template(template, address, restrict_globals=True)
	except TemplateSyntaxError:
		frappe.throw(_("There is an error in your Address Template {0}").format(name))


def get_territory_from_address(address):
	"""Tries to match city, state and country of address to existing territory"""
	if not address:
		return

	if isinstance(address, str):
		address = frappe.get_cached_doc("Address", address)

	territory = None
	for fieldname in ("city", "state", "country"):
		if address.get(fieldname):
			territory = frappe.db.get_value("Territory", address.get(fieldname))
			if territory:
				break

	return territory


def get_list_context(context=None):
	context = context or frappe._dict()
	context.update(
		{
			"title": _("Addresses"),
			"get_list": get_address_list,
			"list_template": "templates/includes/list/list.html",
			"row_template": "templates/includes/address_row.html",
			"no_breadcrumbs": True,
		}
	)
	return context


def get_address_list(doctype, txt, filters, limit_start, limit_page_length=20, fields=None, order_by=None):
	"""Portal list: addresses linked to the parties of the user's contacts."""
	from frappe.www.list import get_list

	contact_links = get_contact_links()

	address_names = []
	if contact_links:
		address_names = frappe.db.sql_list(
			"""
			select addr.name
			from `tabDynamic Link` l
			inner join `tabAddress` addr on l.parenttype = 'Address' and l.parent = addr.name
			where (l.link_doctype, l.link_name) in %s
		""",
			[contact_links],
		)

	if not address_names:
		return []

	if not filters:
		filters = []
	elif isinstance(filters, dict):
		filters = [
			[doctype, key, *(value if isinstance(value, list | tuple) else ("=", value))]
			for key, value in filters.items()
		]

	filters.append([doctype, "name", "in", address_names])

	addresses = get_list(
		doctype,
		txt,
		filters,
		limit_start,
		limit_page_length,
		ignore_permissions=True,
		fields=fields,
		order_by=order_by,
	)
	address_templates, default_template = get_address_template_map(addresses)
	for address in addresses:
		address.address_display = render_address(
			address, address_template=address_templates.get(address.get("country")) or default_template
		)

	return addresses


def has_website_permission(doc, ptype, user, verbose=False):
	"""Returns true if there is a related lead or contact related to this document"""
	address_links = set([(link.link_doctype, link.link_name) for link in doc.links])
	if not address_links:
		return False

	contact_links = set(get_contact_links())

	return bool(contact_links.intersection(address_links))


def get_contact_links():
	return frappe.db.sql(
		"""
		select distinct l.link_doctype, l.link_name
		from `tabDynamic Link` l
		inner join `tabContact` c on l.parenttype = 'Contact' and l.parent = c.name
		where c.user = %s
	""",
		frappe.session.user,
	)


def get_address_templates(address):
	result = frappe.db.get_value(
		"Address Template", {"country": address.get("country")}, ["name", "template"]
	)

	if not result:
		result = get_default_address_template()

	return result


def get_default_address_template():
	result = frappe.db.get_value("Address Template", {"is_default": 1}, ["name", "template"])
	if not result:
		# no Address Template on the site: use the standard template instead of failing
		from frappe.contacts.doctype.address_template.address_template import (
			get_default_address_template as get_standard_address_template,
		)

		return None, get_standard_address_template()

	return result


def get_address_template_map(addresses):
	if not addresses:
		return {}, None

	countries = {address.get("country") for address in addresses if address.get("country")}
	has_missing_country = any(not address.get("country") for address in addresses)
	address_templates = {}
	if countries:
		address_templates = {
			template.country: (template.name, template.template)
			for template in frappe.get_all(
				"Address Template",
				filters={"country": ("in", tuple(countries))},
				fields=["country", "name", "template"],
			)
		}

	default_template = None
	if len(address_templates) < len(countries) or has_missing_country:
		default_template = get_default_address_template()

	return address_templates, default_template


@frappe.whitelist()
def get_company_address(company: str | None, shipping_address: bool | None = False):
	ret = frappe._dict()

	sort_key = "is_shipping_address" if cint(shipping_address) else "is_primary_address"

	ret.company_address = get_default_address("Company", company, sort_key=sort_key)
	ret.company_address_display = render_address(ret.company_address, check_permissions=False)

	return ret


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def address_query(
	doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict[str, Any]
):
	from frappe.desk.reportview import get_filters_cond, get_match_cond

	doctype = "Address"
	link_doctype = filters.pop("link_doctype", None)
	link_name = filters.pop("link_name", None)

	meta = frappe.get_meta(doctype)
	searchfields = meta.get_search_fields()
	if (
		searchfield
		and searchfield not in searchfields
		and (meta.get_field(searchfield) or searchfield in frappe.db.DEFAULT_COLUMNS)
	):
		searchfields.append(searchfield)

	fields = ["name", *searchfields]
	fields = frappe.utils.unique(fields)
	fields = ", ".join(["`tabAddress`.{0}".format(f) for f in fields])

	search_condition = " or ".join(
		["`tabAddress`.{0}".format(field) + " like %(txt)s" for field in searchfields]
	)

	return frappe.db.sql(
		"""
		select {fields}
		from `tabAddress`, `tabDynamic Link`
		where `tabDynamic Link`.parent = `tabAddress`.name
			and `tabDynamic Link`.parenttype = 'Address'
			and `tabDynamic Link`.link_doctype = %(link_doctype)s
			and `tabDynamic Link`.link_name = %(link_name)s
			and `tabAddress`.disabled = 0
			and ({scond})
			{fcond} {mcond}
		order by
			if(locate(%(_txt)s, `tabAddress`.name), locate(%(_txt)s, `tabAddress`.name), 99999),
			if(locate(%(_txt)s, `tabAddress`.address_line1), locate(%(_txt)s, `tabAddress`.address_line1), 99999),
			if(locate(%(_txt)s, `tabAddress`.address_line2), locate(%(_txt)s, `tabAddress`.address_line2), 99999),
			`tabAddress`.idx desc,
			`tabAddress`.name
		limit %(start)s, %(page_len)s
	""".format(
			fields=fields,
			mcond=get_match_cond(doctype),
			scond=search_condition,
			fcond=get_filters_cond(doctype, filters, []),
		),
		{
			"txt": "%" + txt + "%",
			"_txt": txt.replace("%", ""),
			"start": start,
			"page_len": page_len,
			"link_name": link_name,
			"link_doctype": link_doctype,
		},
	)


def get_condensed_address(doc, no_title=False):
	fields = [
		"address_title",
		"address_line1",
		"address_line2",
		"city",
		"county",
		"state",
		"country",
	]
	if no_title:
		fields.remove("address_title")
	return ", ".join(doc.get(d) for d in fields if doc.get(d))


def update_preferred_address(address, field):
	frappe.db.set_value("Address", address, field, 0)


def get_address_display_list(doctype: str, name: str) -> list[dict]:
	if not frappe.has_permission("Address", "read"):
		return []

	address_list = frappe.get_list(
		"Address",
		filters=[
			["Dynamic Link", "link_doctype", "=", doctype],
			["Dynamic Link", "link_name", "=", name],
			["Dynamic Link", "parenttype", "=", "Address"],
		],
		fields=["*"],
		order_by="is_primary_address DESC, creation ASC",
	)
	for a in address_list:
		a["display"] = render_address(a)

	return address_list
