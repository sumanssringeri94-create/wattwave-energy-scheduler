/* WattWave frontend — plain ES6, zero innerHTML, vendored Chart.js 4.4.1 */
(() => {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const STRATEGY_LABELS = {
    always_on: "Always On",
    night_timer: "Night Timer",
    smart: "WattWave Smart",
  };
  const QOS_DEFAULTS = {
    rssi_min: -67.0,
    area_cov_min: 0.95,
    user_cov_min: 0.98,
    util_max: 0.7,
    mbps_per_user: 1.5,
    headroom: 1.15,
  };

  const state = {
    network: null,
    runs: [],
    currentRun: null,
    slotsByStrategy: { always_on: [], night_timer: [], smart: [] },
    decisions: [],
    surge: false,
    customNameEdited: false,
    currentSlot: 32,
    selectedAp: null, // 1..8
    playTimer: null,
    powerChart: null,
    usersChart: null,
    apNodes: [],
    zoneUserTexts: [],
  };

  const $ = (id) => document.getElementById(id);

  function slotToTime(slot) {
    const totalMinutes = (slot % 96) * 15;
    const hh = String(Math.floor(totalMinutes / 60)).padStart(2, "0");
    const mm = String(totalMinutes % 60).padStart(2, "0");
    return `${hh}:${mm}`;
  }

  function showToast(message) {
    const toast = $("toast");
    toast.textContent = message;
    toast.hidden = false;
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => {
      toast.hidden = true;
    }, 3200);
  }

  function showError(title, message) {
    $("error-title").textContent = title;
    $("error-message").textContent = message;
    $("error-banner").hidden = false;
    $("error-banner").scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function hideError() {
    $("error-banner").hidden = true;
  }

  function friendlyApiError(statusCode, body) {
    if (statusCode === 401) {
      return "Your operator key was rejected. Check the Operator key box in the top bar (demo default: demo-operator-key).";
    }
    if (statusCode === 404) {
      return "That simulation run could not be found. It may have been cleared from the database.";
    }
    if (statusCode === 422 && body && Array.isArray(body.detail)) {
      const fieldNames = {
        name: "Run label",
        rssi_min: "Min signal (RSSI)",
        area_cov_min: "Min area coverage",
        user_cov_min: "Min user coverage",
        util_max: "Max AP utilisation",
        mbps_per_user: "Demand per user",
        headroom: "Forecast headroom",
        slot: "Time slot",
        ap: "Access point",
        verdict: "Decision verdict",
        note: "Operator note",
      };
      const lines = body.detail.map((err) => {
        const loc = Array.isArray(err.loc) ? err.loc[err.loc.length - 1] : "input";
        const label = fieldNames[loc] || String(loc);
        return `${label}: ${err.msg}.`;
      });
      return lines.join(" ");
    }
    if (body && typeof body.detail === "string") {
      return body.detail;
    }
    return `Unexpected server response (${statusCode}). Please check your inputs and try again.`;
  }

  async function apiFetch(url, options = {}) {
    const res = await fetch(url, options);
    let data = null;
    const contentType = res.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      data = await res.json();
    }
    if (!res.ok) {
      const msg = friendlyApiError(res.status, data);
      const err = new Error(msg);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  function initTheme() {
    const saved = localStorage.getItem("wattwave_theme");
    const initial = saved === "dark" ? "dark" : "light";
    applyTheme(initial, false);

    $("theme-toggle").addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
      applyTheme(current === "dark" ? "light" : "dark", true);
    });
  }

  function applyTheme(theme, persist) {
    if (theme === "dark") {
      document.documentElement.setAttribute("data-theme", "dark");
      $("theme-toggle").setAttribute("aria-pressed", "true");
      $("theme-icon").textContent = "Light";
    } else {
      document.documentElement.removeAttribute("data-theme");
      $("theme-toggle").setAttribute("aria-pressed", "false");
      $("theme-icon").textContent = "Dark";
    }
    if (persist) {
      localStorage.setItem("wattwave_theme", theme);
    }
    if (state.powerChart || state.usersChart) {
      renderCharts();
    }
  }

  function syncQosControl(rangeId, numId, badgeId, formatter) {
    const rangeEl = $(rangeId);
    const numEl = $(numId);
    const badgeEl = $(badgeId);

    const updateBadge = (val) => {
      const n = Number(val);
      badgeEl.textContent = Number.isFinite(n) ? formatter(n) : "Invalid";
    };

    rangeEl.addEventListener("input", () => {
      numEl.value = rangeEl.value;
      updateBadge(rangeEl.value);
    });

    numEl.addEventListener("input", () => {
      const n = Number(numEl.value);
      if (Number.isFinite(n)) {
        const min = Number(rangeEl.min);
        const max = Number(rangeEl.max);
        rangeEl.value = String(Math.min(max, Math.max(min, n)));
      }
      updateBadge(numEl.value);
    });

    updateBadge(numEl.value);
  }

  function resetQosDefaults() {
    $("qos-rssi-range").value = String(QOS_DEFAULTS.rssi_min);
    $("qos-rssi-num").value = String(QOS_DEFAULTS.rssi_min);
    $("qos-rssi-badge").textContent = `${QOS_DEFAULTS.rssi_min.toFixed(1)} dBm`;

    $("qos-area-range").value = String(QOS_DEFAULTS.area_cov_min);
    $("qos-area-num").value = String(QOS_DEFAULTS.area_cov_min);
    $("qos-area-badge").textContent = `${Math.round(QOS_DEFAULTS.area_cov_min * 100)}%`;

    $("qos-user-range").value = String(QOS_DEFAULTS.user_cov_min);
    $("qos-user-num").value = String(QOS_DEFAULTS.user_cov_min);
    $("qos-user-badge").textContent = `${Math.round(QOS_DEFAULTS.user_cov_min * 100)}%`;

    $("qos-util-range").value = String(QOS_DEFAULTS.util_max);
    $("qos-util-num").value = String(QOS_DEFAULTS.util_max);
    $("qos-util-badge").textContent = `${Math.round(QOS_DEFAULTS.util_max * 100)}%`;

    $("qos-mbps-range").value = String(QOS_DEFAULTS.mbps_per_user);
    $("qos-mbps-num").value = String(QOS_DEFAULTS.mbps_per_user);
    $("qos-mbps-badge").textContent = `${QOS_DEFAULTS.mbps_per_user.toFixed(1)} Mbps`;

    $("qos-headroom-range").value = String(QOS_DEFAULTS.headroom);
    $("qos-headroom-num").value = String(QOS_DEFAULTS.headroom);
    $("qos-headroom-badge").textContent = `${QOS_DEFAULTS.headroom.toFixed(2)}x`;
  }

  function animateValue(el, target, decimals) {
    const startVal = Number(el.dataset.val || 0);
    el.dataset.val = String(target);
    const startTime = performance.now();
    const duration = 420;

    function tick(now) {
      const t = Math.min(1, (now - startTime) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      const current = startVal + (target - startVal) * eased;
      el.textContent = decimals > 0 ? current.toFixed(decimals) : String(Math.round(current));
      if (t < 1) {
        requestAnimationFrame(tick);
      } else {
        el.textContent = decimals > 0 ? target.toFixed(decimals) : String(Math.round(target));
      }
    }
    requestAnimationFrame(tick);
  }

  function setLoading(isLoading, hintText) {
    $("run-btn").disabled = isLoading;
    $("run-btn").textContent = isLoading ? "Running..." : "Run simulation";
    $("run-status-hint").textContent = hintText || "";
    $("skeleton-section").hidden = !isLoading;
  }

  function populateRunSelector() {
    const sel = $("past-runs");
    sel.replaceChildren();
    if (!state.runs.length) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "No saved runs yet";
      sel.appendChild(opt);
      return;
    }
    for (const run of state.runs) {
      const opt = document.createElement("option");
      opt.value = String(run.id);
      const mode = run.surge ? "Surge" : "Normal";
      const smart = run.results.find((r) => r.strategy === "smart");
      const saveStr = smart ? `${smart.saving_pct.toFixed(1)}% saved` : "";
      opt.textContent = `#${run.id} · ${run.name} (${mode}${saveStr ? ", " + saveStr : ""})`;
      sel.appendChild(opt);
    }
    if (state.currentRun) {
      sel.value = String(state.currentRun.id);
    }
  }

  function buildFloorSvg() {
    const svg = $("floor-svg");
    svg.replaceChildren();
    state.apNodes = [];
    state.zoneUserTexts = [];

    if (!state.network) return;

    const aps = state.network.aps;
    aps.forEach((ap, idx) => {
      const col = idx % 4;
      const row = Math.floor(idx / 4);
      const x = col * 150;
      const y = row * 150;

      const rect = document.createElementNS(SVG_NS, "rect");
      rect.setAttribute("x", String(x + 4));
      rect.setAttribute("y", String(y + 4));
      rect.setAttribute("width", "142");
      rect.setAttribute("height", "142");
      rect.setAttribute("rx", "10");
      rect.setAttribute("class", "zone-rect");
      svg.appendChild(rect);

      const zoneTitle = document.createElementNS(SVG_NS, "text");
      zoneTitle.setAttribute("x", String(x + 14));
      zoneTitle.setAttribute("y", String(y + 24));
      zoneTitle.setAttribute("class", "zone-name");
      zoneTitle.textContent = ap.zone;
      svg.appendChild(zoneTitle);

      const zoneUsers = document.createElementNS(SVG_NS, "text");
      zoneUsers.setAttribute("x", String(x + 14));
      zoneUsers.setAttribute("y", String(y + 39));
      zoneUsers.setAttribute("class", "zone-users");
      zoneUsers.textContent = "0.0 users";
      svg.appendChild(zoneUsers);
      state.zoneUserTexts.push(zoneUsers);
    });

    aps.forEach((ap, idx) => {
      const cx = ap.x * 10;
      const cy = ap.y * 10 + 10;

      const g = document.createElementNS(SVG_NS, "g");
      g.setAttribute("class", "ap-node");
      g.setAttribute("data-state", "FULL");
      g.setAttribute("tabindex", "0");
      g.setAttribute("role", "button");
      g.setAttribute("aria-label", `${ap.label} in ${ap.zone}`);

      const ring = document.createElementNS(SVG_NS, "circle");
      ring.setAttribute("cx", String(cx));
      ring.setAttribute("cy", String(cy));
      ring.setAttribute("r", "31");
      ring.setAttribute("class", "ap-ring");
      g.appendChild(ring);

      const circle = document.createElementNS(SVG_NS, "circle");
      circle.setAttribute("cx", String(cx));
      circle.setAttribute("cy", String(cy));
      circle.setAttribute("r", "25");
      circle.setAttribute("class", "ap-circle");
      g.appendChild(circle);

      const idText = document.createElementNS(SVG_NS, "text");
      idText.setAttribute("x", String(cx));
      idText.setAttribute("y", String(cy - 3));
      idText.setAttribute("class", "ap-id-text");
      idText.textContent = ap.label;
      g.appendChild(idText);

      const stText = document.createElementNS(SVG_NS, "text");
      stText.setAttribute("x", String(cx));
      stText.setAttribute("y", String(cy + 11));
      stText.setAttribute("class", "ap-state-text");
      stText.textContent = "FULL";
      g.appendChild(stText);

      if (ap.anchor) {
        const badgeBg = document.createElementNS(SVG_NS, "rect");
        badgeBg.setAttribute("x", String(cx - 22));
        badgeBg.setAttribute("y", String(cy + 29));
        badgeBg.setAttribute("width", "44");
        badgeBg.setAttribute("height", "13");
        badgeBg.setAttribute("rx", "6.5");
        badgeBg.setAttribute("class", "anchor-badge-bg");
        g.appendChild(badgeBg);

        const badgeTxt = document.createElementNS(SVG_NS, "text");
        badgeTxt.setAttribute("x", String(cx));
        badgeTxt.setAttribute("y", String(cy + 38));
        badgeTxt.setAttribute("class", "anchor-badge-text");
        badgeTxt.textContent = "ANCHOR";
        g.appendChild(badgeTxt);
      }

      const selectHandler = () => selectAp(idx + 1);
      g.addEventListener("click", selectHandler);
      g.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          selectHandler();
        }
      });

      svg.appendChild(g);
      state.apNodes.push({ group: g, stateText: stText });
    });
  }

  function renderCharts() {
    if (typeof Chart === "undefined") return;
    const smartSlots = state.slotsByStrategy.smart || [];
    const timerSlots = state.slotsByStrategy.night_timer || [];
    const alwaysSlots = state.slotsByStrategy.always_on || [];
    if (!smartSlots.length) return;

    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    const gridColor = isDark ? "rgba(148, 163, 184, 0.16)" : "rgba(15, 23, 42, 0.08)";
    const textColor = isDark ? "#cbd5e1" : "#475569";

    const labels = smartSlots.map((s) => slotToTime(s.slot));

    if (state.powerChart) state.powerChart.destroy();
    state.powerChart = new Chart($("power-chart"), {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: "Always On",
            data: alwaysSlots.map((s) => Number(s.power_w.toFixed(1))),
            borderColor: "#64748b",
            backgroundColor: "transparent",
            borderWidth: 2,
            borderDash: [5, 4],
            tension: 0.25,
            pointRadius: 0,
            pointHoverRadius: 4,
          },
          {
            label: "Night Timer",
            data: timerSlots.map((s) => Number(s.power_w.toFixed(1))),
            borderColor: "#d97706",
            backgroundColor: "transparent",
            borderWidth: 2,
            tension: 0.2,
            pointRadius: 0,
            pointHoverRadius: 4,
          },
          {
            label: "WattWave Smart",
            data: smartSlots.map((s) => Number(s.power_w.toFixed(1))),
            borderColor: isDark ? "#14b8a6" : "#0f766e",
            backgroundColor: isDark ? "rgba(20, 184, 166, 0.14)" : "rgba(15, 118, 110, 0.12)",
            borderWidth: 2.5,
            fill: true,
            tension: 0.25,
            pointRadius: 0,
            pointHoverRadius: 5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { labels: { color: textColor, usePointStyle: true, boxWidth: 8 } },
        },
        scales: {
          x: {
            ticks: { color: textColor, maxTicksLimit: 9 },
            grid: { color: gridColor },
          },
          y: {
            beginAtZero: true,
            title: { display: true, text: "Power (W)", color: textColor },
            ticks: { color: textColor },
            grid: { color: gridColor },
          },
        },
      },
    });

    if (state.usersChart) state.usersChart.destroy();
    state.usersChart = new Chart($("users-chart"), {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: "Active campus users",
            data: smartSlots.map((s) => Number(s.users.toFixed(1))),
            borderColor: isDark ? "#38bdf8" : "#0284c7",
            backgroundColor: isDark ? "rgba(56, 189, 248, 0.16)" : "rgba(2, 132, 199, 0.12)",
            borderWidth: 2.2,
            fill: true,
            tension: 0.3,
            pointRadius: 0,
            pointHoverRadius: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { labels: { color: textColor, usePointStyle: true, boxWidth: 8 } },
        },
        scales: {
          x: {
            ticks: { color: textColor, maxTicksLimit: 9 },
            grid: { color: gridColor },
          },
          y: {
            beginAtZero: true,
            title: { display: true, text: "Users", color: textColor },
            ticks: { color: textColor },
            grid: { color: gridColor },
          },
        },
      },
    });
  }

  function renderRunSummary() {
    const run = state.currentRun;
    if (!run) return;

    const smart = run.results.find((r) => r.strategy === "smart");
    if (smart) {
      animateValue($("stat-energy"), smart.energy_kwh, 3);
      animateValue($("stat-saving"), smart.saving_pct, 1);
      animateValue($("stat-breaches"), smart.violation_slots, 0);
      animateValue($("stat-sleep"), smart.sleep_ap_hours, 1);
      $("stat-run-meta").textContent = `${run.name} · ${run.surge ? "Exam-night surge" : "Normal day"}`;
      $("stat-breach-sub").textContent =
        smart.violation_slots === 0
          ? "Zero service breaches across 24 h"
          : `${smart.violation_slots} slot(s) exceeded a threshold`;
    }

    for (const res of run.results) {
      const k = res.strategy;
      $(`cmp-${k}-energy`).textContent = `${res.energy_kwh.toFixed(3)} kWh`;
      $(`cmp-${k}-saving`).textContent = `${res.saving_pct.toFixed(1)}%`;
      $(`cmp-${k}-breaches`).textContent = `${res.violation_slots} / 96`;
      $(`cmp-${k}-sleep`).textContent = `${res.sleep_ap_hours.toFixed(1)} AP-hrs`;
    }

    renderTradeoffs();
  }

  function renderTradeoffs() {
    const smartSlots = state.slotsByStrategy.smart || [];
    if (!smartSlots.length) return;

    const worstLatency = Math.max(...smartSlots.map((s) => s.latency_ms));
    $("worst-latency").textContent = `${worstLatency.toFixed(1)} ms`;

    const breaches = smartSlots.filter((s) => !s.ok);
    const list = $("breach-list");
    list.replaceChildren();

    if (!breaches.length) {
      $("breach-summary").textContent = "All 96 slots satisfied coverage, utilisation, and user limits.";
    } else {
      $("breach-summary").textContent =
        `${breaches.length} slot(s) breached QoS targets under Smart scheduling:`;
      for (const s of breaches) {
        const li = document.createElement("li");
        const reasonText = s.violations.length ? s.violations.join("; ") : "Threshold exceeded";
        li.textContent = `${slotToTime(s.slot)} — ${reasonText}`;
        list.appendChild(li);
      }
    }
  }

  function renderMapSlot() {
    const smartSlots = state.slotsByStrategy.smart || [];
    const slotObj = smartSlots[state.currentSlot];
    $("slot-time").textContent = slotToTime(state.currentSlot);
    if (!slotObj) {
      $("slot-summary").textContent = `Slot ${state.currentSlot} · No run loaded`;
      return;
    }

    $("slot-summary").textContent =
      `Slot ${slotObj.slot} · ${slotObj.power_w.toFixed(1)} W · ${slotObj.users.toFixed(0)} users`;

    state.apNodes.forEach((node, idx) => {
      const st = slotObj.states[idx];
      node.group.setAttribute("data-state", st);
      node.stateText.textContent = st;
      node.group.classList.toggle("is-selected", state.selectedAp === idx + 1);
      const apMeta = state.network.aps[idx];
      node.group.setAttribute(
        "aria-label",
        `${apMeta.label} (${apMeta.zone}): ${st}, ${slotObj.users_per_ap[idx].toFixed(1)} users`
      );
      if (state.zoneUserTexts[idx]) {
        state.zoneUserTexts[idx].textContent = `${slotObj.users_per_ap[idx].toFixed(1)} users`;
      }
    });

    if (state.selectedAp !== null) {
      renderApInspector(false);
    }
  }

  function selectAp(apNumber) {
    state.selectedAp = apNumber;
    renderMapSlot();
    renderApInspector(true);
  }

  function renderApInspector(animate) {
    const smartSlots = state.slotsByStrategy.smart || [];
    const slotObj = smartSlots[state.currentSlot];
    if (!slotObj || state.selectedAp === null || !state.network) {
      $("ap-empty").hidden = false;
      $("ap-details").hidden = true;
      return;
    }

    const idx = state.selectedAp - 1;
    const apMeta = state.network.aps[idx];
    const st = slotObj.states[idx];

    $("ap-empty").hidden = true;
    $("ap-details").hidden = false;

    if (animate) {
      const panel = $("ap-panel");
      panel.classList.remove("is-animating");
      void panel.offsetWidth;
      panel.classList.add("is-animating");
    }

    $("ap-title").textContent = `${apMeta.label} · ${apMeta.zone}`;
    $("ap-subtitle").textContent = `Slot ${slotObj.slot} (${slotToTime(slotObj.slot)}) · Smart schedule`;

    const pill = $("ap-state-pill");
    pill.textContent = st;
    pill.setAttribute("data-state", st);

    $("ap-util").textContent = `${Math.round(slotObj.util[idx] * 100)}%`;
    $("ap-users").textContent = slotObj.users_per_ap[idx].toFixed(1);
    $("ap-role").textContent = apMeta.anchor ? "Anchor AP (never sleeps)" : "Flexible AP";
    $("ap-reason").textContent = slotObj.reasons[idx] || "No scheduler note recorded.";
  }

  function renderDecisions() {
    const list = $("decision-list");
    list.replaceChildren();
    if (!state.decisions.length) {
      const empty = document.createElement("li");
      empty.className = "decision-item";
      empty.textContent = "No operator review decisions logged for this run yet.";
      list.appendChild(empty);
      return;
    }
    for (const d of state.decisions) {
      const li = document.createElement("li");
      li.className = "decision-item";

      const headline = document.createElement("strong");
      headline.textContent = `AP${d.ap} at ${slotToTime(d.slot)} — ${d.verdict.toUpperCase()}`;
      li.appendChild(headline);

      if (d.note) {
        const noteSpan = document.createElement("span");
        noteSpan.textContent = d.note;
        li.appendChild(noteSpan);
      }
      list.appendChild(li);
    }
  }

  async function loadRun(runId) {
    hideError();
    stopPlayback();
    try {
      const [run, alwaysRes, timerRes, smartRes, decRes] = await Promise.all([
        apiFetch(`/api/runs/${runId}`),
        apiFetch(`/api/runs/${runId}/slots?strategy=always_on`),
        apiFetch(`/api/runs/${runId}/slots?strategy=night_timer`),
        apiFetch(`/api/runs/${runId}/slots?strategy=smart`),
        apiFetch(`/api/runs/${runId}/decisions`),
      ]);
      state.currentRun = run;
      state.slotsByStrategy = {
        always_on: alwaysRes.slots,
        night_timer: timerRes.slots,
        smart: smartRes.slots,
      };
      state.decisions = decRes.decisions || [];
      localStorage.setItem("wattwave_last_run_id", String(run.id));
      populateRunSelector();
      renderRunSummary();
      renderCharts();
      renderMapSlot();
      renderDecisions();
    } catch (err) {
      showError("Could not load run", err.message);
    }
  }

  async function runSimulation() {
    hideError();
    const rawName = $("run-name").value.trim();
    if (!rawName) {
      showError("Run label required", "Please enter a short label (1–60 characters) before running a simulation.");
      $("run-name").focus();
      return;
    }

    const payload = {
      name: rawName,
      surge: state.surge,
      rssi_min: Number($("qos-rssi-num").value),
      area_cov_min: Number($("qos-area-num").value),
      user_cov_min: Number($("qos-user-num").value),
      util_max: Number($("qos-util-num").value),
      mbps_per_user: Number($("qos-mbps-num").value),
      headroom: Number($("qos-headroom-num").value),
    };

    for (const [k, v] of Object.entries(payload)) {
      if (typeof v === "number" && !Number.isFinite(v)) {
        showError("Invalid QoS number", `Please enter a valid numeric value for ${k}.`);
        return;
      }
    }

    setLoading(true, "Simulating 96 slots across 3 strategies...");
    try {
      const created = await apiFetch("/api/runs", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-API-Key": $("operator-key").value,
        },
        body: JSON.stringify(payload),
      });
      const runsData = await apiFetch("/api/runs");
      state.runs = runsData.runs || [];
      await loadRun(created.id);
      showToast(`Simulation #${created.id} saved (${created.name}).`);
    } catch (err) {
      showError("Simulation failed", err.message);
    } finally {
      setLoading(false, "");
    }
  }

  async function submitDecision(verdict) {
    hideError();
    if (!state.currentRun || state.selectedAp === null) return;
    try {
      await apiFetch(`/api/runs/${state.currentRun.id}/decisions`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-API-Key": $("operator-key").value,
        },
        body: JSON.stringify({
          slot: state.currentSlot,
          ap: state.selectedAp,
          verdict,
          note: $("decision-note").value.trim(),
        }),
      });
      $("decision-note").value = "";
      const decRes = await apiFetch(`/api/runs/${state.currentRun.id}/decisions`);
      state.decisions = decRes.decisions || [];
      renderDecisions();
      showToast(`Logged ${verdict} for AP${state.selectedAp} at ${slotToTime(state.currentSlot)}.`);
    } catch (err) {
      showError("Could not save decision", err.message);
    }
  }

  function stopPlayback() {
    if (state.playTimer !== null) {
      clearInterval(state.playTimer);
      state.playTimer = null;
      $("play-btn").textContent = "Play";
      $("play-btn").setAttribute("aria-pressed", "false");
    }
  }

  function togglePlayback() {
    if (state.playTimer !== null) {
      stopPlayback();
      return;
    }
    if (!state.slotsByStrategy.smart.length) return;
    $("play-btn").textContent = "Pause";
    $("play-btn").setAttribute("aria-pressed", "true");
    state.playTimer = setInterval(() => {
      state.currentSlot = (state.currentSlot + 1) % 96;
      $("slot-slider").value = String(state.currentSlot);
      renderMapSlot();
    }, 220);
  }

  function bindEvents() {
    $("error-dismiss").addEventListener("click", hideError);
    $("run-btn").addEventListener("click", runSimulation);

    $("run-name").addEventListener("input", () => {
      state.customNameEdited = true;
    });

    const scenarioBtns = [$("scenario-normal"), $("scenario-surge")];
    scenarioBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        state.surge = btn.dataset.surge === "true";
        scenarioBtns.forEach((b) => {
          const active = b === btn;
          b.classList.toggle("is-active", active);
          b.setAttribute("aria-pressed", String(active));
        });
        if (!state.customNameEdited || $("run-name").value === "Normal day" || $("run-name").value === "Exam-night surge") {
          $("run-name").value = state.surge ? "Exam-night surge" : "Normal day";
          state.customNameEdited = false;
        }
      });
    });

    $("advanced-toggle").addEventListener("click", () => {
      const panel = $("advanced-panel");
      const expanded = !panel.hidden;
      panel.hidden = expanded;
      $("advanced-toggle").setAttribute("aria-expanded", String(!expanded));
      $("advanced-chevron").textContent = expanded ? "+" : "−";
    });

    $("reset-qos-btn").addEventListener("click", resetQosDefaults);

    syncQosControl("qos-rssi-range", "qos-rssi-num", "qos-rssi-badge", (n) => `${n.toFixed(1)} dBm`);
    syncQosControl("qos-area-range", "qos-area-num", "qos-area-badge", (n) => `${Math.round(n * 100)}%`);
    syncQosControl("qos-user-range", "qos-user-num", "qos-user-badge", (n) => `${Math.round(n * 100)}%`);
    syncQosControl("qos-util-range", "qos-util-num", "qos-util-badge", (n) => `${Math.round(n * 100)}%`);
    syncQosControl("qos-mbps-range", "qos-mbps-num", "qos-mbps-badge", (n) => `${n.toFixed(1)} Mbps`);
    syncQosControl("qos-headroom-range", "qos-headroom-num", "qos-headroom-badge", (n) => `${n.toFixed(2)}x`);

    $("past-runs").addEventListener("change", (ev) => {
      const val = Number(ev.target.value);
      if (val) loadRun(val);
    });

    $("slot-slider").addEventListener("input", (ev) => {
      stopPlayback();
      state.currentSlot = Number(ev.target.value);
      renderMapSlot();
    });

    $("play-btn").addEventListener("click", togglePlayback);
    $("accept-btn").addEventListener("click", () => submitDecision("accepted"));
    $("reject-btn").addEventListener("click", () => submitDecision("rejected"));
  }

  async function init() {
    initTheme();
    bindEvents();
    try {
      const [network, runsData] = await Promise.all([
        apiFetch("/api/network"),
        apiFetch("/api/runs"),
      ]);
      state.network = network;
      state.runs = runsData.runs || [];
      buildFloorSvg();
      populateRunSelector();
      renderMapSlot();
      renderDecisions();

      if (state.runs.length) {
        const lastId = Number(localStorage.getItem("wattwave_last_run_id"));
        const match = state.runs.find((r) => r.id === lastId) || state.runs[0];
        await loadRun(match.id);
      }
    } catch (err) {
      showError("Startup error", err.message);
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
