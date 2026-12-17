export function layout(nonce, content) {
  return `<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Private dashboard · HGA</title>
<style nonce="${nonce}">
  * { box-sizing:border-box }
  body { margin:0; background:#f6f8f4; color:#153c34; font:1rem/1.55 system-ui,sans-serif }
  main { width:min(36rem,92%); margin:clamp(2rem,10vh,8rem) auto }
  header { display:flex; align-items:center; gap:.7rem; font-weight:700 }
  svg { flex:none }
  section { background:white; border:1px solid #d6e2d9; border-radius:1rem;
    margin:1.75rem 0 1rem; padding:clamp(1.2rem,5vw,2.4rem) }
  small { font-weight:700; color:#236657; text-transform:uppercase; letter-spacing:.1em; overflow-wrap:anywhere }
  h1 { margin:.6rem 0; font-size:clamp(2rem,6vw,2.8rem); line-height:1.1; letter-spacing:-.04em }
  p, dt, footer { color:#52665e }
  dl { margin:1.6rem 0 }
  dl div { display:flex; flex-wrap:wrap; justify-content:space-between; gap:.4rem;
    padding:.75rem 0; border-top:1px solid #dfe7df }
  dd { margin:0; font-weight:650; overflow-wrap:anywhere }
  button { font:inherit; font-weight:650; cursor:pointer; padding:.7rem 1.3rem; border:0;
    color:white; background:#074d42; border-radius:.6rem }
  button:hover { background:#126250 }
  footer { font-size:.9rem }
  a { color:#075f51; font-weight:600 }
  section > a:not([hidden]) { display:inline-block; margin-top:.75rem }
  input { max-width:100%; accent-color:#074d42 }
  input[type=file] { display:block; font:inherit; margin-top:.5rem; border:1px dashed #91aaa2;
    background:#f6faf8; border-radius:.6rem; padding:.7rem; width:100% }
  ::file-selector-button { cursor:pointer; padding:.35rem .65rem; font:inherit; border:0;
    border-radius:.4rem; background:#deeee7; color:#075f51; margin-right:.6rem }
  label { display:block; margin:1rem 0 }
  h2 { font-size:1.15rem; margin-top:0 }
  details { margin-top:1.25rem; border-top:1px solid #dfe7df; padding-top:1rem }
  summary { cursor:pointer; color:#923c2b; font-weight:600 }
  button:disabled { background:#e4ece8; color:#48625b; cursor:default }
  button.danger { background:#923c2b }
  :focus-visible { outline:3px solid #30715e; outline-offset:4px }
  [role=status], [role=alert] { color:#923c2b; font-weight:600 }
  p:empty { display:none }
  time { font-weight:600 }
</style>
<main>
  <header>
    <svg aria-hidden="true" width="32" height="32" viewBox="0 0 32 32">
      <rect width="32" height="32" rx="8" fill="#074d42" />
      <path d="M8 8v16M24 8v16M8 16h6l4-5m0 10 6-5" fill="none" stroke="#cbf578" stroke-width="3.5" />
    </svg> HGA · Private dashboard
  </header>
  ${content}
  <footer>Signing out ends your Cloudflare Access session across this organization.</footer>
</main>
</html>`;
}

export function page(tenant, provider, nonce, marker, sync) {
  return layout(nonce, `<section>
    <small>Invite-only pilot</small>
    <h1>Access confirmed</h1>
    <p>${sync ? "Your local dashboard never uploads automatically." : "Metric sync is off. You can still view your metrics in the local HGA dashboard."}</p>
    <dl>
      <div><dt>Workspace</dt><dd>${tenant}</dd></div>
      <div><dt>Signed in with</dt><dd>${provider === "github" ? "GitHub" : "Google"}</dd></div>
      <div><dt>Metric sync</dt><dd>${sync ? '<a href="/sync">Manage private snapshot</a>' : "Off"}</dd></div>
    </dl>
    <form action="/logout" method="post">
      <input type="hidden" name="session" value="${marker}">
      <button>Sign out</button>
    </form>
  </section>`);
}
