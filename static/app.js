(() => {
  "use strict";

  const state = {
    currentData: null,
    compareEnabled: false,
    chartMetric: "pm2_5",
    chatHistory: [],
    aiMode: "fallback",
  };

  const el = {
    demoBanner: document.getElementById("demo-banner"),
    demoBannerText: document.getElementById("demo-banner-text"),
    aiModePill: document.getElementById("ai-mode-pill"),
    compareToggleBtn: document.getElementById("compare-toggle-btn"),
    compareToggleState: document.getElementById("compare-toggle-state"),
    compareControls: document.getElementById("compare-controls"),
    compareForm: document.getElementById("compare-form"),
    compareCityA: document.getElementById("compare-city-a"),
    compareCityB: document.getElementById("compare-city-b"),
    comparisonSection: document.getElementById("comparison-section"),
    comparisonSummary: document.getElementById("comparison-summary"),
    cleanerCityBadge: document.getElementById("cleaner-city-badge"),
    comparisonCards: document.getElementById("comparison-cards"),
    comparisonCommuterRec: document.getElementById("comparison-commuter-rec"),
    citySearchForm: document.getElementById("city-search-form"),
    cityInput: document.getElementById("city-input"),
    geoBtn: document.getElementById("geo-btn"),
    quickCityBtns: document.querySelectorAll(".quick-city-btn"),
    statusAlert: document.getElementById("status-alert"),
    cityName: document.getElementById("city-name"),
    cityMeta: document.getElementById("city-meta"),
    aqiBadge: document.getElementById("aqi-badge"),
    usAqiValue: document.getElementById("us-aqi-value"),
    euAqiValue: document.getElementById("eu-aqi-value"),
    dominantPollutant: document.getElementById("dominant-pollutant"),
    observedAt: document.getElementById("observed-at"),
    healthImplication: document.getElementById("health-implication"),
    pollutantCards: document.getElementById("pollutant-cards"),
    safeWindowSummary: document.getElementById("safe-window-summary"),
    safeWindowPill: document.getElementById("safe-window-pill"),
    metricPm25Btn: document.getElementById("metric-pm25-btn"),
    metricAqiBtn: document.getElementById("metric-aqi-btn"),
    forecastTooltip: document.getElementById("forecast-tooltip"),
    forecastChartContainer: document.getElementById("forecast-chart-container"),
    profileSelect: document.getElementById("profile-select"),
    activitySelect: document.getElementById("activity-select"),
    refreshAdviceBtn: document.getElementById("refresh-advice-btn"),
    advisorModeBadge: document.getElementById("advisor-mode-badge"),
    advisorOutput: document.getElementById("advisor-output"),
    chatContextPill: document.getElementById("chat-context-pill"),
    chatMessages: document.getElementById("chat-messages"),
    chatForm: document.getElementById("chat-form"),
    chatInput: document.getElementById("chat-input"),
    clearChatBtn: document.getElementById("clear-chat-btn"),
    chatPromptChips: document.querySelectorAll(".chat-prompt-chip"),
  };

  function escapeHtml(text) {
    return String(text ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatSimpleMarkdown(text) {
    const escaped = escapeHtml(text);
    return escaped
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\n/g, "<br>");
  }

  function showAlert(message, type = "error") {
    el.statusAlert.textContent = message;
    el.statusAlert.classList.remove(
      "hidden",
      "bg-red-50",
      "text-red-900",
      "border",
      "border-red-300",
      "bg-sky-50",
      "text-sky-900",
      "border-sky-300"
    );
    if (type === "info") {
      el.statusAlert.classList.add("bg-sky-50", "text-sky-900", "border", "border-sky-300");
    } else {
      el.statusAlert.classList.add("bg-red-50", "text-red-900", "border", "border-red-300");
    }
  }

  function clearAlert() {
    el.statusAlert.classList.add("hidden");
    el.statusAlert.textContent = "";
  }

  function updateBannerAndMode(mode, bannerMessage, modelName) {
    state.aiMode = mode;
    if (mode === "gemini") {
      el.demoBanner.classList.add("hidden");
      el.aiModePill.className =
        "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-900 border border-emerald-300";
      el.aiModePill.innerHTML =
        `<span class="w-2 h-2 rounded-full bg-emerald-600" aria-hidden="true"></span>Gemini AI Active (${escapeHtml(modelName || "gemini-2.5-flash")})`;
      el.advisorModeBadge.textContent = modelName || "gemini-2.5-flash";
      el.advisorModeBadge.className =
        "px-2.5 py-1 rounded-full text-xs font-bold bg-emerald-800 text-white shrink-0";
    } else {
      if (bannerMessage) {
        el.demoBannerText.textContent = bannerMessage;
        el.demoBanner.classList.remove("hidden");
      }
      el.aiModePill.className =
        "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-950 border border-amber-400";
      el.aiModePill.innerHTML =
        '<span class="w-2 h-2 rounded-full bg-amber-600" aria-hidden="true"></span>Demo Fallback Mode';
      el.advisorModeBadge.textContent = "Demo Fallback";
      el.advisorModeBadge.className =
        "px-2.5 py-1 rounded-full text-xs font-bold bg-amber-900 text-amber-50 shrink-0";
    }
  }

  async function fetchStatus() {
    try {
      const res = await fetch("/api/status");
      if (!res.ok) return;
      const data = await res.json();
      updateBannerAndMode(data.mode, data.banner_message, data.model);
    } catch (_) {
      // Non-fatal startup check
    }
  }

  function setQuickButtonActive(cityName) {
    const normalized = (cityName || "").trim().toLowerCase();
    el.quickCityBtns.forEach((btn) => {
      const isMatch = btn.dataset.city.toLowerCase() === normalized;
      btn.setAttribute("aria-pressed", String(isMatch));
      if (isMatch) {
        btn.classList.remove("bg-white", "text-slate-800");
        btn.classList.add("bg-sky-700", "text-white", "border-sky-700");
      } else {
        btn.classList.remove("bg-sky-700", "text-white", "border-sky-700");
        btn.classList.add("bg-white", "text-slate-800");
      }
    });
  }

  function renderPollutantCards(current) {
    const specs = [
      { key: "PM2.5", val: current.pm2_5, unit: "µg/m³", guide: 15, desc: "Fine particles" },
      { key: "PM10", val: current.pm10, unit: "µg/m³", guide: 45, desc: "Coarse dust" },
      { key: "NO2", val: current.no2, unit: "µg/m³", guide: 25, desc: "Traffic gas" },
      { key: "O3", val: current.o3, unit: "µg/m³", guide: 100, desc: "Ground ozone" },
      { key: "CO", val: current.co, unit: "µg/m³", guide: 4000, desc: "Carbon monoxide" },
    ];

    el.pollutantCards.innerHTML = specs
      .map((s) => {
        const pct = Math.min(100, Math.round((s.val / (s.guide * 2)) * 100));
        const elevated = s.val > s.guide;
        const barColor = elevated ? "bg-amber-600" : "bg-sky-700";
        const statusLabel = elevated ? "Above WHO guide" : "Within WHO guide";
        return `
          <div class="rounded-xl border border-slate-200 bg-slate-50 p-3.5 space-y-2">
            <div class="flex items-center justify-between gap-2">
              <span class="text-xs font-extrabold uppercase tracking-wide text-slate-700">${s.key}</span>
              <span class="text-[11px] font-semibold ${elevated ? "text-amber-900" : "text-emerald-800"}">${statusLabel}</span>
            </div>
            <div class="flex items-baseline gap-1">
              <span class="text-2xl font-black text-slate-900 tabular-nums">${s.val}</span>
              <span class="text-xs font-medium text-slate-600">${s.unit}</span>
            </div>
            <div class="w-full h-1.5 rounded-full bg-slate-200 overflow-hidden" aria-hidden="true">
              <div class="h-full ${barColor}" style="width: ${Math.max(8, pct)}%"></div>
            </div>
            <p class="text-[11px] text-slate-600">${s.desc}</p>
          </div>
        `;
      })
      .join("");
  }

  function renderForecastChart(hourly) {
    if (!hourly || hourly.length === 0) {
      el.forecastChartContainer.innerHTML =
        '<p class="text-sm text-slate-600 py-6">No hourly forecast points available.</p>';
      return;
    }

    const metric = state.chartMetric;
    const values = hourly.map((p) => (metric === "pm2_5" ? p.pm2_5 : p.us_aqi));
    const maxVal = Math.max(...values, metric === "pm2_5" ? 30 : 80);
    const yMax = Math.ceil(maxVal * 1.18);

    const width = 760;
    const height = 240;
    const pad = { top: 22, right: 20, bottom: 38, left: 44 };
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;
    const stepX = hourly.length > 1 ? plotW / (hourly.length - 1) : plotW;

    const xFor = (i) => pad.left + i * stepX;
    const yFor = (v) => pad.top + plotH - (v / yMax) * plotH;

    // Clean window highlight band
    const cleanIndices = hourly
      .map((p, i) => (p.is_clean_window ? i : -1))
      .filter((i) => i !== -1);

    let cleanBandSvg = "";
    if (cleanIndices.length > 0) {
      const startX = Math.max(pad.left, xFor(cleanIndices[0]) - stepX * 0.45);
      const endX = Math.min(width - pad.right, xFor(cleanIndices[cleanIndices.length - 1]) + stepX * 0.45);
      cleanBandSvg = `
        <rect x="${startX.toFixed(1)}" y="${pad.top}" width="${(endX - startX).toFixed(1)}" height="${plotH}"
              fill="#10b981" fill-opacity="0.16" rx="6" />
        <text x="${((startX + endX) / 2).toFixed(1)}" y="${pad.top + 14}" text-anchor="middle"
              fill="#065f46" font-size="11" font-weight="700">Cleanest Window</text>
      `;
    }

    // Horizontal grid lines (4 steps)
    let gridSvg = "";
    for (let g = 0; g <= 4; g++) {
      const val = Math.round((yMax / 4) * g);
      const y = yFor(val);
      gridSvg += `
        <line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${width - pad.right}" y2="${y.toFixed(1)}"
              stroke="#e2e8f0" stroke-width="1" />
        <text x="${pad.left - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end"
              fill="#475569" font-size="11" font-weight="600">${val}</text>
      `;
    }

    // Polyline path & area
    const coords = hourly.map((p, i) => ({
      x: xFor(i),
      y: yFor(metric === "pm2_5" ? p.pm2_5 : p.us_aqi),
      point: p,
    }));

    const linePath = coords
      .map((c, idx) => `${idx === 0 ? "M" : "L"} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`)
      .join(" ");

    const areaPath =
      `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} ${(pad.top + plotH).toFixed(1)} ` +
      `L ${coords[0].x.toFixed(1)} ${(pad.top + plotH).toFixed(1)} Z`;

    const xLabelsSvg = coords
      .filter((_, idx) => idx % 3 === 0 || idx === coords.length - 1)
      .map(
        (c) => `
        <text x="${c.x.toFixed(1)}" y="${height - 10}" text-anchor="middle"
              fill="#334155" font-size="11" font-weight="600">${escapeHtml(c.point.label)}</text>
      `
      )
      .join("");

    const pointsSvg = coords
      .map((c, idx) => {
        const fill = c.point.is_clean_window ? "#059669" : "#0369a1";
        const label = `${c.point.label}: PM2.5 ${c.point.pm2_5} µg/m³, US AQI ${c.point.us_aqi}${
          c.point.is_clean_window ? " (Cleanest outdoor window)" : ""
        }`;
        return `
          <circle
            class="chart-point"
            data-idx="${idx}"
            cx="${c.x.toFixed(1)}"
            cy="${c.y.toFixed(1)}"
            r="${c.point.is_clean_window ? 5.5 : 4.5}"
            fill="${fill}"
            stroke="#ffffff"
            stroke-width="2"
            tabindex="0"
            role="button"
            aria-label="${escapeHtml(label)}"
          />
        `;
      })
      .join("");

    el.forecastChartContainer.innerHTML = `
      <svg viewBox="0 0 ${width} ${height}" class="w-full h-auto" role="img" aria-label="24-hour hourly air quality forecast chart">
        ${gridSvg}
        ${cleanBandSvg}
        <path d="${areaPath}" fill="#0284c7" fill-opacity="0.10" />
        <path d="${linePath}" fill="none" stroke="#0369a1" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" />
        ${xLabelsSvg}
        ${pointsSvg}
      </svg>
    `;

    el.forecastChartContainer.querySelectorAll(".chart-point").forEach((circle) => {
      const updateTip = () => {
        const pt = hourly[Number(circle.dataset.idx)];
        if (!pt) return;
        const cleanTag = pt.is_clean_window ? " · ★ Cleanest Outdoor Window" : "";
        el.forecastTooltip.textContent = `${pt.label} — PM2.5: ${pt.pm2_5} µg/m³ · PM10: ${pt.pm10} µg/m³ · US AQI: ${pt.us_aqi} · NO2: ${pt.no2} µg/m³${cleanTag}`;
      };
      circle.addEventListener("mouseenter", updateTip);
      circle.addEventListener("focus", updateTip);
      circle.addEventListener("click", updateTip);
    });
  }

  function renderDashboard(data) {
    state.currentData = data;
    const m = data.current;

    el.cityName.textContent = data.city;
    const locationParts = [data.region, data.country].filter(Boolean).join(", ");
    el.cityMeta.textContent = `${locationParts ? locationParts + " · " : ""}${data.latitude}°, ${data.longitude}° (${data.timezone})`;

    el.usAqiValue.textContent = m.us_aqi;
    el.euAqiValue.textContent = m.european_aqi ?? "--";
    el.dominantPollutant.textContent = m.dominant_pollutant;
    el.observedAt.textContent = data.observed_at ? data.observed_at.replace("T", " ") : "--";
    el.healthImplication.textContent = m.health_implication;

    el.aqiBadge.textContent = m.category;
    el.aqiBadge.className = `inline-flex items-center px-3.5 py-1.5 rounded-full text-sm font-bold shadow-sm aqi-badge-${m.severity_level}`;

    renderPollutantCards(m);

    el.safeWindowSummary.textContent = data.safe_window.summary;
    el.safeWindowPill.textContent = `${data.safe_window.start_label} – ${data.safe_window.end_label}`;

    renderForecastChart(data.hourly);

    el.chatContextPill.textContent = `Live context: ${data.city} · US AQI ${m.us_aqi} (${m.category}) · PM2.5 ${m.pm2_5} µg/m³`;
    el.compareCityA.value = data.city;
    if (el.compareCityB.value.trim().toLowerCase() === data.city.trim().toLowerCase()) {
      el.compareCityB.value = data.city.toLowerCase() === "delhi" ? "Bengaluru" : "Delhi";
    }
    setQuickButtonActive(data.city);
  }

  async function fetchAdvisor() {
    if (!state.currentData) return;
    el.refreshAdviceBtn.disabled = true;
    el.refreshAdviceBtn.textContent = "Analyzing live pollutants...";
    el.advisorOutput.innerHTML = '<p class="text-sm text-slate-600">Generating tailored advice...</p>';

    try {
      const payload = {
        city: state.currentData.city,
        profile: el.profileSelect.value,
        activity: el.activitySelect.value,
        air_quality: state.currentData,
      };
      const res = await fetch("/api/advisor", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to generate health advice.");
      }
      const advice = await res.json();
      updateBannerAndMode(advice.mode, advice.banner_message, advice.model);

      const bullets = (advice.recommendations || [])
        .map((item) => `<li class="flex items-start gap-2"><span class="text-sky-700 font-bold" aria-hidden="true">•</span><span>${escapeHtml(item)}</span></li>`)
        .join("");

      el.advisorOutput.innerHTML = `
        <div class="flex flex-wrap items-center justify-between gap-2">
          <span class="px-2.5 py-0.5 rounded-md text-xs font-bold bg-slate-900 text-white">${escapeHtml(advice.risk_level)}</span>
          <span class="text-xs font-semibold text-slate-600">${escapeHtml(advice.profile)} · ${escapeHtml(advice.activity)}</span>
        </div>
        <h3 class="text-base font-bold text-slate-900">${escapeHtml(advice.headline)}</h3>
        <ul class="space-y-2 text-sm text-slate-800">${bullets}</ul>
        <div class="grid grid-cols-1 gap-2 pt-2 border-t border-slate-200 text-xs">
          <p class="text-emerald-950 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2">
            <strong>Best Window:</strong> ${escapeHtml(advice.best_time_window)}
          </p>
          <p class="text-slate-800 bg-white border border-slate-200 rounded-lg px-3 py-2">
            <strong>Mask &amp; Ventilation:</strong> ${escapeHtml(advice.mask_and_ventilation_tip)}
          </p>
        </div>
      `;
    } catch (err) {
      el.advisorOutput.innerHTML = `<p class="text-sm text-red-800 font-medium">${escapeHtml(err.message)}</p>`;
    } finally {
      el.refreshAdviceBtn.disabled = false;
      el.refreshAdviceBtn.textContent = "Generate Personalized Advice";
    }
  }

  async function loadCityAirQuality(city) {
    clearAlert();
    try {
      const res = await fetch(`/api/air-quality?city=${encodeURIComponent(city)}`);
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Could not fetch air quality for ${city}.`);
      }
      const data = await res.json();
      el.cityInput.value = data.city;
      renderDashboard(data);
      await fetchAdvisor();
      if (state.compareEnabled) {
        await runComparison(data.city, el.compareCityB.value.trim() || "Delhi");
      }
    } catch (err) {
      showAlert(err.message, "error");
    }
  }

  async function loadCoordsAirQuality(lat, lon) {
    clearAlert();
    showAlert("Fetching air quality for your GPS coordinates...", "info");
    try {
      const res = await fetch(`/api/air-quality?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`);
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Could not fetch air quality for your location.");
      }
      const data = await res.json();
      clearAlert();
      el.cityInput.value = data.city;
      renderDashboard(data);
      await fetchAdvisor();
    } catch (err) {
      showAlert(err.message, "error");
    }
  }

  async function runComparison(cityA, cityB) {
    clearAlert();
    try {
      const res = await fetch(
        `/api/compare?city_a=${encodeURIComponent(cityA)}&city_b=${encodeURIComponent(cityB)}`
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "City comparison failed.");
      }
      const cmp = await res.json();
      el.comparisonSection.classList.remove("hidden");
      el.comparisonSummary.textContent = cmp.comparison_summary;
      el.cleanerCityBadge.textContent = `Cleaner Air: ${cmp.cleaner_city}`;
      el.comparisonCommuterRec.textContent = cmp.commuter_recommendation;

      const cities = [cmp.city_a, cmp.city_b];
      el.comparisonCards.innerHTML = cities
        .map((c, idx) => {
          const m = c.current;
          const isWinner = cmp.cleaner_city === c.city;
          return `
            <div class="rounded-xl border ${isWinner ? "border-emerald-400 bg-emerald-50/40" : "border-slate-200 bg-slate-50"} p-4 space-y-3">
              <div class="flex items-start justify-between gap-2">
                <div>
                  <span class="text-[11px] font-bold uppercase tracking-wider text-slate-600">City ${idx === 0 ? "A" : "B"}</span>
                  <h3 class="text-lg font-extrabold text-slate-900">${escapeHtml(c.city)}</h3>
                  <p class="text-xs text-slate-600">${escapeHtml([c.region, c.country].filter(Boolean).join(", "))}</p>
                </div>
                <span class="px-2.5 py-1 rounded-full text-xs font-bold aqi-badge-${m.severity_level}">
                  US AQI ${m.us_aqi} · ${escapeHtml(m.category)}
                </span>
              </div>
              <dl class="grid grid-cols-3 gap-2 text-xs">
                <div class="bg-white border border-slate-200 rounded-lg p-2">
                  <dt class="text-slate-600 font-semibold">PM2.5</dt>
                  <dd class="text-sm font-bold text-slate-900">${m.pm2_5} µg/m³</dd>
                </div>
                <div class="bg-white border border-slate-200 rounded-lg p-2">
                  <dt class="text-slate-600 font-semibold">PM10</dt>
                  <dd class="text-sm font-bold text-slate-900">${m.pm10} µg/m³</dd>
                </div>
                <div class="bg-white border border-slate-200 rounded-lg p-2">
                  <dt class="text-slate-600 font-semibold">NO2</dt>
                  <dd class="text-sm font-bold text-slate-900">${m.no2} µg/m³</dd>
                </div>
              </dl>
              <p class="text-xs text-slate-700">
                <strong>Safe Window:</strong> ${escapeHtml(c.safe_window.start_label)}–${escapeHtml(c.safe_window.end_label)} (avg PM2.5 ${c.safe_window.avg_pm2_5} µg/m³)
              </p>
            </div>
          `;
        })
        .join("");
    } catch (err) {
      showAlert(err.message, "error");
    }
  }

  function appendChatBubble(role, text, metaLabel = "") {
    const wrapper = document.createElement("div");
    if (role === "user") {
      wrapper.className = "ml-auto max-w-[85%] bg-sky-700 text-white rounded-2xl rounded-br-sm px-3.5 py-2.5 text-sm shadow-sm";
      wrapper.textContent = text;
    } else {
      wrapper.className = "mr-auto max-w-[92%] bg-white border border-slate-200 text-slate-900 rounded-2xl rounded-bl-sm px-3.5 py-2.5 text-sm shadow-sm space-y-1";
      const header = metaLabel
        ? `<p class="text-[11px] font-bold uppercase tracking-wide text-slate-500">${escapeHtml(metaLabel)}</p>`
        : "";
      wrapper.innerHTML = `${header}<div>${formatSimpleMarkdown(text)}</div>`;
    }
    el.chatMessages.appendChild(wrapper);
    el.chatMessages.scrollTop = el.chatMessages.scrollHeight;
  }

  async function sendChatQuestion(question) {
    if (!state.currentData || !question.trim()) return;
    const cleanQ = question.trim();
    appendChatBubble("user", cleanQ);
    el.chatInput.value = "";

    const thinkingNode = document.createElement("div");
    thinkingNode.className = "text-xs text-slate-600 italic px-2";
    thinkingNode.textContent = `Consulting AI with ${state.currentData.city} live readings...`;
    el.chatMessages.appendChild(thinkingNode);
    el.chatMessages.scrollTop = el.chatMessages.scrollHeight;

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          city: state.currentData.city,
          question: cleanQ,
          profile: el.profileSelect.value,
          activity: el.activitySelect.value,
          history: state.chatHistory,
          air_quality: state.currentData,
        }),
      });
      thinkingNode.remove();
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Chat request failed.");
      }
      const reply = await res.json();
      updateBannerAndMode(reply.mode, reply.banner_message, reply.model);

      state.chatHistory.push({ role: "user", text: cleanQ });
      state.chatHistory.push({ role: "assistant", text: reply.answer });

      const label = `${reply.mode === "gemini" ? escapeHtml(reply.model || "Gemini AI") : "Fallback Advisor"} · ${reply.city}`;
      appendChatBubble("assistant", reply.answer, label);
    } catch (err) {
      thinkingNode.remove();
      appendChatBubble("assistant", `Error: ${err.message}`, "System");
    }
  }

  // Event listeners
  el.citySearchForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const city = el.cityInput.value.trim();
    if (city) loadCityAirQuality(city);
  });

  el.quickCityBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const city = btn.dataset.city;
      el.cityInput.value = city;
      loadCityAirQuality(city);
    });
  });

  el.geoBtn.addEventListener("click", () => {
    if (!navigator.geolocation) {
      showAlert("Geolocation is not supported by this browser.", "error");
      return;
    }
    el.geoBtn.disabled = true;
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        el.geoBtn.disabled = false;
        loadCoordsAirQuality(pos.coords.latitude, pos.coords.longitude);
      },
      (geoErr) => {
        el.geoBtn.disabled = false;
        showAlert(`Location access denied or unavailable (${geoErr.message}).`, "error");
      },
      { timeout: 10000 }
    );
  });

  el.compareToggleBtn.addEventListener("click", () => {
    state.compareEnabled = !state.compareEnabled;
    el.compareToggleBtn.setAttribute("aria-checked", String(state.compareEnabled));
    el.compareToggleState.textContent = state.compareEnabled ? "ON" : "OFF";

    if (state.compareEnabled) {
      el.compareToggleState.className = "px-2 py-0.5 rounded text-xs font-bold bg-sky-700 text-white";
      el.compareControls.classList.remove("hidden");
      const a = el.compareCityA.value.trim() || (state.currentData ? state.currentData.city : "Madurai");
      const b = el.compareCityB.value.trim() || "Delhi";
      runComparison(a, b);
    } else {
      el.compareToggleState.className = "px-2 py-0.5 rounded text-xs font-bold bg-slate-200 text-slate-800";
      el.compareControls.classList.add("hidden");
      el.comparisonSection.classList.add("hidden");
    }
  });

  el.compareForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const a = el.compareCityA.value.trim();
    const b = el.compareCityB.value.trim();
    if (a && b) runComparison(a, b);
  });

  el.metricPm25Btn.addEventListener("click", () => {
    state.chartMetric = "pm2_5";
    el.metricPm25Btn.setAttribute("aria-pressed", "true");
    el.metricAqiBtn.setAttribute("aria-pressed", "false");
    el.metricPm25Btn.className = "px-3 py-1.5 rounded-md text-xs font-bold bg-white text-slate-900 shadow-sm";
    el.metricAqiBtn.className = "px-3 py-1.5 rounded-md text-xs font-bold text-slate-700 hover:text-slate-900";
    if (state.currentData) renderForecastChart(state.currentData.hourly);
  });

  el.metricAqiBtn.addEventListener("click", () => {
    state.chartMetric = "us_aqi";
    el.metricAqiBtn.setAttribute("aria-pressed", "true");
    el.metricPm25Btn.setAttribute("aria-pressed", "false");
    el.metricAqiBtn.className = "px-3 py-1.5 rounded-md text-xs font-bold bg-white text-slate-900 shadow-sm";
    el.metricPm25Btn.className = "px-3 py-1.5 rounded-md text-xs font-bold text-slate-700 hover:text-slate-900";
    if (state.currentData) renderForecastChart(state.currentData.hourly);
  });

  el.refreshAdviceBtn.addEventListener("click", fetchAdvisor);
  el.profileSelect.addEventListener("change", fetchAdvisor);
  el.activitySelect.addEventListener("change", fetchAdvisor);

  el.chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    sendChatQuestion(el.chatInput.value);
  });

  el.chatPromptChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      sendChatQuestion(chip.textContent.trim());
    });
  });

  el.clearChatBtn.addEventListener("click", () => {
    state.chatHistory = [];
    el.chatMessages.innerHTML =
      '<div class="text-sm text-slate-700 bg-white border border-slate-200 rounded-xl p-3">Chat cleared. Ask a new question about the selected city\'s live air quality.</div>';
  });

  // Boot sequence: check AI status & default to Madurai
  (async function init() {
    await fetchStatus();
    await loadCityAirQuality("Madurai");
  })();
})();
