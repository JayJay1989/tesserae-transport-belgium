// public_transport_times, Spectra list archetype for Belgian NMBS/SNCB
// liveboards via iRail. Each upcoming train is a row with a train icon,
// a service chip, the destination, and the minutes-until-departure with
// a countdown ring on the next (closest) departure.

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

const ROUTE_TYPE_PH = {
  0: "ph-train",
};

function modeIcon(rt) {
  return ROUTE_TYPE_PH[Number(rt)] || "ph-bus";
}

// Hash a service name to one of six categorical accents so different
// train services pick distinct chip colours stably across renders.
function routeAccent(routeName) {
  const s = String(routeName || "").toLowerCase();
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0;
  const accents = ["var(--accent-1)", "var(--accent-2)", "var(--accent-3)", "var(--accent-4)", "var(--accent-5)", "var(--accent-6)"];
  return accents[Math.abs(h) % accents.length];
}

function minsUntil(iso) {
  if (typeof iso !== "string" || !iso) return null;
  const t = new Date(iso).getTime();
  if (!Number.isFinite(t)) return null;
  return Math.round((t - Date.now()) / 60000);
}

function fmtMins(m, labels) {
  if (m == null) return "-";
  if (m <= 0) return labels.now;
  if (m === 1) return "1m";
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  const r = m % 60;
  return r ? `${h}h${r}m` : `${h}h`;
}

const I18N = {
  en: { now: "NOW", departures: "Departures", arrivals: "Arrivals", noUpcoming: "No upcoming {board}." },
  nl: { now: "NU", departures: "Vertrekken", arrivals: "Aankomsten", noUpcoming: "Geen komende {board}." },
  fr: { now: "MAINT.", departures: "Departs", arrivals: "Arrivees", noUpcoming: "Aucun {board} a venir." },
  de: { now: "JETZT", departures: "Abfahrten", arrivals: "Ankunfte", noUpcoming: "Keine kommenden {board}." },
};

function labelsFor(lang) {
  return I18N[String(lang || "en").toLowerCase()] || I18N.en;
}

// Countdown ring for the next departure. Renders a circle whose
// stroke-dasharray shrinks as the time-until approaches 0. Caps the
// "full" position at 30 minutes so a departure 90 minutes out doesn't
// look identical to one 15 minutes out, both still register as
// "soon enough" on the ring.
function countdownRingSvg({ mins, color }) {
  if (!Number.isFinite(mins) || mins < 0) return "";
  const RING_CAP = 30;
  const fraction = Math.max(0, Math.min(1, 1 - mins / RING_CAP));
  const r = 12;
  const circ = 2 * Math.PI * r;
  const filled = circ * fraction;
  return `
    <svg viewBox="-15 -15 30 30" aria-hidden="true"
         style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none">
      <g transform="rotate(-90)">
        <circle r="${r}" fill="none" stroke="color-mix(in oklab, var(--text-primary) 12%, transparent)" stroke-width="2"/>
        <circle r="${r}" fill="none" stroke="${color}" stroke-width="2.4"
                stroke-dasharray="${filled.toFixed(2)} ${circ.toFixed(2)}"
                stroke-linecap="round"/>
      </g>
    </svg>`;
}

