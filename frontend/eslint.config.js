// Lint rules for the finode app: strict TypeScript, the rules of hooks and accessibility. Zero warnings allowed.
import js from "@eslint/js";
import jsxA11y from "eslint-plugin-jsx-a11y-x";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist", "src/api/schema.d.ts", "src/**/*.module.css.d.ts"] },
  js.configs.recommended,
  ...tseslint.configs.strictTypeChecked,
  ...tseslint.configs.stylisticTypeChecked,
  reactHooks.configs.flat["recommended-latest"],
  jsxA11y.configs.strict,
  {
    languageOptions: {
      globals: globals.browser,
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
  },
  // Which folder may use which (docs/developer/code-map.md): the shared parts, then the features, then the app. A feature
  // never uses another; what two of them need is shared. Tests draw the whole app, so they are left out.
  {
    files: ["src/{components,hooks,lib,api}/**/*.{ts,tsx}"],
    ignores: ["**/*.test.*"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            { regex: "^(\\.\\./)+(features|app|test)/", message: "A shared part uses no feature and nothing of app/." },
          ],
        },
      ],
    },
  },
  {
    files: ["src/features/**/*.{ts,tsx}"],
    ignores: ["**/*.test.*"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              regex: "^\\.\\./[^.]",
              message: "A feature never uses another: move what both need to components/ or hooks/.",
            },
            { regex: "^(\\.\\./)+(features|app|test)/", message: "A feature uses only the shared parts." },
          ],
        },
      ],
    },
  },
  // Plain JavaScript run by Node (configs and scripts): no type information, Node's globals.
  {
    files: ["eslint.config.js", "scripts/**/*.mjs"],
    ...tseslint.configs.disableTypeChecked,
    languageOptions: { globals: globals.node, parserOptions: { projectService: false } },
  },
);
