// Throwaway helper (not part of the deliverable): simulates a fresh clone by
// copying the committed-style sources into .fresh-check/ without .next/ or
// next-env.d.ts, then runs the given command there.
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const root = process.cwd();
const out = path.join(root, ".fresh-check");
const [cmd, ...args] = process.argv.slice(2);

fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(path.join(out, "src"), { recursive: true });
for (const dir of ["app", "components", "lib"]) {
  fs.cpSync(path.join(root, "src", dir), path.join(out, "src", dir), { recursive: true });
}
for (const file of ["package.json", "tsconfig.json", "next.config.ts", "eslint.config.mjs", "components.json"]) {
  fs.copyFileSync(path.join(root, file), path.join(out, file));
}
fs.symlinkSync(path.join(root, "node_modules"), path.join(out, "node_modules"), "dir");

const result = cmd
  ? spawnSync(cmd, args, { cwd: out, stdio: "inherit", shell: false })
  : { status: 0 };
console.log(`\n[fresh-check] exit status: ${result.status}`);
process.exit(result.status ?? 1);
