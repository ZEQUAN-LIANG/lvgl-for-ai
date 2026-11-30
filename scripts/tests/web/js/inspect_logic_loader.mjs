import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const logic = require(
  join(here, "..", "..", "..", "..", "console", "web", "templates", "inspect_logic.js")
);

export default logic;