export default function render(shadow, ctx) {
  const data = ctx?.data ?? {};
  const css = `<link rel="stylesheet" href="/static/style/spectra-widgets.css">`;

  if (data.error) {
    shadow.innerHTML = `
      ${css}
      <div class="w" data-widget="public_transport_times">
        <div class="w-title"><i class="ph-bold ph-warning-circle"></i><h3>Transit</h3></div>
        <div class="w-body"><p class="u-muted">${escapeHtml(data.error)}</p></div>
      </div>`;
    return;
  }

  const departures = Array.isArray(data.departures) ? data.departures : [];
  const stopName = data.stop_name || "Stop";
  const routeType = data.route_type;
  const labels = labelsFor(data.lang);
  const boardKey = data.arrdep === "arrival" ? "arrivals" : "departures";
  const boardLabel = labels[boardKey];

  if (departures.length === 0) {
    shadow.innerHTML = `
      ${css}
      <div class="w" data-widget="public_transport_times">
        <div class="w-title"><i class="ph-bold ${modeIcon(routeType)}" style="color:var(--accent-4)"></i><h3>${escapeHtml(stopName)}</h3></div>
        <div class="w-body"><p class="u-muted">${escapeHtml(labels.noUpcoming.replace("{board}", boardLabel.toLowerCase()))}</p></div>
      </div>`;
    return;
  }

  const rows = departures.map((d, i) => {
    const iso = d.estimated || d.scheduled;
    const mins = minsUntil(iso);
    const atPlatform = d.at_platform || mins === 0;
    const isNext = i === 0;
    const routeName = d.route_number || d.route_name || "-";
    const chipColor = d.route_color || routeAccent(routeName);
    const isHex = typeof chipColor === "string" && chipColor.startsWith("#");
    const delayMins = Math.round(Number(d.delay_seconds || 0) / 60);
    const status = d.canceled ? "Cancelled" : delayMins > 0 ? `+${delayMins}m` : "";
    const platformChanged = d.platform && d.platform_normal === false;

    const ring = isNext ? countdownRingSvg({ mins, color: atPlatform ? "var(--accent-3)" : "var(--accent-4)" }) : "";
    const minsAccent = d.canceled ? "var(--accent-2)" : atPlatform ? "var(--accent-3)" : isNext ? "var(--accent-4)" : "var(--text-secondary)";

    return `
      <div class="pt-row ${i % 2 ? "is-zebra" : ""}${isNext ? " is-next" : ""}${d.canceled ? " is-canceled" : ""}">
        <div class="list-lead pt-row-lead">
          <span class="pt-mode-wrap">
            <i class="ph-bold ${modeIcon(routeType)}"></i>
            ${ring}
          </span>
          <span class="pt-route-chip" style="background:${chipColor};${isHex ? "color:#fff" : ""}">${escapeHtml(routeName)}</span>
          ${d.direction_name ? `<span class="pt-direction">${escapeHtml(d.direction_name)}</span>` : ""}
          ${status ? `<span class="pt-status">${escapeHtml(status)}</span>` : ""}
        </div>
        <span class="pt-mins" style="color:${minsAccent}">
          ${escapeHtml(fmtMins(mins, labels))}
          ${d.platform ? `<small class="pt-platform ${platformChanged ? "is-changed" : ""}">P${escapeHtml(d.platform)}</small>` : ""}
        </span>
      </div>`;
  }).join("");

  const layout = `
    .pt-row {
      display: grid;
      grid-template-columns: minmax(0, 1fr) 7.4em;
      align-items: center;
      gap: var(--space-2);
      padding: var(--space-2) var(--space-3);
      border-radius: var(--radius-1);
      min-width: 0;
    }
    .pt-row.is-zebra {
      background: color-mix(in oklab, var(--text-primary) 3%, transparent);
    }
    .pt-row.is-next {
      background: color-mix(in oklab, var(--accent-4) 6%, transparent);
    }
    .pt-row.is-canceled {
      opacity: .72;
    }
    .pt-row-lead {
      display: grid;
      grid-template-columns: 2em 5.4em minmax(0, 1fr) auto;
      align-items: center;
      flex: 1 1 auto;
      min-width: 0;
      gap: var(--space-2);
    }
    .pt-mode-wrap {
      position: relative;
      width: 1.6em;
      height: 1.6em;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      color: var(--accent-4);
      flex: 0 0 auto;
    }
    .pt-mode-wrap i { font-size: 1.05em; }
    .pt-row.is-next .pt-mode-wrap { color: var(--accent-4); }
    .pt-route-chip {
      display: inline-flex;
      align-items: center;
      padding: 1px var(--space-1);
      border-radius: 4px;
      color: var(--surface);
      font-weight: var(--fw-black);
      font-size: var(--fs-caption);
      letter-spacing: var(--ls-label);
      font-variant-numeric: tabular-nums;
      flex: 0 0 auto;
      width: 5.4em;
      justify-content: center;
      white-space: nowrap;
    }
    .pt-direction {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      min-width: 0;
      flex: 1 1 auto;
      font-weight: var(--fw-semi);
      color: var(--text-secondary);
    }
    .pt-status {
      flex: 0 0 auto;
      font-size: var(--fs-caption);
      color: var(--accent-2);
      font-weight: var(--fw-black);
      text-transform: uppercase;
      font-variant-numeric: tabular-nums;
    }
    .pt-mins {
      display: grid;
      grid-template-columns: 4.3em 2.4em;
      align-items: baseline;
      justify-content: end;
      text-align: right;
      font-weight: var(--fw-black);
      font-variant-numeric: tabular-nums;
      letter-spacing: var(--ls-label);
      text-transform: uppercase;
      flex: 0 0 auto;
      white-space: nowrap;
    }
    .pt-platform {
      font-size: .7em;
      color: var(--text-muted);
      font-weight: var(--fw-semi);
      margin-left: 0;
      text-align: right;
    }
    .pt-platform.is-changed {
      color: var(--accent-2);
    }
  `;

  shadow.innerHTML = `
    ${css}
    <style>${layout}</style>
    <div class="w" data-widget="public_transport_times">
      <div class="w-title">
        <i class="ph-bold ${modeIcon(routeType)}" style="color:var(--accent-4)"></i>
        <h3>${escapeHtml(stopName)}</h3>
        <span class="w-title-meta">${escapeHtml(boardLabel)} · ${departures.length}</span>
      </div>
      <div class="w-body list-body">${rows}</div>
    </div>`;
}
