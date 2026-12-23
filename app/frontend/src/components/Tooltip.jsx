// Shared floating tooltip used by the map and the charts.
export function Tooltip({ tip }) {
  if (!tip) return null;
  return (
    <div className="tooltip" style={{ left: tip.x, top: tip.y, transform: tip.transform }} role="status" aria-live="polite">
      <div className="tooltip__title">{tip.title}</div>
      {tip.subtitle ? <div className="tooltip__sub">{tip.subtitle}</div> : null}
      {tip.rows?.length ? (
        <ul className="tooltip__rows">
          {tip.rows.map((row) => (
            <li key={row.label}>
              {row.color ? <i style={{ background: row.color }} /> : null}
              <span>{row.label}</span>
              <b>{row.value}</b>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
