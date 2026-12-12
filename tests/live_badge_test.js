// DOM-free check of the Live ask "unverified" badge (web/app.js liveBadges). Run: node tests/live_badge_test.js
// No browser, no network, no Meko: the function is cut out of app.js between its markers and evaluated on its own.
const fs = require("fs"), path = require("path"), assert = require("assert");
const src = fs.readFileSync(path.join(__dirname, "..", "web", "app.js"), "utf8");
const m = src.match(/\/\/ --- live-badges[^\n]*\n([\s\S]*?)\/\/ --- end live-badges ---/);
assert.ok(m, "liveBadges block not found in web/app.js");
const liveBadges = new Function(m[1] + "\nreturn liveBadges;")();
const n = (s) => (s.match(/class="pill human unverified"/g) || []).length;
assert.strictEqual(liveBadges({}), "", "no flags -> no badge");
assert.strictEqual(liveBadges({ learning_unverified: null, reused_unverified: false }), "", "falsy flags -> no badge");
const ext = liveBadges({ route: "escalate", via: "kb", learning_unverified: true });
assert.strictEqual(n(ext), 1); assert.ok(/unverified/.test(ext) && /docs answer saved as unverified learning/.test(ext));
const reu = liveBadges({ route: "reuse", via: "memory", reused_unverified: true });
assert.strictEqual(n(reu), 1); assert.ok(/reused docs-sourced learning/.test(reu));
assert.ok(!/\bverified resolution\b/i.test(ext + reu), "badge must not call it a verified resolution");
assert.strictEqual(n(liveBadges({ learning_unverified: true, reused_unverified: true })), 2);
console.log("live_badge_test.js: 6 checks ok");
