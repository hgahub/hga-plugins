#!/usr/bin/env bash
# The same disposable checks run locally and in CI. No Cloudflare login or remote bindings.
set -euo pipefail
cd "$(dirname "$0")/.."

node site/check-pilot.mjs
npm ci --prefix site/mcp --no-audit --no-fund --ignore-scripts
node --test site/catalogue.test.mjs site/product.test.mjs site/disclosure.test.mjs site/registry.test.mjs site/registry/staging/history.test.mjs site/api/query.test.mjs site/mcp/service.test.mjs

tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export WRANGLER_SEND_METRICS=false WRANGLER_LOG_PATH="$tmp/logs"
npm install --prefix "$tmp" --no-audit --no-fund --ignore-scripts wrangler@4.92.0 miniflare@4.20260515.0 playwright-core@1.65.1
# The dashboard needs native Access simulation. Keep the registry on its pinned v4 API.
npm install --prefix "$tmp/native" --no-audit --no-fund --ignore-scripts miniflare@5.20261210.1
if [[ "${HGA_SITE_BROWSER:-}" == "1" ]]; then
  node tests/dashboard.browser.mjs "$tmp/node_modules/playwright-core/index.mjs"
  node site/product.browser.mjs "$tmp/node_modules/playwright-core/index.mjs"
fi
wrangler="$tmp/node_modules/.bin/wrangler"
"$wrangler" deploy --dry-run --config site/wrangler.jsonc --outdir "$tmp/pilot"
"$wrangler" deploy --dry-run --config site/api/wrangler.jsonc --outdir "$tmp/api"
node site/api/local.mjs "$tmp/api/worker.js"
"$wrangler" deploy --dry-run --config site/mcp/wrangler.jsonc --outdir "$tmp/mcp"
node site/mcp/local.mjs "$tmp/mcp/worker.js" "${HGA_MCP_PYTHON:-}"
"$wrangler" deploy --dry-run --config site/registry/wrangler.jsonc --outdir "$tmp/registry"
node site/registry/smoke.mjs "$tmp/registry/worker.js"
"$wrangler" deploy --dry-run --config site/registry/staging/wrangler.jsonc --outdir "$tmp/staging"
node site/registry/staging/local.mjs "$tmp/staging/worker.js"
"$wrangler" deploy --dry-run --config site/dashboard/wrangler.jsonc --outdir "$tmp/native/dist"
node site/dashboard/local.mjs "$tmp/native/dist/worker.js"
