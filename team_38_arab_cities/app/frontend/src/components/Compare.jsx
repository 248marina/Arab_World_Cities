import { useEffect, useMemo, useRef, useState } from "react";
import { fetchClimate } from "../api";
import { BarChart } from "./BarChart";
import { LineChart } from "./LineChart";
import { SERIES_COLORS } from "../lib/scales";
import { climateLabel, countryName, int, monthToAr, num, temp } from "../lib/format";

const MAX_CITIES = 4;

const METRICS = [
  {
    id: "temp",
    label: "متوسط الحرارة السنوية",
    get: (row) => row.city.annual_temp_mean_c,
    format: (value) => temp(value),
  },
  {
    id: "precip",
    label: "إجمالي الأمطار السنوية",
    get: (row) => row.city.annual_precip_mm,
    format: (value) => `${num(value, 0)} مم`,
  },
  {
    id: "range",
    label: "المدى الحراري السنوي",
    get: (row) => row.city.seasonal_range_c,
    format: (value) => temp(value),
  },
  {
    id: "rainy",
    label: "أيام المطر في السنة",
    get: (row) => row.city.rainy_days_year,
    format: (value) => `${int(value)} يوم`,
  },
  {
    id: "hot",
    label: "أعلى متوسط شهري",
    get: (row) => row.maxMonthTemp,
    format: (value) => temp(value),
  },
  {
    id: "cold",
    label: "أدنى متوسط شهري",
    get: (row) => row.minMonthTemp,
    format: (value) => temp(value),
  },
  {
    id: "pop",
    label: "عدد السكان",
    get: (row) => row.city.population_millions,
    format: (value) => `${num(value, 2)} مليون`,
  },
  {
    id: "age",
    label: "عمر المدينة",
    get: (row) => row.city.city_age_years,
    format: (value) => (Number.isFinite(value) ? `${int(value)} سنة` : "غير معروف"),
  },
  {
    id: "hotMonth",
    label: "أحر شهر",
    get: (row) => row.city.hottest_month,
    format: (value) => monthToAr(value),
    text: true,
  },
  {
    id: "wetMonth",
    label: "أكثر شهر مطرًا",
    get: (row) => row.city.wettest_month,
    format: (value) => monthToAr(value),
    text: true,
  },
  {
    id: "class",
    label: "التصنيف المناخي",
    get: (row) => row.city.precip_class,
    format: (value) => climateLabel(value),
    text: true,
  },
];

