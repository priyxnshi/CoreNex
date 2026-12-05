import { forecastPanel } from "./charts.js";

export const node = (name, content, className) => {
  const element = document.createElement(name);
  if (content !== null && content !== undefined)
    element.textContent = String(content);
  if (className) element.className = className;
  return element;
};
const $ = (selector) => document.querySelector(selector);
const text = (value) => value ?? "Unavailable";
const numeric = (value, places = 3) =>
  Number.isFinite(value)
    ? value.toLocaleString("en-IN", { maximumFractionDigits: places })
    : "Unavailable";
const shortDate = (value) =>
  value ? String(value).slice(0, 10) : "Unavailable";
const utc = (value) => {
  const instant = new Date(value || NaN);
  return Number.isNaN(instant.getTime())
    ? "Unavailable"
    : instant.toISOString().slice(0, 19).replace("T", " ");
};
const unmangle = (value) => String(value).replaceAll("_", " ");
const label = (data) =>
  data.label || data.skill_label || data.skill_id || "Unknown skill";

async function api(operation, { method = "GET", params = {}, body } = {}) {
  const query = new URLSearchParams(
    Object.entries(params).filter(([, value]) => value !== "" && value != null),
  );
  const response = await fetch(`/portal-api/action/${operation}?${query}`, {
    method,
    ...(body
      ? {
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {}),
  });
  if (!response.ok) {
    const messages = {
      401: "Your session has expired. Sign in again to continue.",
      403: "This action is outside your assigned workspace.",
      404: "The requested item is unavailable.",
      409: "This account cannot be changed or the username is already in use.",
      422: "Check the selected values and date formats.",
      429: "Request limit reached. Try again later.",
      503: "This service or its approved artifacts are unavailable.",
    };
    const error = new Error(
      messages[response.status] || "CoreNex could not complete the request.",
    );
    error.status = response.status;
    throw error;
  }
  return response.status === 204 ? null : response.json();
}

function empty(detail, heading = "Evidence unavailable") {
  const box = node("div", null, "empty");
  box.append(node("strong", heading), node("p", detail));
  return box;
}

function errorNode(error) {
  const block = empty(
    error instanceof TypeError
      ? "Could not reach CoreNex. Try again."
      : error.message,
    "Request unsuccessful",
  );
  if (error.status === 401) {
    const link = node("a", "Sign in");
    link.href = "/sign-in";
    block.append(link);
  }
  return block;
}

function facts(pairs) {
  const dl = node("dl", null, "facts");
  for (const [key, value] of pairs) {
    const row = node("div");
    row.append(node("dt", key), node("dd", text(value)));
    dl.append(row);
  }
  return dl;
}

export function table(caption, headings, rows) {
  if (!rows.length)
    return empty("The current release contains no matching records.", caption);
  const region = node("div", null, "table-scroll");
  region.tabIndex = 0;
  region.setAttribute("role", "region");
  region.setAttribute("aria-label", caption);
  const t = node("table");
  t.append(node("caption", caption));
  const head = t.createTHead().insertRow();
  for (const heading of headings) {
    const th = node("th", heading);
    th.scope = "col";
    head.append(th);
  }
  const body = t.createTBody();
  for (const values of rows) {
    const tr = body.insertRow();
    values.forEach((value, index) => {
      const cell = node(
        index === 0 ? "th" : "td",
        value instanceof HTMLElement ? null : text(value),
      );
      if (index === 0) cell.scope = "row";
      if (value instanceof HTMLElement) cell.append(value);
      tr.append(cell);
    });
  }
  region.append(t);
  return region;
}

function download(name, data, format = "json") {
  const btn = node(
    "button",
    `Download ${format.toUpperCase()}`,
    "button outline",
  );
  btn.type = "button";
  btn.addEventListener("click", () => {
    const url = URL.createObjectURL(
      new Blob([format === "json" ? JSON.stringify(data, null, 2) : data], {
        type: format === "json" ? "application/json" : "text/csv",
      }),
    );
    const anchor = node("a");
    anchor.href = url;
    anchor.download = `${name}.${format}`;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  return btn;
}

function link(title, href) {
  const a = node("a", title);
  try {
    const url = new URL(href);
    if (url.protocol === "https:") a.href = url.href;
  } catch {
    /* Evidence references can also be plain source identifiers. */
  }
  return a;
}

function work(form, output, task) {
  if (!form || !output) return;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const trigger = event.submitter;
    const data = Object.fromEntries(new FormData(form));
    trigger.disabled = true;
    output.setAttribute("aria-busy", "true");
    output.textContent = "Loading…";
    try {
      await task(data);
    } catch (error) {
      output.replaceChildren(errorNode(error));
    } finally {
      trigger.disabled = false;
      output.removeAttribute("aria-busy");
    }
  });
}

function fillSelect(select, choices, value, name) {
  const selected = select.value;
  const first = select.options[0];
  select.replaceChildren(first);
  for (const choice of choices) {
    const option = node("option", name(choice));
    option.value = value(choice);
    select.append(option);
  }
  if ([...select.options].some((option) => option.value === selected))
    select.value = selected;
}

function metricBars(rows, labelKey, valueKey, max = 100, unit = "%") {
  const list = node("ol", null, "meters");
  for (const row of rows) {
    const item = node("li");
    const key = text(row[labelKey]);
    const value = row[valueKey];
    if (!Number.isFinite(value)) continue;
    const title = node("div", null, "measure-label");
    title.append(node("span", key), node("strong", `${numeric(value)}${unit}`));
    const indicator = node("meter");
    indicator.min = 0;
    indicator.max = max;
    indicator.value = value;
    indicator.setAttribute("aria-label", key);
    indicator.setAttribute("aria-valuetext", `${numeric(value)}${unit}`);
    item.append(title, indicator);
    list.append(item);
  }
  return list;
}

async function overview() {
  const el = $("#workspace-summary");
  try {
    const result = await api("readiness");
    el.replaceChildren(
      facts([
        ["Forecast series loaded", result.loaded_forecast_series],
        ["Comparable skill gaps loaded", result.loaded_skill_gaps],
        ["Latest supply audit", shortDate(result.audit_as_of)],
        ["Forecast source audit", unmangle(result.forecast_status)],
        ["Supply source audit", unmangle(result.supply_status)],
      ]),
    );
    if (!result.loaded_forecast_series || !result.loaded_skill_gaps) {
      el.append(
        node(
          "p",
          "Current market estimates are limited by comparable posting history or assessed entrant evidence.",
          "meta",
        ),
      );
    }
  } catch (error) {
    el.replaceChildren(errorNode(error));
  }
}

function addToProfile(identifier) {
  const field = $("#skill-ids");
  const existing = field.value
    .split(/\r?\n/)
    .map((item) => item.trim())
    .filter(Boolean);
  field.value = [...new Set([...existing, identifier])].join("\n");
  $("#profile-status").textContent =
    "Skill added to the form. Save your profile to keep it.";
}

async function student() {
  const result = $("#occupation-results");
  let savedSkills = new Set();
  let renderOccupation = () => {};
  work($("#occupation-form"), result, async (form) => {
    const data = await api("occupation-skills", { params: form });
    const marketOccupation = $("#market-occupation");
    if (
      [...marketOccupation.options].some(
        (option) => option.value === form.occupation,
      )
    ) {
      marketOccupation.value = form.occupation;
      marketOccupation.dispatchEvent(new Event("change"));
    }
    const filter = node("label", "Filter linked occupation skills");
    const search = node("input");
    search.type = "search";
    search.maxLength = 80;
    search.autocomplete = "off";
    filter.append(search);
    const view = node("div");
    const footer = node("div", null, "pagination");
    const count = node("span");
    count.setAttribute("role", "status");
    const previous = node("button", "Previous", "button outline");
    const next = node("button", "Next", "button outline");
    previous.type = next.type = "button";
    footer.append(count, previous, next);
    result.replaceChildren(filter, view, footer);
    let page = 0;
    const render = () => {
      const term = search.value.trim().toLowerCase();
      const filtered = data.items.filter((row) =>
        row.preferred_label.toLowerCase().includes(term),
      );
      const pages = Math.max(1, Math.ceil(filtered.length / 12));
      page = Math.min(page, pages - 1);
      previous.disabled = page === 0;
      next.disabled = page + 1 >= pages;
      count.textContent = `${filtered.length} linked skills · Page ${page + 1} of ${pages}`;
      view.replaceChildren(
        table(
          "ESCO reference skills for this occupation",
          ["Skill", "Taxonomy", "Profile", "Action"],
          filtered.slice(page * 12, page * 12 + 12).map((row) => {
            const add = node("button", "Add", "button outline");
            add.type = "button";
            add.setAttribute(
              "aria-label",
              `Add ${row.preferred_label} to profile`,
            );
            add.addEventListener("click", () => addToProfile(row.skill_id));
            return [
              row.preferred_label,
              row.taxonomy_version,
              savedSkills.has(row.skill_id) ? "Saved" : "Not saved",
              add,
            ];
          }),
        ),
      );
    };
    search.addEventListener("input", () => {
      page = 0;
      render();
    });
    previous.addEventListener("click", () => {
      page--;
      render();
    });
    next.addEventListener("click", () => {
      page++;
      render();
    });
    renderOccupation = render;
    render();
  });
  work($("#profile-form"), $("#profile-status"), async ({ skill_ids }) => {
    const saved = await api("save-profile", {
      method: "PUT",
      body: {
        skill_ids: skill_ids
          .split(/\r?\n/)
          .map((x) => x.trim())
          .filter(Boolean),
      },
    });
    $("#skill-ids").value = saved.skill_ids.join("\n");
    $("#profile-status").textContent = "Profile saved.";
    savedSkills = new Set(saved.skill_ids);
    renderOccupation();
  });
  try {
    const profile = await api("profile");
    $("#skill-ids").value = profile.skill_ids.join("\n");
    savedSkills = new Set(profile.skill_ids);
    renderOccupation();
  } catch (error) {
    $("#profile-status").replaceChildren(errorNode(error));
  }
}

function institution() {
  const output = $("#curriculum-results");
  work($("#curriculum-form"), output, async (form) => {
    const evidence = await api("curriculum", { params: form });
    if (!evidence.items.length) {
      output.replaceChildren(
        empty(evidence.reason || "No approved curriculum found."),
      );
      return;
    }
    const record = evidence.items[0];
    const mapped = record.skills || [];
    output.replaceChildren(
      node("h3", `${record.institution} · ${record.academic_year}`),
    );
    const bars = mapped
      .filter((row) => Number.isFinite(row.reviewed_course_fraction))
      .map((row) => ({ ...row, percent: row.reviewed_course_fraction * 100 }));
    if (bars.length) output.append(metricBars(bars, "label", "percent"));
    output.append(
      table(
        "Documented curriculum coverage",
        ["Skill", "Courses with exposure", "Reviewed-course share"],
        mapped.map((row) => [
          label(row),
          row.courses_with_documented_exposure,
          Number.isFinite(row.reviewed_course_fraction)
            ? `${numeric(row.reviewed_course_fraction * 100)}%`
            : "Unavailable",
        ]),
      ),
      node(
        "p",
        `Academic year ${record.academic_year}. Taxonomy ${text(record.taxonomy_version)}. ${text(record.scope)}`,
        "meta",
      ),
      download("curriculum-evidence", evidence),
    );
    for (const source of record.evidence || []) {
      const citation = node("p", "Source: ", "meta");
      citation.append(link(source, source));
      output.append(citation);
    }
  });
  $("#syllabus-file")?.addEventListener("change", async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".txt") || file.size > 120000) {
      $("#extraction-results").replaceChildren(
        empty("Choose a .txt file below 120 KB.", "File cannot be opened"),
      );
      return;
    }
    const contents = await file.text();
    if (contents.length > 24000) {
      $("#extraction-results").replaceChildren(
        empty(
          "Select a relevant section of up to 24,000 characters.",
          "File text is too long",
        ),
      );
      return;
    }
    $("#extraction-text").value = contents;
    $("#extraction-results").textContent =
      "Loaded locally. Review the text, then submit to analyse it.";
  });
}

