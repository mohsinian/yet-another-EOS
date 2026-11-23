// Throwaway smoke-test helper (not part of the deliverable).
// Writes smoke-tmp/mock-data.json, which the temporary fixture routes import.
import fs from "node:fs";
import path from "node:path";
import { buildMockData, loadSeed } from "./mock-api.mjs";

const data = buildMockData(loadSeed());
fs.writeFileSync(path.join(import.meta.dirname, "mock-data.json"), JSON.stringify(data, null, 2));
console.log(`mock-data.json: ${data.users.length} users, ${Object.keys(data.me).length} Me payloads`);
