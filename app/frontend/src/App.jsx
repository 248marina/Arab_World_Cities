import { useCallback, useEffect, useMemo, useState } from "react";
import { fetchCities, loadGeo } from "./api";
import { Overview } from "./components/Overview";
import { Compare } from "./components/Compare";
import { CityTable } from "./components/CityTable";
import { int } from "./lib/format";

const ROUTES = [
  { id: "overview", label: "نظرة عامة" },
  { id: "compare", label: "مقارنة" },
  { id: "cities", label: "جدول المدن" },
];

function currentRoute() {
  const raw = window.location.hash.replace(/^#\/?/, "").split("?")[0];
  return ROUTES.some((route) => route.id === raw) ? raw : "overview";
}

function BrandMark() {
  return (
    <svg viewBox="0 0 32 32" width="30" height="30" aria-hidden="true">
      <rect width="32" height="32" rx="9" fill="#0f6d8c" />
      <circle cx="16" cy="16" r="9" fill="none" stroke="#ffffff" strokeOpacity=".45" strokeWidth="1.4" />
      <ellipse cx="16" cy="16" rx="4" ry="9" fill="none" stroke="#ffffff" strokeOpacity=".45" strokeWidth="1.2" />
      <path d="M7.4 16h17.2" stroke="#ffffff" strokeOpacity=".45" strokeWidth="1.2" />
      <circle cx="16" cy="16" r="4.4" fill="#f2c14e" />
    </svg>
  );
}

function Loading() {
  return (
    <div className="stack">
      <div className="kpis">
        {[0, 1, 2, 3].map((key) => (
          <div key={key} className="kpi">
            <div className="skeleton skeleton--line" />
            <div className="skeleton skeleton--value" />
            <div className="skeleton skeleton--line" />
          </div>
        ))}
      </div>
      <div className="skeleton skeleton--map" />
    </div>
  );
}

function ErrorCard({ message, onRetry }) {
  return (
    <section className="card error-card">
      <h2>تعذر تحميل البيانات</h2>
      <p>الواجهة وصلت للـ API بس البيانات مش موجودة أو حصل خطأ. التفاصيل:</p>
      <pre className="error-card__detail">{message}</pre>
      <div className="error-card__actions">
        <button type="button" className="btn btn--primary" onClick={onRetry}>
          إعادة المحاولة
        </button>
        <span className="error-card__hint">
          تأكد إن <code>uvicorn main:app</code> شغال في <code>app/backend</code> وإن <code>data/processed</code> موجود.
        </span>
      </div>
    </section>
  );
}

export function App() {
  const [route, setRoute] = useState(currentRoute);
  const [cities, setCities] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);
  const [geo, setGeo] = useState(null);
  const [geoError, setGeoError] = useState(null);
  const [selectedId, setSelectedId] = useState(null);

  useEffect(() => {
    const onHash = () => setRoute(currentRoute());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    const label = ROUTES.find((item) => item.id === route)?.label ?? "";
    document.title = `${label} · مدن العالم العربي`;
  }, [route]);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    fetchCities()
      .then((rows) => {
        setCities(rows);
        setSelectedId((previous) => {
          if (previous && rows.some((city) => city.geoname_id === previous)) return previous;
          const largest = [...rows].sort((a, b) => b.population_geonames - a.population_geonames)[0];
          return largest ? largest.geoname_id : null;
        });
      })
      .catch((failure) => setError(failure.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    loadGeo()
      .then(setGeo)
      .catch((failure) => setGeoError(failure.message));
  }, []);

  const countryCount = useMemo(
    () => (cities ? new Set(cities.map((city) => city.country_code)).size : 0),
    [cities],
  );

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar__inner">
          <a className="brand" href="#/overview">
            <BrandMark />
            <span className="brand__text">
              <strong>مدن العالم العربي</strong>
              <small>السكان والمناخ الشهري</small>
            </span>
          </a>

          <nav className="tabs" aria-label="أقسام اللوحة">
            {ROUTES.map((item) => (
              <a
                key={item.id}
                href={`#/${item.id}`}
                className={route === item.id ? "tab tab--on" : "tab"}
                aria-current={route === item.id ? "page" : undefined}
              >
                {item.label}
              </a>
            ))}
          </nav>

          <div className="topbar__meta">
            {cities ? (
              <span>
                {int(cities.length)} مدينة · {int(countryCount)} دولة
              </span>
            ) : null}
          </div>
        </div>
      </header>

      <main className="page">
        {error ? <ErrorCard message={error} onRetry={load} /> : null}

        {!error && loading && !cities ? <Loading /> : null}

        {!error && cities && route === "overview" ? (
          <Overview
            cities={cities}
            geo={geo}
            geoError={geoError}
            selectedId={selectedId}
            onSelect={(city) => setSelectedId(city.geoname_id)}
          />
        ) : null}

        {!error && cities && route === "compare" ? <Compare cities={cities} /> : null}

        {!error && cities && route === "cities" ? <CityTable cities={cities} /> : null}
      </main>

      <footer className="footer">
        <span>
          المصادر: GeoNames · Open-Meteo · Wikipedia — تُقرأ الجداول من{" "}
          <code>data/processed</code> عند كل طلب.
        </span>
        <span className="footer__note">مشروع 13 · تحليل بيانات</span>
      </footer>
    </div>
  );
}