async function regions() {
  const output = $("#region-results");
  try {
    const result = await api("regions");
    const regions = Object.fromEntries(
      [...$("#market-region").options].map((option) => [
        option.value,
        option.textContent,
      ]),
    );
    const rows = result.items.map((row) => ({
      ...row,
      region: regions[row.region] || row.region,
    }));
    output.replaceChildren(
      rows.length
        ? metricBars(
            rows,
            "region",
            "count",
            Math.max(...rows.map((x) => x.count)),
            "",
          )
        : empty("No listing inventory is loaded."),
    );
    if (rows.length)
      output.append(
        table(
          "India IT listing inventory · Phase 1 release",
          ["State or region", "Listing records"],
          rows.map((row) => [row.region, numeric(row.count)]),
        ),
        node("p", `Source: ${result.source}. Units: ${result.unit}.`, "meta"),
        download("regional-listing-coverage", result),
      );
  } catch (error) {
    output.replaceChildren(errorNode(error));
  }
}

function extraction() {
  const form = $("#extraction-form");
  const output = $("#extraction-results");
  work(form, output, async ({ text: input }) => {
    const result = await api("extract", {
      method: "POST",
      body: { text: input, kind: form.dataset.kind },
    });
    output.replaceChildren(
      table(
        "Extracted skills and taxonomy mapping",
        ["Phrase", "Mapped concept", "Decision", "Mapping confidence"],
        result.skills.map((item) => [
          item.phrase,
          item.canonical_name,
          unmangle(item.mapping_status),
          numeric(item.mapping_confidence),
        ]),
      ),
      node(
        "p",
        `Model ${result.model_version} · Taxonomy ${result.taxonomy_version}`,
        "meta",
      ),
    );
  });
}

