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

	test("read-only link fields get the user's default", async ({ page }) => {
		const value = await page.evaluate(() => {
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
				return frappe.model.get_default_value(df, { doctype: "ToDo" });
			} finally {
				defaults.language = previous;
			}
		});
		expect(value).toBe("en");
	});
});
