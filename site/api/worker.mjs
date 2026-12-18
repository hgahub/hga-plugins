import snapshot from "./snapshot.json";
import { serve } from "./handler.mjs";

export default {
  fetch(request, env) {
    return serve(request, env.PUBLIC_LIMIT, snapshot);
  },
};