function outcome(data, operation, query) {
  const wrap = node("div", null, "result-block");
  if (!data.items?.length) {
    wrap.append(
      empty(
        data.reason ||
          "The selected cohort did not meet the evidence requirements.",
      ),
    );
    return wrap;
  }
  const rows = data.items;
  wrap.append(
    node(
      "p",
      `Region ${query.geography} · Month ${query.month} · Horizon ${query.horizon} months · Release ${text(data.release_version)}`,
      "meta",
    ),
  );
  const recommendations = ["students", "institutions", "policy"].includes(
    operation,
  );
  if (recommendations) {
    for (const item of rows) {
      const card = node("article", null, "recommendation");
      card.append(
        node("h3", label(item)),
        node("p", item.reason || item.why_it_matters),
        facts([
          ["Demand seats", numeric(item.forecast_demand)],
          ["Estimated entrants", numeric(item.estimated_supply)],
          ["Skill Gap Index", numeric(item.sgi)],
          ["Confidence", item.confidence],
        ]),
      );
      if (item.learning_sequence?.length)
        card.append(
          node("p", `Learning sequence: ${item.learning_sequence.join(" → ")}`),
        );
      for (const resource of item.resources || [])
        card.append(link(resource.title, resource.url));
      if (item.evidence?.length)
        card.append(
          node("p", `Evidence: ${item.evidence.join(" · ")}`, "meta"),
        );
      wrap.append(card);
    }
  } else if (operation === "supply") {
    wrap.append(
      table(
        "Estimated supply · qualified entrants",
        ["Skill", "Estimate", "Low", "High"],
        rows.map((r) => [
          label(r),
          numeric(r.point),
          numeric(r.low),
          numeric(r.high),
        ]),
      ),
    );
  } else {
    wrap.append(
      table(
        `${{ gap: "Demand and supply comparison", shortages: "Estimated shortages", surpluses: "Estimated surpluses", emerging: "Emerging skills" }[operation]} · ${query.month}`,
        ["Skill", "Estimated demand", "Estimated supply", "SGI", "Signal"],
        rows.map((r) => [
          label(r),
          numeric(r.demand?.point),
          numeric(r.supply?.point),
          numeric(r.gap?.sgi),
          unmangle(
            r.gap?.classification ||
              r.demand?.growth_share_points ||
              "insufficient evidence",
          ),
        ]),
      ),
    );
    if (
      rows.length === 1 &&
      Number.isFinite(rows[0].demand?.point) &&
      Number.isFinite(rows[0].supply?.point)
    ) {
      const pair = [
        { side: "Estimated demand", amount: rows[0].demand.point },
        { side: "Estimated supply", amount: rows[0].supply.point },
      ];
      wrap.append(
        metricBars(
          pair,
          "side",
          "amount",
          Math.max(1, ...pair.map((x) => x.amount)),
          "",
        ),
        node("p", "Units: comparable monthly entrant flows.", "meta"),
      );
    }
  }
  wrap.append(download(`corenex-${operation}`, data));
  return wrap;
}

