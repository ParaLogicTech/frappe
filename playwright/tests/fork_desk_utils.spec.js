import { test, expect } from "../support";

test.describe("Fork desk helpers", () => {
	test.beforeEach(async ({ page, desk }) => {
		await desk.login("Administrator");
		await page.goto("/desk/todo");
		await page.waitForFunction(
			() => window.frappe?.ui?.signature_pad && frappe.form?.formatters
		);
	});

	test("the signature dialog opens and returns a drawn signature", async ({ page }) => {
		await page.evaluate(() => {
			frappe.ui.signature_pad.show_signature_dialog({
				signatories: [{ signatory: "Manager", signatory_name: "Test Manager" }],
				callback: (output) => (window.signature_output = output),
			});
		});

		const dialog = page.locator(".modal:visible");
		const canvas = dialog.locator(".signature-pad canvas");
		await expect(canvas).toBeVisible();
		// resizing the canvas after the dialog opens clears it, so draw until the stroke stays
		await expect(async () => {
			await canvas.scrollIntoViewIfNeeded();
			const box = await canvas.boundingBox();
			await page.mouse.move(box.x + 20, box.y + 20);
			await page.mouse.down();
			await page.mouse.move(box.x + 80, box.y + 40, { steps: 5 });
			await page.mouse.up();
			await dialog.getByRole("button", { name: "Submit", exact: true }).click();
			const output = await page.evaluate(() => window.signature_output);
			expect(output?.[0].signatory_name).toBe("Test Manager");
			expect(output[0].signature_image).toContain("data:image/png");
		}).toPass({ timeout: 15000 });
	});

	test("percent values keep the number format, with only the decimals they have", async ({
		page,
	}) => {
		const formatted = await page.evaluate(() =>
			[1234.5, 12, 33.33333333, 12.0001, null].map((value) =>
				$("<div>")
					.html(frappe.format(value, { fieldtype: "Percent", precision: 2 }))
					.text()
			)
		);
		expect(formatted).toEqual(["1,234.5%", "12%", "33.33%", "12%", ""]);
	});

	test("datetimes are stored in the same format whatever the time format is", async ({
		page,
	}) => {
		const values = await page.evaluate(() => {
			const defaults = frappe.boot.sysdefaults;
			const previous = defaults.time_format;
			try {
				return ["hh:mm:ss a", "HH:mm"].map((time_format) => {
					defaults.time_format = time_format;
					return frappe.datetime.get_datetime_as_string(
						new Date(2026, 11, 24, 13, 30, 5)
					);
				});
			} finally {
				defaults.time_format = previous;
			}
		});
		expect(values).toEqual(["2026-12-24 13:30:05", "2026-12-24 13:30:05"]);
	});

	test("read-only link fields get the user's default only when mandatory", async ({ page }) => {
		const values = await page.evaluate(() => {
			const df = {
				fieldname: "language",
				fieldtype: "Link",
				options: "Language",
				read_only: 1,
			};
			const defaults = frappe.boot.user.defaults;
			const previous = defaults.language;
			defaults.language = "en";
			try {
				return [0, 1].map(
					(reqd) =>
						frappe.model.get_default_value({ ...df, reqd }, { doctype: "ToDo" }) || ""
				);
			} finally {
				defaults.language = previous;
			}
		});
		expect(values).toEqual(["", "en"]);
	});

	test("fetched fields are filled in dialogs", async ({ page, desk }) => {
		const dialog = await desk.dialog({
			title: "Fetch",
			fields: [
				{
					fieldtype: "Link",
					fieldname: "language",
					label: "Language",
					options: "Language",
				},
				{
					fieldtype: "Data",
					fieldname: "language_name",
					label: "Language Name",
					fetch_from: "language.language_name",
				},
			],
		});
		await dialog.evaluate((d) => d.set_value("language", "en"));
		await expect
			.poll(() => dialog.evaluate((d) => d.get_value("language_name")))
			.toBe("English");
	});

	test("a link field keeps working after its query throws", async ({ page, desk }) => {
		await page.goto("/desk/todo/new");
		await desk.ready();
		await page.waitForFunction(() => window.cur_frm?.doctype === "ToDo");
		const values = await page.evaluate(async () => {
			const field = cur_frm.fields_dict.role;
			const set = async (value) => {
				await Promise.resolve(field.parse_validate_and_set_in_model(value));
				return cur_frm.doc.role || "";
			};
			const output = [];
			cur_frm.doc.role = "Guest";
			field.get_query = () => frappe.throw("Test");
			output.push(await set(""));
			try {
				await set("Guest");
			} catch {
				output.push("thrown");
			}
			field.get_query = null;
			output.push(await set("System Manager"));
			return output;
		});
		expect(values).toEqual(["", "thrown", "System Manager"]);
	});

	test("select dialogs send the dialog's filters over the query's", async ({ page }) => {
		const output = await page.evaluate(async () => {
			const open = async (get_query) => {
				const msd = new frappe.ui.form.MultiSelectDialog({
					doctype: "ToDo",
					target: {},
					setters: [{ fieldtype: "Data", fieldname: "sender", label: "Sender" }],
					get_query,
					perform_search: async () => [[], 0],
				});
				await new Promise((resolve) => {
					const timer = setInterval(() => {
						if (!msd.dialog?.fields_dict.results_area || !msd.$results) return;
						clearInterval(timer);
						resolve();
					}, 50);
				});
				return msd;
			};
			const filters = {
				sender: "old",
				role: undefined,
				status: ["!=", "Closed"],
				priority: "High",
			};
			const msd = await open(() => ({ filters }));
			const cleared = msd.get_args_for_search().filters;
			await msd.dialog.set_value("sender", "new");
			const changed = msd.get_args_for_search().filters;
			msd.dialog.hide();

			const custom = await open(() => ({
				query: "test",
				filters: { rows: ["a", "b", "c"] },
			}));
			const rows = custom.get_args_for_search().filters;
			custom.dialog.hide();
			return { cleared, changed, rows };
		});
		const base = [
			["ToDo", "status", "!=", "Closed"],
			["ToDo", "priority", "=", "High"],
		];
		expect(output.cleared).toEqual(base);
		expect(output.changed).toEqual([["ToDo", "sender", "like", "%new%"], ...base]);
		expect(output.rows).toEqual({ rows: ["a", "b", "c"] });
	});

	test("moving a calendar event keeps its length", async ({ page }) => {
		const ends = await page.evaluate(async () => {
			await frappe.require("calendar.bundle.js").catch(() => {});
			const calendar = {
				field_map: { start: "from_date", end: "to_date" },
				doctype: "ToDo",
				get_system_datetime: (value) => moment(value).format("YYYY-MM-DD HH:mm:ss"),
			};
			const get_end = (allDay, end) =>
				frappe.views.Calendar.prototype.get_update_args.call(calendar, {
					id: "test",
					start: new Date(2026, 11, 6),
					end,
					allDay,
				}).args.to_date;
			return [
				get_end(true, new Date(2026, 11, 7)),
				get_end(true, new Date(2026, 11, 9)),
				get_end(false, new Date(2026, 11, 6, 15)),
			];
		});
		expect(ends).toEqual([
			"2026-12-06 23:59:59",
			"2026-12-08 23:59:59",
			"2026-12-06 15:00:00",
		]);
	});

	test("deletes linked documents only from forms that ask for it", async ({ page, desk }) => {
		await page.goto("/desk/todo/new");
		await desk.ready();
		await page.waitForFunction(() => window.cur_frm?.doctype === "ToDo");
		const calls = await page.evaluate(() => {
			const calls = [];
			const call = frappe.call;
			cur_frm._delete = () => calls.push("delete");
			frappe.call = (opts) => {
				calls.push(opts.method.split(".").pop());
				return Promise.resolve({ message: { docs: [] } });
			};
			try {
				cur_frm.savetrash();
				cur_frm.delete_all_linked_docs = true;
				cur_frm.savetrash();
			} finally {
				frappe.call = call;
			}
			return calls;
		});
		expect(calls).toEqual(["delete", "get_linked_docs_to_delete"]);
	});

	test("a comment shows without realtime", async ({ page, desk, admin }) => {
		const todo = await admin.insert_doc("ToDo", { description: "Comment target" });
		await page.goto(`/desk/todo/${todo.name}`);
		await desk.ready();
		await page.waitForFunction(() => window.cur_frm?.comment_box && cur_frm.timeline);
		await page.evaluate(() => {
			frappe.realtime.socket?.disconnect();
			frappe.realtime.off("docinfo_update");
			cur_frm.comment_box.on_submit("<p>Shown at once</p>");
		});
		await expect(page.locator(".form-footer .timeline-items").last()).toContainText(
			"Shown at once"
		);
		await expect(page.locator(".form-footer .comment-count")).toContainText("(1)");
		await admin.remove_doc("ToDo", todo.name);
	});

	test("read-only grids don't offer to duplicate rows", async ({ page, desk }) => {
		await page.goto("/desk/contact/new");
		await desk.ready();
		await page.waitForFunction(() => window.cur_frm?.fields_dict.phone_nos?.grid);
		const hidden = await page.evaluate(() => {
			const grid = cur_frm.fields_dict.phone_nos.grid;
			grid._any_rows_checked = () => true;
			return ["Read", "Write"].map((status) => {
				grid.display_status = status;
				grid.refresh_remove_rows_button();
				grid.refresh_duplicate_rows_button();
				return grid.duplicate_rows_button.hasClass("hidden");
			});
		});
		expect(hidden).toEqual([true, false]);
	});

	test("a list keeps a filter on a disabled record", async ({ page, desk, admin }) => {
		const user = "test-disabled-filter@example.com";
		await admin.create_records({
			doctype: "User",
			email: user,
			first_name: "Test",
			enabled: 0,
			send_welcome_email: 0,
		});
		await page.goto(`/desk/todo/view/list?allocated_to=${encodeURIComponent(user)}`);
		await desk.ready();
		await page.waitForFunction(() => window.cur_list?.doctype === "ToDo" && cur_list.data);
		await expect
			.poll(() =>
				page.evaluate(() =>
					cur_list.filter_area
						.get()
						.map((f) => f.slice(1, 4))
						.flat()
				)
			)
			.toEqual(["allocated_to", "=", user]);
	});

	test("blank route options stay blank", async ({ page, desk }) => {
		// from a form: a list that is still refreshing can take the next list's route options
		await page.goto("/desk/user/Administrator");
		await desk.ready();
		await page.waitForFunction(() => window.cur_frm?.docname === "Administrator");
		const search = await page.evaluate(() => {
			frappe.route_options = { allocated_to: undefined, role: null, priority: "High" };
			frappe.set_route("List", "ToDo", "List");
			return window.location.search;
		});
		expect(search).toBe("?allocated_to=&role=&priority=High");
		await expect
			.poll(() =>
				page.evaluate(() => window.cur_list?.filter_area?.get().map((f) => f.slice(1, 4)))
			)
			.toEqual([["priority", "=", "High"]]);
	});

	test("dropdowns with a custom query aren't cached", async ({ page, desk }) => {
		const dialog = await desk.dialog({
			title: "Cache",
			fields: [
				{
					fieldtype: "Link",
					fieldname: "language",
					label: "Language",
					options: "Language",
				},
				{ fieldtype: "Link", fieldname: "user", label: "User", options: "User" },
			],
		});
		await dialog.evaluate((d) => {
			d.fields_dict.user.get_query = () => ({
				query: "frappe.core.doctype.user.user.user_query",
			});
		});
		const methods = [];
		for (const fieldname of ["language", "user"]) {
			const request = page.waitForRequest(
				(r) => r.url().includes("search_link") && !r.url().includes("validate")
			);
			await dialog.evaluate(
				(d, fieldname) => d.fields_dict[fieldname].on_input(),
				fieldname
			);
			methods.push((await request).method());
		}
		expect(methods).toEqual(["GET", "QUERY"]);
	});

	test("quick entry of a submittable document stays open for Submit", async ({
		page,
		desk,
		admin,
	}) => {
		const doctype = "Test Submit Quick Entry";
		await admin.insert_doc(
			"DocType",
			{
				name: doctype,
				module: "Custom",
				custom: 1,
				is_submittable: 1,
				quick_entry: 1,
				fields: [{ fieldname: "title", label: "Title", fieldtype: "Data", reqd: 1 }],
				permissions: [
					{ role: "System Manager", read: 1, write: 1, create: 1, submit: 1, cancel: 1 },
				],
			},
			true
		);
		await page.goto("/desk/todo");
		await desk.ready();
		await page.evaluate(
			(doctype) => frappe.ui.form.make_quick_entry(doctype, (doc) => (window.entered = doc)),
			doctype
		);
		const dialog = desk.get_open_dialog();
		await dialog.locator('input[data-fieldname="title"]').fill("Test");
		await dialog.getByRole("button", { name: "Save", exact: true }).click();
		const submit = dialog.getByRole("button", { name: "Submit", exact: true });
		await expect(submit).toBeVisible();
		await submit.click();
		await expect.poll(() => page.evaluate(() => window.entered?.docstatus)).toBe(1);
		await expect(dialog).toBeHidden();
	});

	test("Ctrl+P prints the form on screen, and does nothing on a list", async ({
		page,
		desk,
		admin,
	}) => {
		const todo = await admin.insert_doc("ToDo", { description: "ctrl p" });
		await page.goto(`/desk/todo/${todo.name}`);
		await page.waitForFunction(() => window.cur_frm?.doctype === "ToDo" && cur_frm.doc);
		// another form set up later used to take over the shortcut
		await page.evaluate(() => frappe.set_route("Form", "User", "Administrator"));
		await page.waitForFunction(() => window.cur_frm?.doctype === "User" && cur_frm.doc);

		await page.evaluate(() => frappe.set_route("List", "Note", "List"));
		await page.waitForFunction(() => window.cur_list?.doctype === "Note" && cur_list.data);
		await page.keyboard.press("Control+p");
		await page.waitForTimeout(500);
		expect(await page.evaluate(() => frappe.get_route()[0])).toBe("List");

		await page.evaluate((name) => frappe.set_route("Form", "ToDo", name), todo.name);
		await page.waitForFunction(
			() => window.cur_frm?.doctype === "ToDo" && frappe.get_route()[0] === "Form"
		);
		await page.evaluate(() => document.activeElement?.blur());
		await page.keyboard.press("Control+p");
		await expect
			.poll(() => page.evaluate(() => frappe.get_route()))
			.toEqual(["print", "ToDo", todo.name]);
		await expect(page.locator("#page-print .menu-btn-group")).toContainText("Print Now");
	});

	test("Report Builder edits and copies the plain text", async ({ page, desk, admin }) => {
		const title = `A & B "test" ${Date.now()}`;
		await admin.insert_doc("Note", { title });
		await page.goto(`/desk/note/view/report?title=${encodeURIComponent(title)}`);
		await desk.ready();
		await expect(
			page.locator(".dt-row-0 .dt-cell__content", { hasText: title })
		).toBeVisible();
		const contents = await page.evaluate(() =>
			cur_list.datatable.datamanager.getRow(0).map((cell) => cell.content)
		);
		expect(contents).toContain(title);
		const shown = await page.evaluate(() => {
			const col = cur_list.columns.find((c) => c.field === "title");
			const row = cur_list.build_row({ name: "x", title: "<img src=x>" });
			return row[cur_list.columns.indexOf(col)].format("<img src=x>");
		});
		expect(shown).not.toContain("<img");
	});

	test("clearing a filter puts the box back on its own match type", async ({ page, desk }) => {
		await page.goto("/desk/todo/view/list?name=some-todo");
		await desk.ready();
		const match_type = () =>
			page.evaluate(
				() => window.cur_list?.filter_area?.get_standard_field("name")?.df.match_type
			);
		await expect.poll(match_type).toBe("=");
		await page.evaluate(() => cur_list.filter_area.clear(false));
		expect(await match_type()).toBe("like");
	});

	test("small list helpers", async ({ page, desk, admin }) => {
		await admin.insert_doc("ToDo", { description: "arrow keys" });
		await page.goto("/desk/todo/view/list");
		await desk.ready();
		await page.evaluate(() => cur_list.filter_area.clear());
		await expect(page.locator(".list-row-container[tabindex]").first()).toBeVisible();
		const result = await page.evaluate(() => ({
			tags: $(cur_list.get_tags_html(",one,two,three", 2)).length,
			subtree: frappe.ui.FilterGroup.fits_box(
				{ df: { fieldtype: "Link" } },
				"subtree of",
				"x"
			),
		}));
		expect(result).toEqual({ tags: 2, subtree: true });

		// again if a refresh redraws the rows
		await expect(async () => {
			await page.evaluate(() => document.activeElement?.blur());
			await page.keyboard.press("ArrowDown");
			await expect(page.locator(".list-row-container[tabindex]:focus")).toHaveCount(1, {
				timeout: 500,
			});
		}).toPass();

		// the page size equal to what's loaded used to ask for every row
		const page_length = await page.evaluate(() => {
			cur_list.page_length = 500;
			cur_list.paging_button_group.opts.on_change(500);
			return cur_list.page_length;
		});
		expect(page_length).toBe(500);
	});

	test("a report prints with page breaks between groups", async ({ page, desk, admin }) => {
		const report = "Test Page Break Report";
		await admin.insert_doc("ToDo", { description: "page break" });
		await admin.insert_doc(
			"Report",
			{
				report_name: report,
				ref_doctype: "ToDo",
				report_type: "Query Report",
				is_standard: "No",
				query: "select name, status from `tabToDo` limit 5",
			},
			true
		);
		await page.goto(`/desk/query-report/${report}`);
		await desk.ready();
		await page.waitForFunction(() => window.frappe?.query_report?.data?.length);
		await page.evaluate(() => {
			const get_print_html = frappe.query_report.get_print_html;
			frappe.query_report.get_print_html = function (settings) {
				window.page_breaks = settings.page_break_groups;
				return get_print_html.apply(this, arguments);
			};
			document.activeElement?.blur();
		});
		await page.keyboard.press("Control+p");
		const check = page.locator('#page-report-print input[data-fieldname="page_break_groups"]');
		await expect(check).toBeVisible();
		await check.check();
		await expect.poll(() => page.evaluate(() => window.page_breaks)).toBe(1);
	});

	test("the print view opens with the default format, not the last one used", async ({
		page,
		api,
		desk,
		admin,
	}) => {
		const format = "Test Last Used Format";
		await admin.insert_doc(
			"Print Format",
			{
				name: format,
				doc_type: "ToDo",
				standard: "No",
				custom_format: 1,
				html: "last used",
			},
			true
		);
		const todo = await admin.insert_doc("ToDo", { description: "default format" });
		// as saved by earlier versions
		await api.call("frappe.model.utils.user_settings.save", {
			doctype: "ToDo",
			user_settings: JSON.stringify({ print_format: format }),
		});
		await page.goto(`/desk/todo/${todo.name}`);
		await page.waitForFunction(() => window.cur_frm?.doctype === "ToDo" && cur_frm.doc);
		await page.evaluate(() => cur_frm.print_doc());
		await desk.ready();
		const picked = page.locator('#page-print input[data-fieldname="print_format"]');
		await expect(picked).toBeVisible();
		await expect(page.locator("#page-print .preview-beta-wrapper iframe")).toBeVisible();
		await page.waitForTimeout(500);
		expect(await picked.inputValue()).not.toBe(format);
	});

	test("changing the print format keeps the letter head picked", async ({
		page,
		desk,
		admin,
	}) => {
		const letter_head = "Test Picked Letter Head";
		// a site's first letter head becomes the default, so the picked one comes second
		for (const letter_head_name of ["Test Other Letter Head", letter_head]) {
			await admin.insert_doc(
				"Letter Head",
				{ letter_head_name, source: "HTML", content: letter_head_name },
				true
			);
		}
		for (const [name, format_data] of [
			["Test Plain Format", null],
			["Test No Letter Head Format", JSON.stringify({ letter_head: "" })],
		]) {
			await admin.insert_doc(
				"Print Format",
				{
					name,
					doc_type: "ToDo",
					standard: "No",
					custom_format: 1,
					html: name,
					format_data,
				},
				true
			);
		}
		const todo = await admin.insert_doc("ToDo", { description: "letter head" });
		await page.goto(`/desk/todo/${todo.name}`);
		await page.waitForFunction(() => window.cur_frm?.doctype === "ToDo" && cur_frm.doc);
		await page.evaluate(() => cur_frm.print_doc());
		await desk.ready();
		await expect(page.locator("#page-print .preview-beta-wrapper iframe")).toBeVisible();

		const pick = (fieldname, value) =>
			page.evaluate(
				async ([fieldname, value]) => {
					const field = (name) =>
						$(`#page-print .frappe-control[data-fieldname="${name}"]`)[0].fieldobj;
					await field(fieldname).set_value(value);
					await frappe.timeout(1);
					return field("letterhead").get_value() || "";
				},
				[fieldname, value]
			);
		await pick("letterhead", letter_head);
		expect(await pick("print_format", "Test Plain Format")).toBe(letter_head);
		expect(await pick("print_format", "Test No Letter Head Format")).toBe("");
	});

	test("a report's CSV data keeps durations in seconds, and exporting leaves the cells alone", async ({
		page,
	}) => {
		const result = await page.evaluate(() => {
			const cells = [
				{ content: "Task", column: { fieldtype: "Data" } },
				{ content: 3700, column: { fieldtype: "Duration" } },
			];
			const row = Object.assign([...cells], { meta: { rowIndex: 0, indent: 1 } });
			const report = {
				raw_data: {},
				datatable: {
					bodyRenderer: { visibleRows: [row], visibleRowIndices: [0] },
					datamanager: { getStandardColumnCount: () => 0 },
				},
			};
			const get_data = frappe.views.QueryReport.prototype.get_data_for_csv;
			return [get_data.call(report, 1), get_data.call(report, 1)];
		});
		expect(result).toEqual([[["   Task", 3700]], [["   Task", 3700]]]);
	});

	test("a report PDF made on the server leaves out filters hidden in print", async ({
		page,
	}) => {
		const filters = await page.evaluate(() => {
			const values = { company: "Test Company", secret: "hidden" };
			const report = {
				data: [],
				raw_data: {},
				get_filter_values: () => ({ ...values }),
				get_filter: (fieldname) => ({
					df: {
						fieldname,
						label: fieldname,
						fieldtype: "Data",
						print_hide: fieldname === "secret" ? 1 : 0,
					},
				}),
				get_validated_visible_indexes: () => [],
				get_pdf_filename: () => "test",
			};
			const original = frappe.download_report_pdf;
			let args;
			frappe.download_report_pdf = (opts) => (args = opts);
			try {
				frappe.views.QueryReport.prototype.download_pdf_from_server.call(
					report,
					{ include_filters: 1 },
					{ type: "print_format", print_format: "Test" }
				);
			} finally {
				frappe.download_report_pdf = original;
			}
			return Object.keys(args.applied_filters);
		});
		expect(filters).toEqual(["company"]);
	});

	test("changing a notification's channel from Email clears its email template", async ({
		page,
	}) => {
		await page.evaluate(() => frappe.new_doc("Notification", { channel: "Email" }));
		await page.waitForFunction(
			() => window.cur_frm?.doctype === "Notification" && cur_frm.doc.channel === "Email"
		);
		const template = await page.evaluate(async () => {
			cur_frm.doc.email_template = "Test Template";
			await cur_frm.set_value("channel", "SMS");
			await frappe.timeout(0.5);
			return cur_frm.doc.email_template;
		});
		expect(template || "").toBe("");
	});

	test("a refused request on the website runs its error handler once", async ({ page }) => {
		await page.goto("/about");
		await page.waitForFunction(() => window.frappe?.call);
		const calls = await page.evaluate(async () => {
			let calls = 0;
			await new Promise((resolve) => {
				frappe
					.call({
						method: "frappe.client.insert",
						args: { doc: { doctype: "ToDo" } },
						error: () => calls++,
					})
					.always(() => setTimeout(resolve, 300));
			});
			return calls;
		});
		expect(calls).toBe(1);
	});
});
