const percent = (value) =>
  Number.isFinite(value)
    ? `${(value * 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}%`
    : "Unavailable";

function element(tag, content, className) {
  const result = document.createElement(tag);
  if (content !== undefined) result.textContent = content;
  if (className) result.className = className;
  return result;
}

function historyTable(data, rows) {
  const table = element("table");
  table.append(
    element("caption", "Accessible forecast data · share of eligible postings"),
  );
  const header = table.createTHead().insertRow();
  for (const title of [
    "Calendar month",
    "Observed share",
    "Forecast share",
    "End-horizon interval",
  ]) {
    const th = element("th", title);
    th.scope = "col";
    header.append(th);
  }
  const body = table.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    const date = element("th", row.month);
    date.scope = "row";
    tr.append(
      date,
      element("td", percent(row.observed)),
      element("td", percent(row.predicted)),
      element(
        "td",
        row.month === data.forecast.at(-1)?.month && data.end_horizon_interval
          ? data.end_horizon_interval.map(percent).join(" to ")
          : "—",
      ),
    );
  }
  const scroll = element("div", undefined, "table-scroll");
  scroll.tabIndex = 0;
  scroll.setAttribute("role", "region");
  scroll.setAttribute("aria-label", "Forecast data table");
  scroll.append(table);
  return scroll;
}

function paint(canvas, rows, interval) {
  const width = canvas.clientWidth;
  if (!width) return;
  const height = canvas.clientHeight;
  const scale = window.devicePixelRatio || 1;
  canvas.width = width * scale;
  canvas.height = height * scale;
  const context = canvas.getContext("2d");
  if (!context) return;
  context.scale(scale, scale);
  const style = getComputedStyle(document.documentElement);
  const left = 46,
    right = width - 12,
    top = 13,
    bottom = height - 49;
  const ymax = Math.min(
    1,
    Math.max(
      0.05,
      ...rows.flatMap((r) => [r.observed ?? 0, r.predicted ?? 0]),
      interval?.[1] ?? 0,
    ) * 1.04,
  );
  const point = (index, value) => [
    left + ((right - left) * index) / Math.max(1, rows.length - 1),
    bottom - ((bottom - top) * value) / ymax,
  ];
  context.font = "12px system-ui";
  for (let tick = 0; tick <= 4; tick++) {
    const val = (ymax * tick) / 4;
    const y = point(0, val)[1];
    context.strokeStyle = style.getPropertyValue("--border");
    context.beginPath();
    context.moveTo(left, y);
    context.lineTo(right, y);
    context.stroke();
    context.fillStyle = style.getPropertyValue("--muted");
    context.fillText(percent(val), 2, y + 4);
  }
  context.textAlign = "center";
  for (const index of new Set([
    0,
    Math.floor((rows.length - 1) / 2),
    rows.length - 1,
  ])) {
    const x = point(index, 0)[0];
    context.fillText(
      rows[index].month.slice(0, 7),
      Math.min(width - 23, x),
      bottom + 21,
    );
  }
  context.fillText("Calendar month", width / 2, height - 5);
  for (const [key, color] of [
    ["observed", "--navy"],
    ["predicted", "--accent"],
  ]) {
    context.strokeStyle = style.getPropertyValue(color);
    context.fillStyle = context.strokeStyle;
    context.lineWidth = 2;
    context.setLineDash(key === "predicted" ? [5, 4] : []);
    context.beginPath();
    let started = false;
    rows.forEach((row, i) => {
      if (Number.isFinite(row[key])) {
        const pos = point(i, row[key]);
        if (started) context.lineTo(...pos);
        else {
          context.moveTo(...pos);
          started = true;
        }
      } else started = false;
    });
    context.stroke();
    context.setLineDash([]);
    rows.forEach((row, index) => {
      if (
        Number.isFinite(row[key]) &&
        (rows.length < 32 || index === rows.length - 1)
      ) {
        context.beginPath();
        context.arc(...point(index, row[key]), 2.3, 0, Math.PI * 2);
        context.fill();
      }
    });
  }
  if (interval) {
    const [x, lower] = point(rows.length - 1, interval[0]);
    const [, upper] = point(rows.length - 1, interval[1]);
    context.beginPath();
    context.moveTo(x, upper);
    context.lineTo(x, lower);
    for (const y of [upper, lower]) {
      context.moveTo(x - 4, y);
      context.lineTo(x + 4, y);
    }
    context.stroke();
  }
  return { left, right };
}