function markets(role) {
  const form = $("#market-form");
  const output = $("#market-results");
  const occupation = $("#market-occupation");
  const skill = $("#market-skill");
  let sequence = 0;
  occupation?.addEventListener("change", async () => {
    const version = ++sequence;
    fillSelect(
      skill,
      [],
      () => "",
      () => "",
    );
    if (occupation.value === "ALL") return;
    try {
      const result = await api("occupation-skills", {
        params: { occupation: occupation.value },
      });
      if (version === sequence)
        fillSelect(
          skill,
          result.items,
          (row) => row.skill_id,
          (row) => row.preferred_label,
        );
    } catch (error) {
      if (version === sequence) output.replaceChildren(errorNode(error));
    }
  });
  form?.addEventListener("reset", () => {
    sequence++;
    fillSelect(
      skill,
      [],
      () => "",
      () => "",
    );
    output.replaceChildren();
  });
  work(form, output, async (values) => {
    const operation = values.operation;
    const selected = {
      geography: values.geography,
      occupation: values.custom_occupation.trim() || values.occupation,
      skill_id: values.custom_skill.trim() || values.skill_id,
      horizon: values.horizon,
    };
    if (
      ["forecast", "gap", "supply"].includes(operation) &&
      !selected.skill_id
    ) {
      output.replaceChildren(
        empty(
          "Choose a skill after selecting an occupation, or enter an approved identifier under Release filters.",
          "Select a skill",
        ),
      );
      return;
    }
    if (operation === "forecast") {
      const forecast = await api("forecast", { params: selected });
      if (!forecast.history?.length && !forecast.forecast?.length) {
        output.replaceChildren(
          empty(
            forecast.reason ||
              "This cohort does not have an eligible forecast.",
            "Forecast unavailable",
          ),
          node(
            "p",
            `Applied: ${selected.geography} · ${selected.horizon}-month horizon`,
            "meta",
          ),
        );
      } else {
        output.replaceChildren(
          forecastPanel(forecast, label(forecast), selected),
        );
        output.append(download("corenex-forecast", forecast));
      }
      return;
    }
    const params = {
      ...selected,
      month: values.month + "-01",
      taxonomy: values.taxonomy,
      crosswalk: values.crosswalk,
    };
    if (role === "institution")
      params.academic_year = $("#curriculum-year")?.value;
    const report = await api(operation, { params });
    output.replaceChildren(outcome(report, operation, params));
  });
}

