// Thin wrapper around the FastAPI endpoints.

const BASE = "/api";

export class ApiError extends Error {}

async function request(path) {
  let response;
  try {
    response = await fetch(BASE + path, { headers: { Accept: "application/json" } });
  } catch (cause) {
    throw new ApiError("تعذر الوصول للـ API. تأكد إن uvicorn شغال على بورت 8000.", { cause });
  }

  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }

  if (!response.ok) {
    const detail = body?.detail ?? body?.message ?? `HTTP ${response.status}`;
    throw new ApiError(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return body;
}

export const fetchCities = () => request("/cities");
export const fetchMonthly = (geonameId) => request(`/cities/${geonameId}/monthly`);
export const fetchClimate = (ids) => request(`/climate?ids=${ids.join(",")}`);
export const fetchHealth = () => request("/health");

let geoPromise = null;

// The country outlines ship with the app, so the map needs no tile server.
export function loadGeo() {
  if (!geoPromise) {
    geoPromise = fetch("/arab-world.geo.json")
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json();
      })
      .catch((error) => {
        geoPromise = null;
        throw new Error(`تعذر تحميل حدود الدول (arab-world.geo.json): ${error.message}`);
      });
  }
  return geoPromise;
}
