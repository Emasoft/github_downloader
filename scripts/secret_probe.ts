/* Internal Bun subprocess. Only an aggregate count, never input or redaction text, crosses back. */
import { pathToFileURL } from "node:url";

try {
  const pipeline = Bun.argv[2];
  if (!pipeline || Bun.argv.length !== 3) throw new Error();
  const { redactAll } = await import(pathToFileURL(pipeline).href);
  const passes = new Set(["secrets", "cards"]);
  const input: unknown = JSON.parse(await Bun.stdin.text());
  if (!Array.isArray(input) || !input.every((value) => typeof value === "string")) {
    throw new Error();
  }
  let count = 0;
  for (const value of input) {
    const { hits } = redactAll(value, [], passes);
    for (const n of Object.values(hits)) {
      if (typeof n !== "number" || !Number.isSafeInteger(n) || n < 1) throw new Error();
      count += n;
    }
  }
  if (!Number.isSafeInteger(count)) throw new Error();
  process.stdout.write(`${count}\n`);
} catch {
  process.exitCode = 2;
}
