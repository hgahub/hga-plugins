import snapshot from "../api/snapshot.json";
import { serve } from "./handler.mjs";

export default {
  fetch(request, env) {
    return serve(request, env.MCP_LIMIT, snapshot);
  },
};
