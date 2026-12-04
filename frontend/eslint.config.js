import js from "@eslint/js";
import globals from "globals";
import pluginVue from "eslint-plugin-vue";
import vueParser from "vue-eslint-parser";
import boundaries from "eslint-plugin-boundaries";
import tsParser from "@typescript-eslint/parser";

const supportedFiles = ["**/*.{js,mjs,cjs,jsx,ts,tsx,vue}"];

export default [
    {
        ignores: ["**/node_modules/", "**/dist/", "**/build/", "**/vite.config.*"]
    },
    {
        files: supportedFiles,
        rules: js.configs.recommended.rules,
    },
    ...pluginVue.configs["flat/recommended"],
    {
        files: supportedFiles,
        languageOptions: {
            parser: vueParser,
            parserOptions: {
                parser: tsParser,
                ecmaVersion: "latest",
                sourceType: "module",
                extraFileExtensions: [".vue"],
            },
            globals: {
                ...globals.browser,
                ...globals.node,
            },
        },
        plugins: { boundaries },
        settings: {
            // Resolves every import, including the "@/" alias and imports without a file extension.
            "import/resolver": {
                typescript: {
                    project: "./tsconfig.app.json",
                    extensions: [".ts", ".tsx", ".vue", ".js"],
                },
            },
            "boundaries/elements": [
                { type: "app", pattern: "src/app/*" },
                { type: "pages", pattern: "src/pages/*" },
                { type: "widgets", pattern: "src/widgets/*" },
                { type: "features", pattern: "src/features/*" },
                { type: "entities", pattern: "src/entities/*" },
                // The shared layer has segments, not slices: its folders import each other freely.
                { type: "shared", pattern: "src/shared" },
            ],
        },
        rules: {
            "boundaries/dependencies": ["error", {
                default: "disallow",
                policies: [
                    {
                        from: { element: { type: "pages" } },
                        allow: { to: { element: { types: ["widgets", "features", "entities", "shared"] } } },
                    },
                    {
                        from: { element: { type: "widgets" } },
                        allow: { to: { element: { types: ["features", "entities", "shared"] } } },
                    },
                    {
                        from: { element: { type: "features" } },
                        allow: { to: { element: { types: ["entities", "shared"] } } },
                    },
                    {
                        from: { element: { type: "entities" } },
                        allow: { to: { element: { type: "shared" } } },
                    },
                    // Entities may use each other's types, never each other's values. Only the declaration form
                    // `import type { X }` counts as a type import; `import { type X }` counts as a value import.
                    {
                        from: { element: { type: "entities" } },
                        allow: {
                            to: { element: { type: "entities" } },
                            dependency: { kind: "type" },
                        },
                    },
                ],
            }],
        },
    },
];