function administration() {
  const status = $("#admin-results");
  async function refresh() {
    try {
      const data = await api("status");
      const model = data.model_evaluation.metrics;
      status.replaceChildren(
        facts([
          ["Warehouse assets", data.warehouse.length],
          [
            "NLP model",
            data.active_nlp_model ||
              (data.nlp_configured
                ? "Configured; loads on first inference"
                : "Not configured"),
          ],
          [
            "API memory (MiB)",
            numeric(data.runtime.process_rss_bytes / 2 ** 20, 0),
          ],
          ["Host CPU (%)", numeric(data.runtime.cpu_percent)],
          ["Successful API responses", data.responses["2xx"] || 0],
          ["Forecast audit", unmangle(data.readiness.forecast_status)],
        ]),
        table(
          "Latest validated warehouse release",
          ["Source asset", "Rows", "Loaded (UTC)", "Source version"],
          data.warehouse.map((a) => [
            unmangle(a.asset_id),
            numeric(a.row_count),
            utc(a.loaded_at),
            a.source_version,
          ]),
        ),
        table(
          "Source profile before warehouse curation",
          [
            "Asset",
            "Input rows profiled",
            "Duplicate input rows",
            "Fields with missing values",
          ],
          (data.warehouse_quality || []).map((row) => [
            unmangle(row.asset),
            numeric(row.rows),
            numeric(row.duplicate_rows),
            Object.entries(row.missing_fields)
              .map(([field, count]) => `${unmangle(field)} (${numeric(count)})`)
              .join(", ") || "None reported",
          ]),
        ),
        node("h3", "Model evaluation · English SkillSpan"),
        metricBars(
          Object.entries(model).map(([key, value]) => ({
            metric: key,
            value: value * 100,
          })),
          "metric",
          "value",
        ),
        node("p", data.model_evaluation.source, "meta"),
        table(
          "Model promotion records",
          ["Artifact", "Stage", "Approval reference"],
          Object.entries(data.model_approvals).map(([key, value]) => [
            key,
            value.stage,
            value.review_ref,
          ]),
        ),
      );
    } catch (error) {
      status.replaceChildren(errorNode(error));
    }
  }
  const users = $("#user-results");
  const audit = $("#audit-results");
  async function accounts() {
    try {
      const [records, events] = await Promise.all([api("users"), api("audit")]);
      users.replaceChildren(
        table(
          "Workspace accounts",
          ["Account", "Role", "Institution", "Status", "Action"],
          records.map((row) => {
            const button = node("button", "Disable", "button outline");
            button.type = "button";
            button.disabled =
              !row.enabled ||
              String(row.account_id) === $("#workspace").dataset.account;
            button.setAttribute("aria-label", `Disable ${row.username}`);
            button.addEventListener("click", async () => {
              if (
                !window.confirm(
                  `Disable ${row.username} and revoke active sessions?`,
                )
              )
                return;
              try {
                await api("disable-user", {
                  method: "DELETE",
                  params: { account_id: row.account_id },
                });
                await accounts();
              } catch (error) {
                users.prepend(errorNode(error));
              }
            });
            return [
              row.username,
              row.role,
              row.institution || "—",
              row.enabled ? "Active" : "Disabled",
              button,
            ];
          }),
        ),
      );
      audit.replaceChildren(
        table(
          "Account changes",
          ["Time (UTC)", "Action", "Actor ID", "Subject ID"],
          events.items.map((row) => [
            utc(row.at),
            row.action,
            row.actor_id,
            row.subject_id,
          ]),
        ),
      );
    } catch (error) {
      users.replaceChildren(errorNode(error));
    }
  }
  const dialog = $("#account-dialog");
  const open = $("#open-account");
  open.addEventListener("click", () => dialog.showModal());
  $("#close-account").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => {
    $("#account-form").reset();
    $("#account-status").textContent = "";
    open.focus();
  });
  $("#account-role").addEventListener("change", (event) => {
    const required = event.target.value === "institution";
    $("#institution-label").hidden = !required;
    $("#account-institution").required = required;
  });
  work(
    $("#account-form"),
    $("#account-status"),
    async ({ username, password, role, institution }) => {
      await api("create-user", {
        method: "POST",
        body: {
          username,
          password,
          role,
          institution: role === "institution" ? institution : null,
        },
      });
      dialog.close();
      await accounts();
      users.prepend(node("p", "Account created.", "meta"));
    },
  );
  $("#refresh-admin").addEventListener("click", refresh);
  refresh();
  accounts();
}

