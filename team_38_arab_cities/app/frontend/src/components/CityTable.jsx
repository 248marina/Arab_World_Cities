import { useMemo, useState } from "react";
import { climateLabel, countryName, int, monthToAr, num, temp } from "../lib/format";

const COLUMNS = [
  {
    key: "rank",
    label: "#",
    numeric: true,
    sortKey: "rank",
    render: (city, rank) => int(rank),
  },
  {
    key: "city_name",
    label: "المدينة",
    sortKey: "city_name",
    render: (city) => (
      <span className="cell-city" dir="ltr">
        {city.city_name}
      </span>
    ),
  },
  {
    key: "country",
    label: "الدولة",
    sortKey: "country",
    render: (city) => <span className="cell-country">{countryName(city.country_code)}</span>,
  },
  {
    key: "population",
    label: "السكان (مليون)",
    numeric: true,
    sortKey: "population_geonames",
    render: (city, rank, maxPopulation) => (
      <span className="cell-pop">
        <span className="track">
          <i style={{ width: `${Math.max(4, (city.population_geonames / maxPopulation) * 100)}%` }} />
        </span>
        <b dir="ltr">{num(city.population_millions, 2)}</b>
      </span>
    ),
  },
  {
    key: "temp",
    label: "الحرارة (°)",
    numeric: true,
    sortKey: "annual_temp_mean_c",
    render: (city) => <span dir="ltr">{temp(city.annual_temp_mean_c)}</span>,
  },
  {
    key: "precip",
    label: "الأمطار (مم)",
    numeric: true,
    sortKey: "annual_precip_mm",
    render: (city) => <span dir="ltr">{num(city.annual_precip_mm, 0)}</span>,
  },
  {
    key: "class",
    label: "التصنيف المناخي",
    sortKey: "precip_class",
    render: (city) => (
      <span className="badge" data-tone={city.precip_class}>
        {climateLabel(city.precip_class)}
      </span>
    ),
  },
  {
    key: "hot",
    label: "أحر شهر",
    sortKey: "hottest_month",
    render: (city) => monthToAr(city.hottest_month),
  },
  {
    key: "founding",
    label: "التأسيس",
    sortKey: "founding_year",
    render: (city) =>
      city.founding_raw ? (
        <span className="cell-founding ltr-text" dir="ltr">
          {city.founding_raw}
        </span>
      ) : (
        <span className="cell-founding">غير معروف</span>
      ),
  },
  {
    key: "age",
    label: "العمر (سنة)",
    numeric: true,
    sortKey: "city_age_years",
    render: (city) =>
      Number.isFinite(city.city_age_years) ? <span dir="ltr">{int(city.city_age_years)}</span> : "—",
  },
];

function compare(a, b, direction) {
  const aMissing = a === null || a === undefined || (typeof a === "number" && !Number.isFinite(a));
  const bMissing = b === null || b === undefined || (typeof b === "number" && !Number.isFinite(b));
  if (aMissing && bMissing) return 0;
  if (aMissing) return 1;
  if (bMissing) return -1;
  if (typeof a === "number" && typeof b === "number") return (a - b) * direction;
  return String(a).localeCompare(String(b), "ar") * direction;
}

export function CityTable({ cities }) {
  const [sort, setSort] = useState({ key: "population_geonames", dir: "desc" });
  const [query, setQuery] = useState("");
  const [country, setCountry] = useState("all");

  const ranks = useMemo(() => {
    const map = new Map();
    [...cities]
      .sort((a, b) => b.population_geonames - a.population_geonames)
      .forEach((city, index) => map.set(city.geoname_id, index + 1));
    return map;
  }, [cities]);

  const countries = useMemo(
    () =>
      [...new Set(cities.map((city) => city.country_code))].sort((a, b) =>
        countryName(a).localeCompare(countryName(b), "ar"),
      ),
    [cities],
  );

  const maxPopulation = Math.max(...cities.map((city) => city.population_geonames), 1);

  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const list = cities.filter((city) => {
      if (country !== "all" && city.country_code !== country) return false;
      if (!needle) return true;
      return [
        city.city_name,
        city.country_name,
        city.country_code,
        countryName(city.country_code),
        climateLabel(city.precip_class),
      ]
        .filter(Boolean)
        .some((field) => String(field).toLowerCase().includes(needle));
    });

    const direction = sort.dir === "asc" ? 1 : -1;
    return [...list].sort((a, b) => {
      const valueOf = (city) => {
        if (sort.key === "rank") return ranks.get(city.geoname_id);
        if (sort.key === "country") return countryName(city.country_code);
        if (sort.key === "precip_class") return climateLabel(city.precip_class);
        return city[sort.key];
      };
      return compare(valueOf(a), valueOf(b), direction);
    });
  }, [cities, country, query, ranks, sort]);

  const toggleSort = (column) => {
    setSort((current) =>
      current.key === column.sortKey
        ? { key: column.sortKey, dir: current.dir === "asc" ? "desc" : "asc" }
        : { key: column.sortKey, dir: column.numeric ? "desc" : "asc" },
    );
  };

  return (
    <section className="card">
      <header className="card__head card__head--table">
        <div>
          <h2 className="card__title">جدول المدن</h2>
          <p className="card__sub">
            {int(rows.length)} من {int(cities.length)} مدينة · اضغط على عنوان العمود للترتيب
          </p>
        </div>

        <div className="toolbar">
          <input
            className="input input--compact"
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="ابحث باسم المدينة أو الدولة"
            aria-label="بحث في الجدول"
          />
          <select
            className="input input--compact"
            value={country}
            onChange={(event) => setCountry(event.target.value)}
            aria-label="تصفية حسب الدولة"
          >
            <option value="all">كل الدول</option>
            {countries.map((code) => (
              <option key={code} value={code}>
                {countryName(code)}
              </option>
            ))}
          </select>
          <a className="btn btn--primary" href="/api/export/cities.csv" download>
            <svg viewBox="0 0 20 20" width="15" height="15" aria-hidden="true">
              <path
                d="M10 3v9m0 0 3.5-3.5M10 12 6.5 8.5M4 15h12"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.7"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            تنزيل CSV
          </a>
        </div>
      </header>

      <div className="table-wrap">
        <table className="grid">
          <thead>
            <tr>
              {COLUMNS.map((column) => {
                const active = sort.key === column.sortKey;
                return (
                  <th
                    key={column.key}
                    scope="col"
                    className={column.numeric ? "num" : undefined}
                    aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}
                  >
                    <button type="button" className="th" onClick={() => toggleSort(column)}>
                      {column.label}
                      <i className={active ? "sort sort--on" : "sort"} aria-hidden="true">
                        {active ? (sort.dir === "asc" ? "▲" : "▼") : "↕"}
                      </i>
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {rows.map((city) => (
              <tr key={city.geoname_id}>
                {COLUMNS.map((column) => (
                  <td key={column.key} className={column.numeric ? "num" : undefined}>
                    {column.render(city, ranks.get(city.geoname_id), maxPopulation)}
                  </td>
                ))}
              </tr>
            ))}
            {!rows.length ? (
              <tr>
                <td colSpan={COLUMNS.length} className="empty">
                  مفيش مدن مطابقة للبحث.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </section>
  );
}
