frappe.provide("frappe.ui.form");

// fork: extends upstream's form in address_and_contact.js
frappe.ui.form.AddressQuickEntryForm = class AddressQuickEntryForm extends (
	frappe.ui.form.AddressQuickEntryForm
) {
	get_link_from_calling_field() {
		return super.get_link_from_calling_field() || this.get_link_from_last_form();
	}

	get_link_from_last_form() {
		const { doctype, doc, fieldname } = frappe.dynamic_link || {};
		const last_doc = frappe.contacts.get_last_doc(this.doc);
		if (doc && doc.name == last_doc.docname && doc[fieldname]) {
			return { link_doctype: doctype, link_name: doc[fieldname] };
		}
	}

	open_form_if_not_list() {
		// reloading the party's form would drop its unsaved changes
		if (this.source_frm?.is_dirty()) this.source_frm = null;
		super.open_form_if_not_list();
	}
};
