frappe.provide("frappe.ui.form");

// fork: replaces upstream's form, as our Contact has its own number and email fields
frappe.ui.form.ContactQuickEntryForm = class ContactQuickEntryForm extends (
	frappe.ui.form.AddressQuickEntryForm
) {
	render_dialog() {
		super.render_dialog();

		if (this.dialog.fields_dict["tax_cnic"]) {
			this.dialog.fields_dict["tax_cnic"].df.onchange = () => {
				var value = this.dialog.get_value("tax_cnic");
				value = frappe.regional.get_formatted_cnic(value);
				this.dialog.doc.tax_cnic = value;
				this.dialog.get_field("tax_cnic").refresh();
			};
		}

		if (this.dialog.fields_dict["mobile_no"]) {
			this.dialog.fields_dict["mobile_no"].df.onchange = () => {
				var value = this.dialog.get_value("mobile_no");
				value = frappe.regional.get_formatted_mobile_no(value);
				this.dialog.doc.mobile_no = value;
				this.dialog.get_field("mobile_no").refresh();
			};
		}

		if (this.dialog.fields_dict["mobile_no_2"]) {
			this.dialog.fields_dict["mobile_no_2"].df.onchange = () => {
				var value = this.dialog.get_value("mobile_no_2");
				value = frappe.regional.get_formatted_mobile_no(value);
				this.dialog.doc.mobile_no_2 = value;
				this.dialog.get_field("mobile_no_2").refresh();
			};
		}
	}
};
