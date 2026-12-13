export const styles = `
:root {
  font: 16px/1.5 system-ui, sans-serif;
  color: #142e2a;
  background: #fafaf5;
  --green: #074d42;
  --line: #cddbd1;
}
* { box-sizing: border-box }
body, h1, h2, p, ul { margin: 0 }
nav, main, footer { width: min(91%, 1050px); margin: auto; overflow-wrap: anywhere }
nav, .bar { display: flex; justify-content: space-between; align-items: center; gap: 12px }
header, .bar, li { border-bottom: 1px solid var(--line) }
nav { padding: 21px 0 }
a { color: var(--green); text-underline-offset: 4px }
nav a, .item { text-decoration: none }
nav a { font-size: 19px }
nav strong { background: var(--green); color: #d3f797; padding: 5px 9px; border-radius: 6px; margin-right: 5px }
main { margin: 54px auto }
footer { margin-bottom: 36px }
.eyebrow, nav span { font: 600 13px ui-monospace, monospace; text-transform: uppercase; letter-spacing: 1px }
.eyebrow::before { content: ""; display: inline-block; background: #9bd663; width: 10px; height: 10px; border-radius: 50%; margin-right: 9px }
h1 { font: 400 clamp(44px,6vw,74px)/1.07 Georgia, serif; letter-spacing: -.05em; margin: 14px 0 }
h2 { font-size: 22px; letter-spacing: -.03em }
p, small, footer { color: #50645f }
p { max-width: 66ch; margin: 6px 0 }
form, article { padding: 22px; border-radius: 14px; border: 1px solid var(--line) }
form { display: grid; grid-template-columns: 2fr 1.25fr 1fr 1.45fr auto; align-items: end; gap: 14px; margin: 30px 0; background: #e7f0e5 }
label, button { font-size: 14px; font-weight: 650; min-width: 0 }
button, input, select { font: inherit; background: white; color: inherit; border: 1px solid #8da49d; border-radius: 7px; padding: 8px; height: 46px; margin-top: 6px; width: 100%; min-width: 0; font-size: 16px; font-weight: 400 }
button { cursor: pointer; font-weight: 600; background: var(--green); color: white; padding: 0 22px; border: none }
:focus-visible { outline: 3px solid #864003; outline-offset: 3px }
button:hover { background: #156352 }
.bar { padding: 10px 0 }
ul { padding: 0; list-style: none }
.item { display: grid; grid-template-columns: minmax(0,2fr) 1fr minmax(0,1.4fr) 110px auto; align-items: center; padding: 20px 10px; gap: 14px }
.item:hover { background: #eef4e9 }
.item strong, article strong { font-size: 20px }
small, code { display: block }
.tag, .change { width: fit-content; padding: 3px 11px; background: #dfeddb; color: var(--green); border-radius: 18px; font-size: 14px }
.item b { font-size: 23px }
.compare { grid-template-columns: minmax(0,1fr) auto auto }
.compare a { align-self: center }
.cards { display: grid; grid-auto-columns: minmax(0,1fr); grid-auto-flow: column; gap: 16px; margin: 24px 0 }
article, table { background: white }
summary { cursor: pointer; color: var(--green); margin-top: 10px }
.warning { color: #793400; background: #fff3e4; padding: 8px }
aside { margin-top: 20px; padding: 14px 18px; border-left: 4px solid #8bae54; background: #e7f0e5 }
tr:target { background: #fff6da; scroll-margin-top: 32vh }
section { margin-top: 38px }
table { width: 100%; table-layout: fixed; border-collapse: collapse; margin-top: 15px; text-align: left }
caption { position: absolute; clip-path: inset(50%); width: 1px; height: 1px; overflow: hidden }
th, td { padding: 13px; vertical-align: top; border: 1px solid var(--line) }
thead { background: #e7f0e5 }
.unknown { color: #685643; font-style: italic }
.change { border-radius: 4px; background: #ffefbd; color: #724300; margin-top: 4px; font-size: 13px }
@media (max-width: 900px) {
  form { grid-template-columns: repeat(2, minmax(0, 1fr)) }
  .item { grid-template-columns: 1.6fr 1fr }
  .item b { display: none }
  .tag { justify-self: end }
  .item span:nth-child(4) { text-align: right }
}
@media (max-width: 600px) {
  nav span { display: none }
  main { margin: 30px auto }
  form, .compare, .cards { grid-template-columns: minmax(0,1fr); grid-auto-flow: row; gap: 10px }
  form, article { padding: 14px }
  .item { padding: 16px 0; gap: 8px }
  table { font-size: 14px }
  th, td { padding: 8px 5px }
  .change { font-size: 12px; padding: 3px 4px }
}
`;
