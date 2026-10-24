// D-284: the live no-inspection rule is lifted. Tests of the masking machinery import this first, so cli/no-inspection.ts
// (and any runner they spawn, which inherits the environment) reads the fixture rule that masks the four test states.
import { join } from "node:path";

export const FIXTURE_RULE = join(import.meta.dirname, "no_inspection_fixture.json");
process.env.GLASSBOX_NO_INSPECTION_FILE = FIXTURE_RULE;
