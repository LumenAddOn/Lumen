// Any other /api/* path: a JSON 404 instead of the site's HTML.

import { error } from "../_lib/http.js";

export function onRequest() {
  return error(404, "Not found.");
}