export function forecastPanel(data, skill, query) {
  const months = new Map();
  for (const [kind, values] of [
    ["observed", data.history],
    ["predicted", data.forecast],
  ]) {
    for (const row of values || []) {
      if (row.month)
        months.set(row.month, {
          ...months.get(row.month),
          month: row.month,
          [kind]: row.share,
        });
    }
  }
  const rows = [...months.values()].sort((a, b) =>
    a.month.localeCompare(b.month),
  );
  const figure = element("section", undefined, "result-block");
  figure.append(element("h3", `Skill demand · ${skill}`, "chart-title"));
  if (!rows.length) return figure;
  const latest = rows.filter((row) => Number.isFinite(row.observed)).at(-1);
  const final = rows.filter((row) => Number.isFinite(row.predicted)).at(-1);
  const caption = [
    latest
      ? `Latest observation: ${percent(latest.observed)} in ${latest.month}.`
      : "",
    final
      ? `Estimated end-horizon share: ${percent(final.predicted)} in ${final.month}.`
      : "",
    data.end_horizon_interval
      ? `End-horizon interval: ${data.end_horizon_interval.map(percent).join(" to ")}.`
      : "",
  ]
    .filter(Boolean)
    .join(" ");
  figure.append(element("p", caption));
  const canvas = element("canvas");
  canvas.setAttribute("aria-hidden", "true");
  const key = element(
    "p",
    "Solid navy: observed share · Dashed ochre: forecast share · End marker: uncertainty interval when available",
    "meta",
  );
  const tooltip = element(
    "p",
    "Point details are also available in the data table.",
    "meta",
  );
  figure.append(key, canvas, tooltip);
  const refresh = () => paint(canvas, rows, data.end_horizon_interval);
  const observer = new ResizeObserver(refresh);
  observer.observe(canvas);
  const theme = document.querySelector("#contrast");
  theme?.addEventListener("click", refresh, {
    signal: AbortSignal.timeout(600000),
  });
  canvas.addEventListener("pointermove", (event) => {
    const index = Math.max(
      0,
      Math.min(
        rows.length - 1,
        Math.round(
          ((event.offsetX - 46) / Math.max(1, canvas.clientWidth - 58)) *
            (rows.length - 1),
        ),
      ),
    );
    const selected = rows[index];
    tooltip.textContent = `${selected.month} · Observed ${percent(selected.observed)} · Forecast ${percent(selected.predicted)}`;
  });
  const details = element("details");
  details.append(
    element("summary", "View forecast data table"),
    historyTable(
      {
        forecast: data.forecast || [],
        end_horizon_interval: data.end_horizon_interval,
      },
      rows,
    ),
  );
  figure.append(
    element(
      "p",
      `Units: share of eligible postings. ${rows[0].month} to ${rows.at(-1).month}. Region ${query.geography}. ${query.horizon}-month horizon. Source ${data.source_version || "unavailable"}. Model ${data.model || "unavailable"}${data.model_version ? ` (${data.model_version})` : ""}. Cutoff ${data.information_cutoff || "unavailable"}.`,
      "meta",
    ),
    details,
  );
  if (data.evaluation_metrics && Object.keys(data.evaluation_metrics).length) {
    const stats = element("details");
    const list = element("dl", undefined, "facts");
    for (const [keyName, value] of Object.entries(data.evaluation_metrics)) {
      if (typeof value !== "number" || !Number.isFinite(value)) continue;
      const part = element("div");
      part.append(
        element("dt", keyName.replaceAll("_", " ")),
        element(
          "dd",
          value.toLocaleString("en-IN", { maximumFractionDigits: 4 }),
        ),
      );
      list.append(part);
    }
    stats.append(element("summary", "Model evaluation metrics"), list);
    figure.append(stats);
  }
  return figure;
}