function demonstration() {
  const output = $("#demo-results");
  work($("#demo-form"), output, async (form) => {
    const result = await api("demo", { params: form });
    output.replaceChildren(
      node("p", result.warning, "notice"),
      table(
        "Synthetic occupation–skill matrix",
        ["Skill", "Illustrative geography", "Demand", "Supply", "SGI"],
        result.rows.map((r) => [
          label(r),
          r.geography,
          numeric(r.demand.point),
          numeric(r.supply.point),
          numeric(r.gap.sgi),
        ]),
      ),
    );
    if (result.rows.length) {
      const row = result.rows[0];
      const areas = [...new Set(result.rows.map((item) => item.geography))];
      const skills = [...new Set(result.rows.map((item) => label(item)))];
      const values = skills.map((skill) => [
        skill,
        ...areas.map((area) => {
          const item = result.rows.find(
            (candidate) =>
              label(candidate) === skill && candidate.geography === area,
          );
          const score = item?.gap?.sgi;
          const band =
            score > 0.1
              ? "shortage"
              : score < -0.1
                ? "surplus"
                : Number.isFinite(score)
                  ? "near-balance"
                  : "missing";
          return node(
            "span",
            `${numeric(score)} · ${unmangle(band.replace("-", "_"))}`,
            `matrix-cell ${band}`,
          );
        }),
      ]);
      output.append(
        table(
          "Synthetic regional skill-gap heatmap · SGI ranges from −1 to 1",
          ["Skill", ...areas],
          values,
        ),
        node(
          "p",
          "Colour groups show illustrative SGI sign and magnitude. The text in each cell gives the value and category.",
          "meta",
        ),
      );
      output.append(
        forecastPanel(
          {
            history: row.history,
            forecast: row.curve,
            end_horizon_interval: row.interval,
            model: row.demand.version,
            source_version: "Synthetic demonstration",
            evaluation_metrics: row.metrics,
          },
          label(row),
          { ...form, geography: row.geography },
        ),
      );
    }
  });
}

export async function workspace(role) {
  overview();
  demonstration();
  if (role === "administrator") {
    administration();
    return;
  }
  markets(role);
  extraction();
  if (role === "student") student();
  if (role === "institution") institution();
  if (role === "policymaker") regions();
  try {
    const result = await api("occupations");
    for (const select of document.querySelectorAll("[data-occupations]"))
      fillSelect(
        select,
        result.items,
        (row) => row.occupation_id,
        (row) => row.preferred_label,
      );
  } catch (error) {
    $("#market-results").replaceChildren(errorNode(error));
  }
}
