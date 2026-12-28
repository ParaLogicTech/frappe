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
});
