module.exports = {
	parserPreset: "conventional-changelog-conventionalcommits",
	// Title GitHub gives some upstream merges
	ignores: [(message) => message.split("\n")[0].trim() === "Merge commit from fork"],
	rules: {
		"subject-empty": [2, "never"],
		"type-case": [2, "always", "lower-case"],
		"type-empty": [2, "never"],
		"type-enum": [
			2,
			"always",
			[
				"build",
				"chore",
				"ci",
				"docs",
				"feat",
				"fix",
				"perf",
				"refactor",
				"revert",
				"style",
				"test",
			],
		],
	},
};
