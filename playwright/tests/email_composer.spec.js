import { test, expect } from "../support";

test.describe("Email Composer", () => {
	const test_user = "test_email_composer@example.com";

	test.beforeAll(async ({ admin }) => {
		await admin.insert_doc(
			"User",
			{
				email: test_user,
				first_name: "Test Email Composer",
				language: "de",
				send_welcome_email: 0,
			},
			true
		);
	});

	test("picks print language from the document, not the system language", async ({ page }) => {
		await page.goto(`/desk/user/${test_user}`);
		await expect.poll(() => page.evaluate(() => window.cur_frm?.doc?.language)).toBe("de");

		await page.evaluate(() => {
			new frappe.views.CommunicationComposer({ frm: cur_frm, doc: cur_frm.doc });
		});

		await expect(page.locator(".email-composer-modal .modal-dialog")).toBeVisible();
		await expect
			.poll(() => page.evaluate(() => window.cur_dialog?.get_value("print_language")))
			.toBe("de");
	});

	test("inserts the default email template in the first email only", async ({ page, admin }) => {
		const template = "Test Default Template";
		await admin.insert_doc(
			"Email Template",
			{
				name: template,
				subject: "Hello {{ first_name }}",
				response: "<p>Default template text</p>",
			},
			true
		);

		await page.goto(`/desk/user/${test_user}`);
		await expect.poll(() => page.evaluate(() => window.cur_frm?.doc?.name)).toBe(test_user);

		const open_composer = async (options = {}) => {
			await page.evaluate(
				([template, options]) => {
					cur_frm.meta.default_email_template = template;
					window.composer = new frappe.views.CommunicationComposer({
						frm: cur_frm,
						doc: cur_frm.doc,
						...options,
					});
				},
				[template, options]
			);
			await expect.poll(() => page.evaluate(() => window.composer.values_set)).toBe(true);
			return await page.evaluate(() => ({
				subject: window.composer.dialog.get_value("subject"),
				content: window.composer.dialog.get_value("content"),
				template: window.composer.dialog.get_value("email_template"),
			}));
		};
		const count = (content) => content.split("Default template text").length - 1;

		const first = await open_composer();
		expect(first.subject).toBe("Hello Test Email Composer");
		expect(first.template).toBe(template);
		expect(count(first.content)).toBe(1);

		// opened again with the draft: not inserted twice
		await page.evaluate(() => window.composer.dialog.hide());
		expect(count((await open_composer()).content)).toBe(1);
		await page.evaluate(() => window.composer.dialog.hide());

		// content given by the caller is kept, the template is only offered
		const given = await open_composer({ message: "<p>Given message</p>", subject: "Given" });
		expect(given.subject).toBe("Given");
		expect(given.content).toContain("Given message");
		expect(count(given.content)).toBe(0);
		await expect(page.locator(".email-composer-template-banner:visible")).toContainText(
			template
		);
	});
});