export function Compare({ cities }) {
  const [selected, setSelected] = useState([]);
  const [query, setQuery] = useState("");
  const [climate, setClimate] = useState({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState("");
  const initialized = useRef(false);

  // Start with the three largest cities so the page is useful straight away.
  useEffect(() => {
    if (initialized.current || !cities.length) return;
    initialized.current = true;
    const top = [...cities]
      .sort((a, b) => b.population_geonames - a.population_geonames)
      .slice(0, 3)
      .map((city) => city.geoname_id);
    setSelected(top);
  }, [cities]);

  const idsKey = selected.join(",");

  useEffect(() => {
    if (!selected.length) return undefined;
    const missing = selected.filter((id) => !climate[id]);
    if (!missing.length) return undefined;

    let live = true;
    setLoading(true);
    setError(null);
    fetchClimate(missing)
      .then((payload) => {
        if (!live) return;
        setClimate((previous) => {
          const next = { ...previous };
          for (const [key, rows] of Object.entries(payload.cities)) next[Number(key)] = rows;
          return next;
        });
      })
      .catch((failure) => live && setError(failure.message))
      .finally(() => live && setLoading(false));

    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [idsKey]);

  const toggle = (id) => {
    if (selected.includes(id)) {
      setSelected(selected.filter((value) => value !== id));
      setNotice("");
      return;
    }
    if (selected.length >= MAX_CITIES) {
      setNotice(`الحد الأقصى ${MAX_CITIES} مدن. شيل واحدة الأول.`);
      return;
    }
    setSelected([...selected, id]);
    setNotice("");
  };

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const ordered = [...cities].sort((a, b) => b.population_geonames - a.population_geonames);
    if (!needle) return ordered;
    return ordered.filter((city) =>
      [city.city_name, city.country_name, city.country_code, countryName(city.country_code)]
        .filter(Boolean)
        .some((field) => field.toLowerCase().includes(needle)),
    );
  }, [cities, query]);

  const chosen = selected
    .map((id) => cities.find((city) => city.geoname_id === id))
    .filter(Boolean)
    .map((city, index) => ({ city, color: SERIES_COLORS[index % SERIES_COLORS.length] }));

  const ready = chosen.filter((item) => climate[item.city.geoname_id]?.length);
  const tempSeries = ready.map((item) => ({
    id: String(item.city.geoname_id),
    label: item.city.city_name,
    color: item.color,
    values: climate[item.city.geoname_id].map((row) => row.temp_mean_c),
  }));
  const rainSeries = ready.map((item) => ({
    id: String(item.city.geoname_id),
    label: item.city.city_name,
    color: item.color,
    values: climate[item.city.geoname_id].map((row) => row.precip_total_mm),
  }));

  const rows = chosen.map((item) => {
    const months = climate[item.city.geoname_id] || [];
    const temps = months.map((row) => row.temp_mean_c).filter(Number.isFinite);
    return {
      ...item,
      maxMonthTemp: temps.length ? Math.max(...temps) : null,
      minMonthTemp: temps.length ? Math.min(...temps) : null,
    };
  });

  return (
    <div className="compare">
      <aside className="card picker">
        <header className="card__head">
          <div>
            <h2 className="card__title">اختيار المدن</h2>
            <p className="card__sub">من مدينتين إلى أربع</p>
          </div>
          <span className="pill">
            {selected.length} / {MAX_CITIES}
          </span>
        </header>

        <input
          className="input"
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="ابحث باسم المدينة أو الدولة"
          aria-label="بحث في المدن"
        />

        {notice ? <p className="notice">{notice}</p> : null}

        <ul className="picker__list">
          {filtered.map((city) => {
            const active = selected.includes(city.geoname_id);
            const color = active ? SERIES_COLORS[selected.indexOf(city.geoname_id) % SERIES_COLORS.length] : null;
            return (
              <li key={city.geoname_id}>
                <button
                  type="button"
                  className={active ? "picker__row picker__row--on" : "picker__row"}
                  onClick={() => toggle(city.geoname_id)}
                  aria-pressed={active}
                >
                  <span className="picker__check" style={color ? { borderColor: color, background: color } : undefined}>
                    {active ? "✓" : ""}
                  </span>
                  <span className="picker__name" dir="ltr">
                    {city.city_name}
                  </span>
                  <span className="picker__country">{countryName(city.country_code)}</span>
                  <span className="picker__pop" dir="ltr">
                    {num(city.population_millions, 2)}M
                  </span>
                </button>
              </li>
            );
          })}
          {!filtered.length ? <li className="empty">مفيش نتائج مطابقة.</li> : null}
        </ul>

        {selected.length ? (
          <button type="button" className="btn btn--ghost" onClick={() => setSelected([])}>
            مسح الاختيار
          </button>
        ) : null}
      </aside>

      <div className="compare__main">
        {error ? <div className="inline-error">{error}</div> : null}

        {!chosen.length ? (
          <div className="card empty-card">
            <p className="empty">اختَر مدينتين على الأقل من القائمة لبدء المقارنة.</p>
          </div>
        ) : (
          <>
            <div className="charts">
              <section className="card">
                <header className="card__head">
                  <div>
                    <h2 className="card__title">الحرارة الشهرية</h2>
                    <p className="card__sub">متوسط حرارة الشهر بالدرجات المئوية</p>
                  </div>
                </header>
                {loading && !ready.length ? (
                  <div className="skeleton skeleton--chart" />
                ) : (
                  <LineChart series={tempSeries} height={300} unit="°" digits={1} />
                )}
              </section>

              <section className="card">
                <header className="card__head">
                  <div>
                    <h2 className="card__title">الأمطار الشهرية</h2>
                    <p className="card__sub">مجموع الأمطار في الشهر بالمليمتر</p>
                  </div>
                </header>
                {loading && !ready.length ? (
                  <div className="skeleton skeleton--chart" />
                ) : (
                  <BarChart series={rainSeries} height={300} unit=" مم" digits={0} />
                )}
              </section>
            </div>

            <section className="card">
              <header className="card__head">
                <div>
                  <h2 className="card__title">الفروق بين المدن</h2>
                  <p className="card__sub">
                    {chosen.length < 2
                      ? "اختَر مدينة تانية لعرض الفروق"
                      : "أعلى قيمة في كل صف محددة بلون دافئ، وأقل قيمة بلون بارد"}
                  </p>
                </div>
              </header>

              <div className="table-wrap">
                <table className="diff">
                  <thead>
                    <tr>
                      <th scope="col" className="diff__metric">
                        المؤشر
                      </th>
                      {chosen.map((item) => (
                        <th key={item.city.geoname_id} scope="col">
                          <span className="diff__city" dir="ltr">
                            {item.city.city_name}
                          </span>
                          <i className="diff__swatch" style={{ background: item.color }} />
                        </th>
                      ))}
                      <th scope="col">المدى</th>
                    </tr>
                  </thead>
                  <tbody>
                    {METRICS.map((metric) => {
                      const values = rows.map((row) => metric.get(row));
                      const numbers = values.filter((value) => Number.isFinite(value));
                      const max = numbers.length ? Math.max(...numbers) : null;
                      const min = numbers.length ? Math.min(...numbers) : null;
                      const spread = max !== null && max !== min ? max - min : null;

                      return (
                        <tr key={metric.id}>
                          <th scope="row" className="diff__metric">
                            {metric.label}
                          </th>
                          {values.map((value, index) => {
                            const isMax = !metric.text && Number.isFinite(value) && max !== min && value === max;
                            const isMin = !metric.text && Number.isFinite(value) && max !== min && value === min;
                            return (
                              <td
                                key={chosen[index].city.geoname_id}
                                className={isMax ? "diff__cell diff__cell--max" : isMin ? "diff__cell diff__cell--min" : "diff__cell"}
                              >
                                {metric.format(value)}
                              </td>
                            );
                          })}
                          <td className="diff__range">
                            {metric.text || spread === null ? "—" : metric.format(spread)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}
      </div>
    </div>
  );
}
