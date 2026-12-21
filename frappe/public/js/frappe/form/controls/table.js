import Grid from "../grid";

frappe.ui.form.ControlTable = class ControlTable extends frappe.ui.form.Control {
	make() {
		super.make();

		// add title if prev field is not column / section heading or html
		this.grid = new Grid({
			frm: this.frm,
			df: this.df,
			parent: this.wrapper,
			control: this,
		});

		if (this.frm) {
			this.frm.grids[this.frm.grids.length] = this;
		}
		this.$wrapper.on("paste", ":text", async (e) => {
			const table_field = this.df.fieldname;
			const grid = this.grid;
			const doctype = grid.doctype;
			const row_docname = $(e.target).closest(".grid-row").data("name");
			const in_grid_form = $(e.target).closest(".form-in-grid").length;
			// fork: also into dialog tables, whose rows live in df.get_data()
			const in_dialog = !this.frm && !!grid.df.get_data;
			const get_rows = () => (in_dialog ? grid.df.get_data() : this.frm.doc[table_field]);
			const value_formatter_map = {
				// fork: dates in the user's order with any separator, or ISO
				Date: (val) => (val ? frappe.datetime.guess_to_str(val) : val),
				Int: (val) => cint(val),
				Check: (val) => cint(val),
				Float: (val) => flt(val),
				Currency: (val) => flt(val),
			};

			let pasted_data = frappe.utils.get_clipboard_data(e);

			if (!pasted_data || in_grid_form || !row_docname || (!this.frm && !in_dialog)) return;

			let data = frappe.utils.csv_to_array(pasted_data, "\t");
			// Excel adds a trailing newline to every copy
			while (data.length && !data.at(-1).filter(Boolean).length) data.pop();
			if (!data.length) return;

			if (data.length === 1 && data[0].length === 1) return;

			// an async handler's `return false` does not cancel the native paste
			e.preventDefault();

			let fieldnames = [];
			let fieldtypes = [];
			// for raw data with column header
			if (data[0][0] && this.get_field(data[0][0])) {
				data[0].forEach((column) => {
					fieldnames.push(this.get_field(column));
					const df = this.get_docfield(this.get_field(column));
					fieldtypes.push(df ? df.fieldtype : "");
				});
				data.shift();
			} else {
				// no column header, map to the existing visible columns
				const visible_columns =
					grid.grid_rows_by_docname[row_docname].get_visible_columns();
				let target_column_matched = false;
				visible_columns.forEach((column) => {
					// consider all columns after the target column.
					if (
						target_column_matched ||
						column.fieldname === $(e.target).data("fieldname")
					) {
						fieldnames.push(column.fieldname);
						const df = this.get_docfield(column.fieldname);
						fieldtypes.push(df ? df.fieldtype : "");
						target_column_matched = true;
					}
				});
			}

			let row_idx = in_dialog
				? get_rows().find((d) => d.name == row_docname)?.idx
				: locals[doctype][row_docname].idx;
			if (!row_idx) return;
			let data_length = data.length;
			const total_rows_needed = row_idx - 1 + data.length;
			while (get_rows().length < total_rows_needed) {
				const before = get_rows().length;
				this.grid.add_new_row();
				if (get_rows().length === before) break; // cannot_add_rows
			}
			for (let i = 0; i < data_length; i++) {
				const row = data[i];
				if (!row.filter(Boolean).length) {
					row_idx++;
					continue;
				}

				const doc = get_rows()[row_idx - 1];
				if (doc) {
					let row_values = {};
					row.forEach((value, data_index) => {
						if (fieldnames[data_index]) {
							row_values[fieldnames[data_index]] = value_formatter_map[
								fieldtypes[data_index]
							]
								? value_formatter_map[fieldtypes[data_index]](value)
								: value;
						}
					});

					if (in_dialog) {
						Object.assign(doc, row_values);
					} else {
						await frappe.model.set_value(doctype, doc.name, row_values);
					}

					if (data_length >= 10) {
						frappe.show_progress(__("Processing"), i + 1, data_length, null, true);
						await new Promise((resolve) => setTimeout(resolve, 10));
					}
				}
				row_idx++;
			}
			this.grid.refresh();
		});
	}
	// dialog tables have no meta, only their own fields
	get_docfields() {
		return this.grid?.meta?.fields?.length
			? this.grid.meta.fields
			: this.grid?.docfields || [];
	}
	get_docfield(fieldname) {
		return this.get_docfields().find((df) => df.fieldname === fieldname);
	}
	get_field(field_name) {
		let fieldname;
		field_name = field_name.toLowerCase();
		this.get_docfields().some((field) => {
			if (frappe.model.no_value_type.includes(field.fieldtype)) {
				return false;
			}

			const is_field_matching = () => {
				return (
					field.fieldname.toLowerCase() === field_name ||
					(field.label || "").toLowerCase() === field_name ||
					(__(field.label, null, field.parent) || "").toLowerCase() === field_name
				);
			};

			if (is_field_matching()) {
				fieldname = field.fieldname;
				return true;
			}
		});
		return fieldname;
	}
	refresh_input() {
		this.grid.refresh();
	}
	get_value() {
		if (this.grid) {
			return this.grid.get_data();
		}
	}
	set_input() {
		//
	}
	validate() {
		return this.get_value();
	}
	check_all_rows() {
		this.$wrapper.find(".grid-row-check")[0].click();
	}
};
