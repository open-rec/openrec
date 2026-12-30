import { t } from "./i18n.js";
async function request(path, body) {
  const response = await fetch(
    path,
    body == null
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  if (!response.ok) throw new Error("HTTP " + response.status);
  return response.json();
}

export function read(path, params) {
  return request(params ? path + "?" + new URLSearchParams(params) : path);
}

export async function send(path, body) {
  const result = await request(path, body);
  if (result.ok === false) throw new Error(result.error || t("未确认操作"));
  return result;
}

// Only a transport error is retried. Keep event IDs and timestamps unchanged.
export async function feedback(path, body) {
  try {
    return await send(path, body);
  } catch (error) {
    if (!(error instanceof TypeError)) throw error;
    return send(path, body);
  }
}
