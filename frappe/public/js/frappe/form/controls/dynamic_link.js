frappe.ui.form.ControlDynamicLink = class ControlDynamicLink extends frappe.ui.form.ControlLink {
	get_options() {
		// fork: go by the route, as cur_frm stays set after leaving the form
		const route = frappe.get_route() || [];
		let options = "";
		if (this.df.get_options) {
			options = this.df.get_options(this);
		} else if (this.docname == null && cur_dialog) {
			//for dialog box
			options = cur_dialog.get_value(this.df.options);
		} else if (cur_frm && route[0] === "Form") {
			options = frappe.model.get_value(this.df.parent, this.docname, this.df.options);
		} else if (frappe.query_report && route[0] === "query-report") {
			options = frappe.query_report.get_filter_value(this.df.options);
		} else if (cur_list?.page.fields_dict[this.df.options]) {
			// for list page
			options = cur_list.page.fields_dict[this.df.options].get_input_value();
		} else if (cur_page) {
			const selector = `input[data-fieldname="${this.df.options}"], select[data-fieldname="${this.df.options}"]`;
			let input = $(cur_page.page).find(selector);
			options = input.length
				? input.val()
				: frappe.model.get_value(this.df.parent, this.docname, this.df.options);
		} else {
			options = frappe.model.get_value(this.df.parent, this.docname, this.df.options);
		}

		if (frappe.model.is_single(options)) {
			frappe.throw(__("{0} is not a valid DocType for Dynamic Link", [options.bold()]));
		}

		return options;
	}
};
