/** Asks the server of Cubby something. Gives its answer, or throws an Error with a text for the page.
    `body` is sent as JSON, `file` as it is. */
export async function api(method, url, body, file, signal) {
  // keepalive: a changed setting still arrives when the page closes right after it.
  const request = { method, cache: "no-store", headers: {}, keepalive: method === "PATCH", signal };
  if (file !== undefined) request.body = file;
  else if (body !== undefined) {
    request.body = JSON.stringify(body);
    request.headers["Content-Type"] = "application/json";
  }
  const response = await fetch(url, request);
  if (response.status === 401) {
    location.href = "/login" + location.hash;
    throw new Error("Signed out");
  }
  let answer;
  try {
    answer = await response.json();
  } catch {
    answer = { ok: response.ok };
  }
  if (!response.ok || answer.ok === false) throw new Error(answer.error || `HTTP ${response.status}`);
  return answer;
}

export const wait = (ms) => new Promise((done) => setTimeout(done, ms));
