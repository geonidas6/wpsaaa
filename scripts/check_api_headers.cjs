const assert = require("node:assert/strict");
const fs = require("node:fs");

const source = fs.readFileSync("backend/static/app.js", "utf8");
const functionSource = source.slice(source.indexOf("async function api("), source.indexOf("\nfunction show("));
let request;
const fetchMock = async (path, options) => {
  request = { path, options };
  return { ok: true, status: 201, json: async () => ({ id: "created" }) };
};
const api = new Function("fetch", `${functionSource}\nreturn api;`)(fetchMock);

api("/api/sites", {
  method: "POST",
  headers: { "Idempotency-Key": "test-key" },
  body: JSON.stringify({ name: "Site test", description: "Boutique" }),
}).then((result) => {
  assert.equal(result.id, "created");
  assert.equal(request.path, "/api/sites");
  assert.equal(request.options.credentials, "same-origin");
  assert.equal(request.options.headers["Content-Type"], "application/json");
  assert.equal(request.options.headers["Idempotency-Key"], "test-key");
  assert.equal(JSON.parse(request.options.body).description, "Boutique");
  console.log("site request sends JSON and idempotency headers");
}).catch((error) => { console.error(error); process.exitCode = 1; });
