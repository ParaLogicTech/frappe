// Copyright (c) 2015, Frappe Technologies Pvt. Ltd. and Contributors
// MIT License. See license.txt

// for license information please see license.txt

frappe.provide("frappe.form.formatters");

frappe.form.link_formatters = {};
frappe.form.global_formatters = [];

frappe.form.formatters = {
	_style: function (value, df, options, doc, right_align) {
		if (options?.only_value) {
			return value;
		} else {
			let out = value;

			out = frappe.form.formatters._apply_global_formatters(out, df, options, doc);

			let css_class = frappe.form.formatters._get_css_class(options);
			let css_style = frappe.form.formatters._get_css_style(options);

			if (options?.link_href || options?.link_onclick) {
				let link_title = frappe.form.formatters._get_link_title(options);
				let link_target = frappe.form.formatters._get_link_target(options);
				let link_onclick = options.link_onclick
					? ` onclick="${options.link_onclick}"`
					: "";

				out = `<a href="${options.link_href}"
					${link_title}${link_target}${css_class}${css_style}${link_onclick}>
					${value}</a>`;

				css_style = "";
				css_class = "";
			}

			if (css_style || css_class) {
				out = `<div${css_style}${css_class}>${out}</div>`;
			}

			if ((right_align || options?.right_align) && !options?.inline) {
				out = `<div style="text-align: right;">${out}</div>`;
			}

			return out;
		}
	},

	_apply_global_formatters(value, df, options, doc) {
		let out = value;

		if (!out) {
			return out;
		}

		for (let global_formatter of frappe.form.global_formatters) {
			let formatted = global_formatter(out, df, options, doc);
			if (formatted) {
				out = formatted;
			}
		}
		return out;
	},

	_get_css_style: function (options) {
		let css_style = "";
		if (options && options.css && !$.isEmptyObject(options.css)) {
			$.each(options.css || {}, function (prop, val) {
				css_style += `${prop}:${val};`;
			});
		}

		if (css_style) {
			css_style = ` style="${css_style}"`;
		}
		return css_style;
	},

	_get_css_class: function (options) {
		let classes = [];

		if (options && options.indicator) {
			classes.push(`indicator ${options.indicator}`);
		}

		if (options && options.css_class) {
			if (Array.isArray(options.css_class)) {
				classes.push(...options.css_class);
			} else {
				classes.push(options.css_class);
			}
		}

		let css_class = classes.join(" ");
		if (css_class) {
			css_class = ` class="${css_class}"`;
		}
		return css_class;
	},

	_get_link_target: function (options) {
		let link_target = "";
		if (options && options.link_target) {
			link_target = ` target="${options.link_target}"`;
		}
		return link_target;
	},

	_get_link_title: function (options) {
		let link_title = "";
		if (options && options.link_title) {
			link_title = ` title="${options.link_title}"`;
		}
		return link_title;
	},

	_get_custom_formatter: function (df) {
		/* you can add a custom formatter in df.formatter
		example:
			frappe.meta.docfield_map[df.parent][df.fieldname].formatter = (value) => {
				if (value==='Test') return '😜';
			}
		*/

		if (df) {
			const std_df =
				frappe.meta.docfield_map[df.parent] &&
				frappe.meta.docfield_map[df.parent][df.fieldname];
			if (std_df && std_df.formatter && typeof std_df.formatter === "function") {
				return std_df.formatter;
			}
		}
	},

	_format_number: function (value, format, precision) {
		return value == null || value === "" ? "" : format_number(value, format, precision);
	},

	Data: function (value, df, options, doc) {
		if (df && df.options == "URL") {
			if (!value) return "";
			const plain = frappe.utils.unescape_html(value);
			const safe = frappe.utils.escape_html(plain);
			if (frappe.utils.has_unsafe_url_scheme(plain)) return safe;
			return `<a href="${safe}" title="Open Link" target="_blank">${safe}</a>`;
		}
		if (df && df.options == "IBAN") {
			if (!value) return "";
			return frappe.utils.get_formatted_iban(value);
		}
		value = value == null ? "" : value;
		if (df?.options == "Email" && value) {
			value = `<span dir="ltr">${value}</span>`;
		}

		return frappe.form.formatters._style(value, df, options, doc);
	},
	Autocomplete: function (value, df, options) {
		if (typeof df?.options === "string" && df.options[0] === "[") {
			df = { ...df, options: frappe.utils.parse_json(df.options) };
		}
		return frappe.form.formatters.Select(value, df, options);
	},
	Select: function (value, df, options) {
		if (Array.isArray(df?.options) && !is_null(value)) {
			const option = df.options.find((o) => o?.label && cstr(o.value) === cstr(value));
			if (option) value = option.label;
		}
		return __(frappe.form.formatters["Data"](value, df, options), null, df?.parent);
	},
	Float: function (value, docfield, options, doc) {
		// don't allow 0 precision for Floats, hence or'ing with null
		let precision =
			docfield.precision ||
			cint(frappe.boot.sysdefaults && frappe.boot.sysdefaults.float_precision) ||
			null;

		if (docfield.options && docfield.options.trim() && !docfield.is_virtual) {
			// options points to a currency field, but expects precision of float!
			docfield.precision = precision;
			return frappe.form.formatters.Currency(value, docfield, options, doc);
		} else {
			// show 1.000000 as 1
			if (!(options || {}).always_show_decimals && !is_null(value)) {
				let temp = cstr(flt(value, precision)).split(".");
				if (temp[1] == undefined || cint(temp[1]) === 0) {
					precision = 0;
				}
			}

			value = frappe.form.formatters._format_number(value, null, precision);

			return frappe.form.formatters._style(value, docfield, options, doc, true);
		}
	},
	Int: function (value, docfield, options, doc) {
		if (cstr(docfield.options).trim() === "File Size") {
			value = frappe.form.formatters.FileSize(value);
			return frappe.form.formatters._style(value, docfield, options, doc, true);
		}
		value = frappe.form.formatters._format_number(value, null, 0);
		return frappe.form.formatters._style(value, docfield, options, doc, true);
	},
	Percent: function (value, docfield, options, doc) {
		const precision =
			docfield.precision ||
			cint(frappe.boot.sysdefaults && frappe.boot.sysdefaults.float_precision) ||
			2;

		if (value == null || value === "") value = "";
		else {
			// only the decimals the value has: 12%, 12.5%
			value = flt(value, precision);
			const decimals = (cstr(value).split(".")[1] || "").length;
			value = format_number(value, null, Math.min(precision, decimals)) + "%";
		}

		return frappe.form.formatters._style(value, docfield, options, doc, true);
	},
	Rating: function (value, docfield) {
		let rating_html = "";
		let number_of_stars = docfield.options || 5;
		value = value * number_of_stars;
		value = Math.round(value * 2) / 2; // roundoff number to nearest 0.5
		Array.from({ length: cint(number_of_stars) }, (_, i) => i + 1).forEach((i) => {
			rating_html += `<svg class="icon icon-md" data-rating=${i} viewBox="0 0 24 24" fill="none">
				<path class="right-half ${
					i <= (value || 0) ? "star-click" : ""
				}" d="M11.9987 3.00011C12.177 3.00011 12.3554 3.09303 12.4471 3.27888L14.8213 8.09112C14.8941 8.23872 15.0349 8.34102 15.1978 8.3647L20.5069 9.13641C20.917 9.19602 21.0807 9.69992 20.7841 9.9892L16.9421 13.7354C16.8243 13.8503 16.7706 14.0157 16.7984 14.1779L17.7053 19.4674C17.7753 19.8759 17.3466 20.1874 16.9798 19.9945L12.2314 17.4973C12.1586 17.459 12.0786 17.4398 11.9987 17.4398V3.00011Z" fill="var(--star-fill)" stroke="var(--star-fill)"/>
				<path class="left-half ${
					i <= (value || 0) || i - 0.5 == value ? "star-click" : ""
				}" d="M11.9987 3.00011C11.8207 3.00011 11.6428 3.09261 11.5509 3.27762L9.15562 8.09836C9.08253 8.24546 8.94185 8.34728 8.77927 8.37075L3.42887 9.14298C3.01771 9.20233 2.85405 9.70811 3.1525 9.99707L7.01978 13.7414C7.13858 13.8564 7.19283 14.0228 7.16469 14.1857L6.25116 19.4762C6.18071 19.8842 6.6083 20.1961 6.97531 20.0045L11.7672 17.5022C11.8397 17.4643 11.9192 17.4454 11.9987 17.4454V3.00011Z" fill="var(--star-fill)" stroke="var(--star-fill)"/>
			</svg>`;
		});
		return `<div class="rating">
			${rating_html}
		</div>`;
	},
	Currency: function (value, docfield, options, doc) {
		var currency = frappe.meta.get_field_currency(docfield, doc);

		let precision;
		if (typeof docfield.precision == "number" || docfield.precision) {
			precision = cint(docfield.precision);
		} else {
			precision = frappe.meta.get_field_precision(docfield, doc);
		}

		// If you change anything below, it's going to hurt a company in UAE, a bit.
		if (precision > 2) {
			var parts = cstr(value).split("."); // should be minimum 2, comes from the DB
			var decimals = parts.length > 1 ? parts[1] : ""; // parts.length == 2 ???

			if (decimals.length < 3 || decimals.length < precision) {
				const fraction =
					frappe.model.get_value(":Currency", currency, "fraction_units") || 100; // if not set, minimum 2.

				if (decimals.length < cstr(fraction).length) {
					precision = cstr(fraction).length - 1;
				}
			}
		}

		value =
			value == null || value === ""
				? ""
				: format_currency(
						value,
						currency,
						precision,
						cint(docfield.force_currency_symbol)
				  );

		if (options && options.only_value) {
			return value;
		} else {
			return frappe.form.formatters._style(value, docfield, options, doc, true);
		}
	},
	Check: function (value) {
		return `<input type="checkbox" disabled
			class="disabled-${cint(value) ? "selected" : "deselected"}">`;
	},
	Link: function (value, docfield, options, doc) {
		let doctype = docfield._options || docfield.options;
		let original_value = value;
		let link_title = frappe.utils.get_link_title(doctype, value);

		if (link_title === value) {
			link_title = null;
		}

		if (value && value.match && value.match(/^['"].*['"]$/)) {
			value.replace(/^.(.*).$/, "$1");
		}

		if (options && (options.for_print || options.only_value)) {
			return get_link_display_value(doctype, link_title, value);
		}

		if (frappe.form.link_formatters[doctype]) {
			// don't apply formatters in case of composite (parent field of same type)
			if (doc && doctype !== doc.doctype) {
				value = frappe.form.link_formatters[doctype](value, doc, docfield);
			}
		}

		if (!value) {
			return "";
		}
		if (value[0] == "'" && value[value.length - 1] == "'") {
			value = value.substring(1, value.length - 1);
			return frappe.form.formatters._style(value, docfield, options, doc);
		}

		let css_class = frappe.form.formatters._get_css_class(options);
		let css_style = frappe.form.formatters._get_css_style(options);
		let anchor_target = frappe.form.formatters._get_link_target(options);
		let anchor_title = frappe.form.formatters._get_link_title(options);

		// names and titles are escaped: the anchor is built as a string
		const escape = frappe.utils.escape_html;
		let link_text = escape(
			options && options.label
				? __(options.label)
				: get_link_display_value(doctype, link_title, value)
		);

		let formatted;
		if (docfield && docfield.link_onclick) {
			formatted = repl(
				`<a onclick="%(onclick)s"${anchor_title}${css_class}${css_style}>${link_text}</a>`,
				{
					onclick: docfield.link_onclick.replace(/"/g, "&quot;"),
				}
			);
		} else if (docfield && doctype) {
			if (frappe.model.can_read(doctype)) {
				let url = frappe.utils.get_form_link(doctype, original_value);
				formatted = `<a ${anchor_title}${anchor_target}${css_class}${css_style}
					href="${escape(url)}"
					data-doctype="${escape(doctype)}"
					data-name="${escape(original_value)}"
					data-value="${escape(original_value)}">${link_text}</a>`;
			}
		}

		if (formatted) {
			return formatted;
		} else {
			return frappe.form.formatters._style(link_text, docfield, options, doc);
		}
	},
	Date: function (value, docfield, options, doc) {
		if (!frappe.datetime.str_to_user) {
			return value;
		}
		if (value) {
			value = frappe.datetime.str_to_user(value, false, true);
			// handle invalid date
			if (value === "Invalid date") {
				value = null;
			}
		}

		value = value || "";
		return frappe.form.formatters._style(value, docfield, options, doc);
	},
	DateRange: function (value, docfield, options, doc) {
		if (Array.isArray(value)) {
			value = __("{0} to {1}", [
				frappe.datetime.str_to_user(value[0]),
				frappe.datetime.str_to_user(value[1]),
			]);
		} else {
			value = value || "";
		}

		return frappe.form.formatters._style(value, docfield, options, doc);
	},
	Datetime: function (value, docfield, options, doc) {
		if (value) {
			var m = moment(frappe.datetime.convert_to_user_tz(value));
			value = m.format(
				frappe.datetime.get_user_date_fmt().toUpperCase() +
					", " +
					frappe.datetime.get_user_time_fmt()
			);
		} else {
			value = "";
		}

		return frappe.form.formatters._style(value, docfield, options, doc);
	},
	Text: function (value, df, options) {
		if (value) {
			var tags = ["<p", "<div", "<br", "<table"];
			var match = false;

			for (var i = 0; i < tags.length; i++) {
				if (value.match(tags[i])) {
					match = true;
					break;
				}
			}

			if (!match && (!options || !options.no_newlines)) {
				value = frappe.utils.replace_newlines(value);
			}
		}

		return frappe.form.formatters.Data(value, df, options);
	},
	Time: function (value, docfield, options, doc) {
		if (value) {
			value = frappe.datetime.str_to_user(value, true);
		} else {
			value = "";
		}

		return frappe.form.formatters._style(value, docfield, options, doc);
	},
	Duration: function (value, docfield, options, doc) {
		if (value) {
			let duration_options = frappe.utils.get_duration_options(docfield);
			value = frappe.utils.get_formatted_duration(value, duration_options);
		}

		value = value || "0s";

		return frappe.form.formatters._style(value, docfield, options, doc);
	},
	LikedBy: function (value) {
		var html = "";
		$.each(JSON.parse(value || "[]"), function (i, v) {
			if (v) html += frappe.avatar(v);
		});
		return html;
	},
	Tag: function (value) {
		var html = "";
		$.each((value || "").split(","), function (i, v) {
			if (v) {
				let ev = frappe.utils.escape_html(v);
				html += `
				<span
					class="data-pill btn-xs align-center ellipsis"
					style="background-color: var(--control-bg); box-shadow: none; margin-right: 4px;"
					data-field="_user_tags" data-label="${ev}">
					${ev}
				</span>`;
			}
		});
		return html;
	},
	Comment: function (value) {
		return value;
	},
	Assign: function (value) {
		var html = "";
		$.each(JSON.parse(value || "[]"), function (i, v) {
			if (v) {
				let ev = frappe.utils.escape_html(v);
				html += `<span class="label label-warning" style="margin-right: 7px;" data-field="_assign">${ev}</span>`;
			}
		});
		return html;
	},
	SmallText: function (value, docfield, options) {
		return frappe.form.formatters.Text(value, docfield, options);
	},
	TextEditor: function (value) {
		let formatted_value = frappe.form.formatters.Text(value);
		// to use ql-editor styles
		try {
			if (
				!$(formatted_value).find(".ql-editor").length &&
				!$(formatted_value).hasClass("ql-editor")
			) {
				formatted_value = `<div class="ql-editor read-mode">${formatted_value}</div>`;
			}
		} catch (e) {
			formatted_value = `<div class="ql-editor read-mode">${formatted_value}</div>`;
		}

		return formatted_value;
	},
	Code: function (value) {
		return "<pre>" + (value == null ? "" : $("<div>").text(value).html()) + "</pre>";
	},
	WorkflowState: function (value) {
		var workflow_state = frappe.get_doc("Workflow State", value);
		if (workflow_state) {
			return repl(
				"<span class='label label-%(style)s' \
				data-workflow-state='%(value)s'\
				style='padding-bottom: 4px; cursor: pointer;'>\
				%(icon)s %(value)s</span>",
				{
					value: value,
					style: workflow_state.style.toLowerCase(),
					icon: workflow_state.icon
						? frappe.utils.icon(workflow_state.icon, "xs", "", "", "", true)
						: "",
				}
			);
		} else {
			return "<span class='label'>" + value + "</span>";
		}
	},
	Email: function (value) {
		return $("<div></div>").text(value).html();
	},
	// plain text, as upstream: the file uploader, File view and web forms show it as text
	FileSize: function (value) {
		value = cint(value);
		if (value > 1048576) {
			return frappe.form.formatters._format_number(value / 1048576, null, 1) + "M";
		} else if (value > 1024) {
			return frappe.form.formatters._format_number(value / 1024, null, 1) + "K";
		}
		return frappe.form.formatters._format_number(value, null, 0);
	},
	TableMultiSelect: function (rows, df, options) {
		rows = rows || [];
		// web forms have no doctype meta, so fall back to the child fields sent by the server
		const meta = frappe.get_meta(df.options);
		const fields = meta?.fields?.length ? meta.fields : df.fields || [];
		const link_field = fields.find((f) => f.fieldtype === "Link");
		if (!link_field) return "";
		const formatted_values = rows.map((row) => {
			const value = row[link_field.fieldname];
			return `<span class="text-nowrap">
				${frappe.format(value, link_field, options, row)}
			</span>`;
		});
		return formatted_values.join(", ");
	},
	MultiSelectList: function (rows, df, options) {
		return (rows || []).join(", ");
	},
	Color: (value) => {
		if (!value) return "";
		let escaped_value = frappe.utils.escape_html(value);
		return `<div>
			<div class="selected-color" style="background-color: ${escaped_value}"></div>
			<span class="color-value">${escaped_value}</span>
		</div>`;
	},
	Icon: (value) => {
		if (!value) return "";
		let escaped_value = frappe.utils.escape_html(value);
		if (frappe.utils.is_emoji(value)) {
			return `<div class='flex' style='gap: 8px;'>
				<span class="icon-value">${escaped_value}</span>
			</div>`;
		}
		return `<div class='flex' style='gap: 8px;'>
			<div class="selected-icon">${frappe.utils.icon(escaped_value, "md")}</div>
			<span class="icon-value">${escaped_value}</span>
		</div>`;
	},
	Attach: format_attachment_url,
	AttachImage: format_attachment_url,
};

function get_link_display_value(doctype, link_title, value) {
	let translated_doctypes = frappe.boot?.translated_doctypes || [];
	if (translated_doctypes.includes(doctype)) {
		return __(link_title || value);
	}
	return link_title || value;
}
function format_attachment_url(url) {
	let escaped = frappe.utils.escape_html(url);
	if (frappe.utils.has_unsafe_url_scheme(url)) return escaped;
	return url ? `<a href="${escaped}" target="_blank">${escaped}</a>` : "";
}

frappe.form.get_formatter = function (fieldtype) {
	if (!fieldtype) fieldtype = "Data";
	return frappe.form.formatters[fieldtype.replace(/ /g, "")] || frappe.form.formatters.Data;
};

frappe.format = function (value, df, options, doc, standard) {
	let mask_readonly = false;
	if (df?.parent) {
		const mask_fields = frappe.get_meta(df.parent)?.masked_fields;
		mask_readonly = mask_fields?.includes(df.fieldname);
	}

	if (!df || mask_readonly) df = { fieldtype: "Data" };
	if (df.fieldname == "_user_tags") df = { ...df, fieldtype: "Tag" };
	var fieldtype = df.fieldtype || "Data";

	// format Dynamic Link as a Link
	if (fieldtype === "Dynamic Link") {
		fieldtype = "Link";
		df._options = doc ? doc[df.options] : null;
	}

	var standard_formatter = frappe.form.get_formatter(fieldtype);
	var formatter = standard_formatter;

	if (!standard) {
		var custom_formatter =
			frappe.meta.get_docfield(doc?.doctype, df.fieldname)?.formatter ||
			frappe.form.formatters._get_custom_formatter(df);
		formatter = df.formatter || custom_formatter || standard_formatter;
	}

	var formatted = formatter(value, df, options, doc);

	if (typeof formatted == "string") formatted = frappe.dom.remove_script_and_style(formatted);

	return formatted;
};

frappe.get_format_helper = function (doc) {
	var helper = {
		get_formatted: function (fieldname) {
			var df = frappe.meta.get_docfield(doc.doctype, fieldname);
			if (!df) {
				console.log("fieldname not found: " + fieldname);
			}
			return frappe.format(doc[fieldname], df, { inline: 1 }, doc);
		},
	};
	$.extend(helper, doc);
	return helper;
};

frappe.form.link_formatters["User"] = function (value, doc, docfield) {
	let full_name = doc && docfield && doc[`${docfield.fieldname}_full_name`];
	return full_name || value;
};
