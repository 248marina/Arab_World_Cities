import { useMemo, useState } from "react";
import { useSize } from "../lib/useSize";
import { TEMP_GRADIENT, clamp, radiusScale, tempColor } from "../lib/scales";
import { countryName, millions, num, temp } from "../lib/format";
import { Tooltip } from "./Tooltip";

const RAD = Math.PI / 180;
const mercatorY = (latitude) => Math.log(Math.tan(Math.PI / 4 + (clamp(latitude, -84, 84) * RAD) / 2));

function ringsOf(geometry) {
  return geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
}

function buildLayout(geo, width, height, padding) {
  if (!geo || width < 80 || height < 80) return null;

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;

  for (const feature of geo.features) {
    for (const polygon of ringsOf(feature.geometry)) {
      for (const [longitude, latitude] of polygon[0]) {
        const x = longitude * RAD;
        const y = mercatorY(latitude);
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }

  const spanX = maxX - minX || 1;
  const spanY = maxY - minY || 1;
  const scale = Math.min((width - padding * 2) / spanX, (height - padding * 2) / spanY);
  const offsetX = (width - spanX * scale) / 2;
  const offsetY = (height - spanY * scale) / 2;

  const project = (longitude, latitude) => [
    offsetX + (longitude * RAD - minX) * scale,
    offsetY + (maxY - mercatorY(latitude)) * scale,
  ];

  const paths = geo.features.map((feature) => {
    let d = "";
    for (const polygon of ringsOf(feature.geometry)) {
      for (const ring of polygon) {
        ring.forEach(([longitude, latitude], index) => {
          const [x, y] = project(longitude, latitude);
          d += `${index === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
          if (index < ring.length - 1) d += " ";
        });
        d += "Z";
      }
    }
    return { code: feature.properties.code, name: feature.properties.name, d };
  });

  const graticule = { vertical: [], horizontal: [] };
  for (let longitude = -20; longitude <= 60; longitude += 10) {
    graticule.vertical.push(project(longitude, 0)[0]);
  }
  for (let latitude = -10; latitude <= 40; latitude += 10) {
    graticule.horizontal.push(project(0, latitude)[1]);
  }

  return { paths, project, graticule };
}

export function ArabMap({ geo, cities, selectedId, onSelect, tempLo, tempHi, popLo, popHi, height }) {
  const [ref, size] = useSize();

  // Keep the frame close to the map's own aspect so the land fills the card.
  const mapHeight = height ?? clamp(Math.round((size.width || 760) * 0.68), 320, 620);
  const [pointer, setPointer] = useState({ x: 0, y: 0 });
  const [hoverCity, setHoverCity] = useState(null);
  const [hoverCountry, setHoverCountry] = useState(null);

  const layout = useMemo(
    () => buildLayout(geo, size.width, mapHeight, 8),
    [geo, size.width, mapHeight],
  );

  const ordered = useMemo(
    () => [...cities].sort((a, b) => (a.population_geonames || 0) - (b.population_geonames || 0)),
    [cities],
  );

  const selected = cities.find((city) => city.geoname_id === selectedId) || null;

  // Legend circles are picked from the population range of the data itself.
  const sizeTicks = useMemo(() => {
    const lo = popLo / 1e6;
    const hi = popHi / 1e6;
    return [hi, (hi + lo) / 2, lo];
  }, [popLo, popHi]);

  const track = (event) => {
    const rect = event.currentTarget.getBoundingClientRect();
    setPointer({ x: event.clientX - rect.left, y: event.clientY - rect.top });
  };

  let tip = null;
  if (hoverCity) {
    const [x, y] = layout ? layout.project(hoverCity.longitude, hoverCity.latitude) : [0, 0];
    // Flip the tooltip below the dot when there is no room above it.
    const below = y < 122;
    tip = {
      x: clamp(x, 96, Math.max(96, size.width - 96)),
      y: below ? y + 16 : y - 12,
      transform: below ? "translate(-50%, 0)" : "translate(-50%, -100%)",
      title: hoverCity.city_name,
      subtitle: countryName(hoverCity.country_code),
      rows: [
        { label: "السكان", value: millions(hoverCity.population_millions) },
        { label: "الحرارة السنوية", value: temp(hoverCity.annual_temp_mean_c) },
        { label: "الأمطار", value: `${num(hoverCity.annual_precip_mm, 0)} مم` },
      ],
    };
  } else if (hoverCountry) {
    tip = {
      x: clamp(pointer.x, 70, Math.max(70, size.width - 70)),
      y: Math.max(48, pointer.y - 10),
      transform: "translate(-50%, -100%)",
      title: countryName(hoverCountry),
      rows: [],
    };
  }

  const selectedPoint = selected && layout ? layout.project(selected.longitude, selected.latitude) : null;

  return (
    <div className="map" ref={ref}>
      <svg
        width={size.width || 600}
        height={mapHeight}
        className="map__svg"
        direction="ltr"
        onMouseMove={track}
        onMouseLeave={() => {
          setHoverCity(null);
          setHoverCountry(null);
        }}
      >
        <defs>
          <linearGradient id="sea" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#eaf4f9" />
            <stop offset="100%" stopColor="#dbebf3" />
          </linearGradient>
          <filter id="dotShadow" x="-50%" y="-50%" width="200%" height="200%">
            <feDropShadow dx="0" dy="1.2" stdDeviation="1.2" floodColor="#0b2233" floodOpacity="0.28" />
          </filter>
          <filter id="landShadow" x="-5%" y="-5%" width="110%" height="110%">
            <feDropShadow dx="0" dy="1.5" stdDeviation="2.4" floodColor="#0b2233" floodOpacity="0.16" />
          </filter>
        </defs>

        <rect width={size.width || 600} height={mapHeight} fill="url(#sea)" />

        {layout ? (
          <>
            <g className="map__graticule">
              {layout.graticule.vertical.map((x) => (
                <line key={`v${x}`} x1={x} x2={x} y1={0} y2={mapHeight} />
              ))}
              {layout.graticule.horizontal.map((y) => (
                <line key={`h${y}`} x1={0} x2={size.width} y1={y} y2={y} />
              ))}
            </g>

            <g className="map__countries" filter="url(#landShadow)">
              {layout.paths.map((country) => (
                <path
                  key={country.code}
                  d={country.d}
                  className={hoverCountry === country.code ? "country country--hover" : "country"}
                  onMouseEnter={() => setHoverCountry(country.code)}
                  onMouseLeave={() => setHoverCountry((current) => (current === country.code ? null : current))}
                />
              ))}
            </g>

            <g className="map__cities">
              {ordered.map((city) => {
                const [x, y] = layout.project(city.longitude, city.latitude);
                const radius = radiusScale(
                  city.population_geonames,
                  popLo,
                  popHi,
                  4.2,
                  Math.min(14, size.width / 46),
                );
                const isSelected = city.geoname_id === selectedId;
                return (
                  <g
                    key={city.geoname_id}
                    className="city"
                    tabIndex={0}
                    role="button"
                    aria-label={`${city.city_name}, ${countryName(city.country_code)}`}
                    onMouseEnter={() => setHoverCity(city)}
                    onMouseLeave={() => setHoverCity((current) => (current === city ? null : current))}
                    onFocus={() => setHoverCity(city)}
                    onBlur={() => setHoverCity(null)}
                    onClick={() => onSelect(city)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        onSelect(city);
                      }
                    }}
                  >
                    <circle cx={x} cy={y} r={Math.max(radius + 6, 12)} fill="transparent" />
                    {isSelected ? (
                      <circle cx={x} cy={y} r={radius + 5.5} className="city__ring" />
                    ) : null}
                    <circle
                      cx={x}
                      cy={y}
                      r={radius}
                      fill={tempColor(city.annual_temp_mean_c, tempLo, tempHi)}
                      className="city__dot"
                      filter="url(#dotShadow)"
                    />
                  </g>
                );
              })}
            </g>

            {selectedPoint ? (
              <text
                x={selectedPoint[0] + 12}
                y={selectedPoint[1] - 10}
                className="map__label"
                direction="ltr"
                textAnchor="start"
              >
                {selected.city_name}
              </text>
            ) : null}
          </>
        ) : null}
      </svg>

      <div className="map__legend">
        <div className="map__scale">
          <span className="map__scale-label">الحرارة السنوية</span>
          <span className="map__scale-value" dir="ltr">
            {temp(tempLo, 1)}
          </span>
          <i style={{ background: TEMP_GRADIENT }} />
          <span className="map__scale-value" dir="ltr">
            {temp(tempHi, 1)}
          </span>
        </div>
        <div className="map__sizes">
          <span className="map__scale-label">حجم الدايرة = السكان</span>
          {sizeTicks.map((millionsValue) => {
            const diameter = radiusScale(millionsValue * 1e6, popLo, popHi, 4.2, Math.min(14, size.width / 46)) * 2;
            return (
              <span key={millionsValue} className="map__size">
                <i style={{ width: diameter, height: diameter }} />
                <b dir="ltr">{num(millionsValue, millionsValue % 1 === 0 ? 0 : 1)}M</b>
              </span>
            );
          })}
        </div>
      </div>

      <Tooltip tip={tip} />
    </div>
  );
}
