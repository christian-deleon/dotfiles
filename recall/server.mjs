// Searches one project's QMD index over a Unix socket, for cli/src/dotcli/recall/qmd.py.
// It stays up between searches so the embedding model stays loaded, and ends itself when idle.
//
// QMD has a server too, but that one returns at most 20 matches however many are asked for.
//
// Usage: node server.mjs <qmd package> <index.sqlite> <index.yml> <socket>
// POST {text, limit, collections, filter, by} answers {results}. By "meaning" these are the
// closest entries; by "words" and "date" only those that contain the text, best or newest first.
import { rmSync } from "node:fs";
import { createServer } from "node:http";
import { connect } from "node:net";
import { loadavg } from "node:os";
import { join } from "node:path";
import { text as read } from "node:stream/consumers";
import { pathToFileURL } from "node:url";

const IDLE_MS = 30 * 60 * 1000;
const SNIPPET_CHARS = 300;

const [qmd, dbPath, configPath, socket] = process.argv.slice(2);
const { createStore, extractSnippet } = await import(pathToFileURL(join(qmd, "dist/index.js")));
const store = await createStore({ dbPath, configPath });

// QMD ranks before it cuts to the limit, so the newest are only known once all are read.
async function containing({ text, limit, collections, filter, by }) {
  const phrase = `"${text.replaceAll('"', " ")}"`;
  const newest = by === "date";
  const found = await store.searchLex(phrase, {
    limit: newest ? Number.MAX_SAFE_INTEGER : limit,
    collection: collections,
    filter,
  });
  if (!newest) return found;
  const day = (hit) => hit.metadata?.date ?? "9999";
  return found.sort((a, b) => (day(a) < day(b)) - (day(a) > day(b))).slice(0, limit);
}

async function search(query) {
  const { text, limit, collections, filter, by } = query;
  const found =
    by === "meaning"
      ? await store.searchVector(text, { limit, collection: collections, filter })
      : await containing(query);
  return found.map((hit) => {
    const { line, snippet } = extractSnippet(hit.body, text, SNIPPET_CHARS, hit.chunkPos);
    return { file: hit.displayPath, title: hit.title, metadata: hit.metadata, line, snippet };
  });
}

const idle = setTimeout(() => process.exit(0), IDLE_MS);

// One line when a search arrives and one when it ends, so a search the client gave up on shows
// whether it was slow, waiting behind others or never finished. The words searched for stay out.
let asked = 0;
let running = 0;
function note(id, said) {
  const load = loadavg()[0].toFixed(1);
  console.log(`${new Date().toISOString()} ${process.pid}#${id} ${said} load=${load}`);
}

const server = createServer(async (request, response) => {
  idle.refresh();
  const id = ++asked;
  const began = Date.now();
  let status = 200;
  let answer;
  try {
    const query = JSON.parse(await read(request));
    const { by, limit, collections } = query;
    note(id, `start by=${by} limit=${limit} in=${collections} running=${++running}`);
    try {
      answer = { results: await search(query) };
    } finally {
      running--;
    }
  } catch (error) {
    status = 500;
    answer = { error: String(error?.message ?? error) };
  }
  note(id, `end status=${status} ms=${Date.now() - began}`);
  response.writeHead(status, { "Content-Type": "application/json" });
  response.end(JSON.stringify(answer));
});

// A killed server leaves its socket file behind; a live one means another start won.
server.once("error", (error) => {
  if (error.code !== "EADDRINUSE") throw error;
  connect(socket)
    .once("connect", () => process.exit(0))
    .once("error", () => {
      rmSync(socket, { force: true });
      server.listen(socket);
    });
});
server.listen(socket);
