import snapshot from "./snapshot.json";
import { serve } from "./handler.mjs";

export default {
  fetch(request, env) {
    return serve(request, env.MCP_LIMIT, snapshot);
  },
};
