import { useEffect, useMemo, useState } from "react";
import { fetchMonthly } from "../api";
import { ArabMap } from "./Map";
import { LineChart } from "./LineChart";
import { BarChart } from "./BarChart";
import { climateLabel, countryName, int, monthToAr, millions, num, temp } from "../lib/format";

function Stat({ label, value, sub, accent }) {
  return (
    <div className="kpi">
      <span className="kpi__label">{label}</span>
      <span className="kpi__value" style={accent ? { color: accent } : undefined}>
        {value}
      </span>
      <span className="kpi__sub">{sub}</span>
    </div>
  );
}

function Fact({ label, value }) {
  return (
    <div className="fact">
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

export function Overview({ cities, geo, geoError, selectedId, onSelect }) {
  const stats = useMemo(() => {
    if (!cities.length) return null;
    const byPopulation = [...cities].sort((a, b) => b.population_geonames - a.population_geonames);
    const temps = cities.map((city) => city.annual_temp_mean_c).filter(Number.isFinite);
    const populations = cities.map((city) => city.population_geonames).filter(Number.isFinite);
    const wettest = [...cities].sort((a, b) => b.annual_precip_mm - a.annual_precip_mm)[0];
    const driest = [...cities].sort((a, b) => a.annual_precip_mm - b.annual_precip_mm)[0];
    const hottest = [...cities].sort((a, b) => b.annual_temp_mean_c - a.annual_temp_mean_c)[0];
    const coldest = [...cities].sort((a, b) => a.annual_temp_mean_c - b.annual_temp_mean_c)[0];

    return {
      byPopulation,
      largest: byPopulation[0],
      countries: new Set(cities.map((city) => city.country_code)).size,
      totalPopulation: cities.reduce((sum, city) => sum + (city.population_millions || 0), 0),
      meanTemp: temps.reduce((sum, value) => sum + value, 0) / temps.length,
      tempLo: Math.min(...temps),
      tempHi: Math.max(...temps),
      popLo: Math.min(...populations),
      popHi: Math.max(...populations),
      wettest,
      driest,
      hottest,
      coldest,
    };
  }, [cities]);

  const selected = cities.find((city) => city.geoname_id === selectedId) || null;
  const [monthly, setMonthly] = useState([]);
  const [loadingMonthly, setLoadingMonthly] = useState(false);
  const [monthlyError, setMonthlyError] = useState(null);

  useEffect(() => {
    if (!selected) {
      setMonthly([]);
      return undefined;
    }
    let live = true;
    setLoadingMonthly(true);
    setMonthlyError(null);
    fetchMonthly(selected.geoname_id)
      .then((rows) => live && setMonthly(rows))
      .catch((error) => live && setMonthlyError(error.message))
      .finally(() => live && setLoadingMonthly(false));
    return () => {
      live = false;
    };
  }, [selected]);

  if (!stats) return null;

  const tempSeries = [
    {
      id: "temp",
      label: "متوسط الحرارة",
      color: "#12657f",
      values: monthly.map((row) => row.temp_mean_c),
    },
  ];
  const rainSeries = [
    {
      id: "rain",
      label: "الأمطار",
      color: "#5b8ea8",
      values: monthly.map((row) => row.precip_total_mm),
    },
  ];

  return (
    <div className="stack">
      <section className="kpis" aria-label="مؤشرات عامة">
        <Stat
          label="المدن في التحليل"
          value={int(cities.length)}
          sub={`${int(stats.countries)} دولة عربية`}
        />
        <Stat
          label="إجمالي السكان"
          value={`${num(stats.totalPopulation, 1)} مليون`}
          sub={`أكبر مدينة: ${stats.largest.city_name} · ${num(stats.largest.population_millions, 2)} مليون`}
        />
        <Stat
          label="متوسط الحرارة السنوية"
          value={temp(stats.meanTemp)}
          sub={`من ${temp(stats.tempLo)} في ${stats.coldest.city_name} إلى ${temp(stats.tempHi)} في ${stats.hottest.city_name}`}
        />
        <Stat
          label="أعلى أمطار سنوية"
          value={`${num(stats.wettest.annual_precip_mm, 0)} مم`}
          sub={`${stats.wettest.city_name} · أقلها ${stats.driest.city_name} ${num(stats.driest.annual_precip_mm, 0)} مم`}
        />
      </section>

      <div className="overview-grid">
        <section className="card card--map">
          <header className="card__head">
            <div>
              <h2 className="card__title">خريطة المدن</h2>
              <p className="card__sub">اضغط على أي مدينة لعرض تفاصيلها · مرّر المؤشر لقراءة الأرقام</p>
            </div>
            <span className="pill">{int(cities.length)} مدينة</span>
          </header>

          {geoError ? (
            <div className="inline-error">{geoError}</div>
          ) : (
            <ArabMap
              geo={geo}
              cities={cities}
              selectedId={selectedId}
              onSelect={onSelect}
              tempLo={stats.tempLo}
              tempHi={stats.tempHi}
              popLo={stats.popLo}
              popHi={stats.popHi}
            />
          )}
        </section>

        <aside className="card card--detail">
          {selected ? (
            <>
              <header className="detail__head">
                <div>
                  <h2 className="detail__name" dir="ltr">
                    {selected.city_name}
                  </h2>
                  <p className="detail__country">
                    {countryName(selected.country_code)} · <span dir="ltr">{selected.country_code}</span>
                  </p>
                </div>
                <span className="badge" data-tone={selected.precip_class}>
                  {climateLabel(selected.precip_class)}
                </span>
              </header>

              <dl className="facts">
                <Fact label="السكان" value={millions(selected.population_millions)} />
                <Fact label="الترتيب السكاني" value={`#${int(selected.pop_rank_geonames)}`} />
                <Fact label="الحرارة السنوية" value={temp(selected.annual_temp_mean_c)} />
                <Fact label="الأمطار السنوية" value={`${num(selected.annual_precip_mm, 0)} مم`} />
                <Fact label="أيام المطر" value={`${int(selected.rainy_days_year)} يوم`} />
                <Fact label="المدى الحراري" value={temp(selected.seasonal_range_c)} />
                <Fact label="أحر شهر" value={monthToAr(selected.hottest_month)} />
                <Fact label="أكثر شهر مطرًا" value={monthToAr(selected.wettest_month)} />
                <Fact
                  label="التأسيس"
                  value={
                    selected.founding_raw ? (
                      <span className="ltr-text" dir="ltr">
                        {selected.founding_raw}
                      </span>
                    ) : (
                      "غير معروف"
                    )
                  }
                />
                <Fact
                  label="عمر المدينة"
                  value={Number.isFinite(selected.city_age_years) ? `${int(selected.city_age_years)} سنة` : "غير معروف"}
                />
              </dl>

              {monthlyError ? (
                <div className="inline-error">{monthlyError}</div>
              ) : loadingMonthly ? (
                <div className="skeleton skeleton--chart" />
              ) : (
                <div className="detail__charts">
                  <div>
                    <h3 className="mini__title">متوسط الحرارة الشهري (°)</h3>
                    <LineChart series={tempSeries} height={120} compact area showLegend={false} />
                  </div>
                  <div>
                    <h3 className="mini__title">الأمطار الشهرية (مم)</h3>
                    <BarChart series={rainSeries} height={96} compact showLegend={false} unit=" مم" />
                  </div>
                </div>
              )}
            </>
          ) : (
            <div className="empty">اختر مدينة من الخريطة.</div>
          )}
        </aside>
      </div>
    </div>
  );
}
