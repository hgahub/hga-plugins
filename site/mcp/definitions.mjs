// Export exactly the discovery payload for #215 without reading a report or snapshot.
import { definitions } from "./tools.mjs";
console.log(JSON.stringify({ tools: definitions }, null, 2));
