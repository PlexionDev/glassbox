// D-284: the live list (masked-states.json) is empty since the lift. Masking tests import this first, so src/contract.ts and any
// cli.ts they spawn (which inherits the environment) read the fixture list of four test states.
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

process.env.GLASSBOX_NO_INSPECTION_FILE = join(dirname(fileURLToPath(import.meta.url)), "fixtures", "masked-states.json");
