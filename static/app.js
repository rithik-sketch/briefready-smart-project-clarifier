(() => {
  "use strict";

  const state = {
    projects: [],
    activeProject: null,
    aiMode: "demo",
  };

  const $ = (id) => document.getElementById(id);

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function toast(msg) {
    const t = $("toast");
    t.textContent = msg;
    t.classList.remove("hidden");
    setTimeout(() => t.classList.add("hidden"), 3200);
  }

  function showLanding() {
    $("landing-view").classList.remove("hidden");
    $("workspace-view").classList.add("hidden");
  }

  function showWorkspace(page = "dashboard") {
    $("landing-view").classList.add("hidden");
    $("workspace-view").classList.remove("hidden");
    switchPage(page);
  }

  function switchPage(page) {
    document.querySelectorAll("[id^='page-']").forEach((el) => el.classList.add("hidden"));
    const target = $(`page-${page}`);
    if (target) target.classList.remove("hidden");

    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.page === page);
    });
  }

  async function loadStatus() {
    try {
      const res = await fetch("/api/status");
      const data = await res.json();
      state.aiMode = data.mode;
      const label = data.mode === "gemini" ? `Gemini AI (${data.model})` : "Demo Mode (No API Key)";
      $("landing-ai-badge").textContent = label;
      $("ws-ai-status").textContent = label;
      if (data.mode !== "gemini") {
        $("demo-banner").classList.remove("hidden");
      } else {
        $("demo-banner").classList.add("hidden");
      }
    } catch (_) {}
  }

  async function loadProjects() {
    const search = $("dash-search").value.trim();
    const status = $("dash-filter").value;
    const res = await fetch(`/api/projects?search=${encodeURIComponent(search)}&status=${encodeURIComponent(status)}`);
    const data = await res.json();
    state.projects = data.projects || [];
    renderDashboard();
    renderHistory();
  }

  function renderDashboard() {
    const list = state.projects;
    $("stat-projects").textContent = list.length;

    let confirmed = 0;
    let unresolved = 0;
    let completed = 0;
    list.forEach((p) => {
      confirmed += (p.analysis?.confirmed_requirements || []).length;
      unresolved += (p.analysis?.unclear_requirements || []).length + (p.analysis?.missing_requirements || []).length;
      completed += (p.deliverables || []).filter((d) => d.completed).length;
    });

    $("stat-confirmed").textContent = confirmed;
    $("stat-unresolved").textContent = unresolved;
    $("stat-completed").textContent = completed;

    const container = $("dash-projects-list");
    if (!list.length) {
      container.innerHTML = '<p class="text-sm text-slate-400 py-4">No projects yet. Click "+ New Project Analysis" to start.</p>';
      return;
    }

    container.innerHTML = list.map((p) => `
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 rounded-xl bg-slate-900/60 border border-slate-800">
        <div>
          <h4 class="font-bold text-white">${esc(p.title)}</h4>
          <p class="text-xs text-slate-400 mt-0.5">Updated: ${esc(p.updated_at)} · Status: <span class="text-cyan-300">${esc(p.status)}</span> · Mode: ${esc(p.mode)}</p>
        </div>
        <div class="flex gap-2">
          <button class="btn-secondary text-xs py-1.5 px-3" onclick="window.brOpenProject(${p.id})">Open</button>
          <button class="btn-danger text-xs" onclick="window.brDeleteProject(${p.id})">Delete</button>
        </div>
      </div>
    `).join("");
  }

  function renderHistory() {
    const container = $("history-list");
    if (!state.projects.length) {
      container.innerHTML = '<div class="glass-card p-6 text-sm text-slate-400">No saved projects in SQLite history yet.</div>';
      return;
    }
    container.innerHTML = state.projects.map((p) => `
      <div class="glass-card p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h4 class="font-bold text-lg">${esc(p.title)}</h4>
          <p class="text-xs text-slate-300 mt-1 line-clamp-2">${esc(p.client_request)}</p>
          <p class="text-xs text-slate-400 mt-1">Created: ${esc(p.created_at)} · Updated: ${esc(p.updated_at)}</p>
        </div>
        <div class="flex gap-2 shrink-0">
          <button class="btn-primary text-xs" onclick="window.brOpenProject(${p.id})">Open Project</button>
          <button class="btn-danger text-xs" onclick="window.brDeleteProject(${p.id})">Delete</button>
        </div>
      </div>
    `).join("");
  }

  function setActiveProject(proj) {
    state.activeProject = proj;
    $("active-project-label").textContent = proj ? proj.title : "None selected";
    if (!proj) return;
    renderResults();
    renderQuestions();
    renderBrief();
    renderDeliverables();
  }

  function renderResults() {
    const p = state.activeProject;
    if (!p) return;
    const a = p.analysis || {};
    const conf = a.confidence || {};

    $("results-subtitle").textContent = `Project: ${p.title} (${p.mode === "gemini" ? "Live Gemini AI" : "Demo Mode"})`;
    $("conf-percent").textContent = `${conf.completeness_percent ?? 0}%`;
    $("conf-bar").style.width = `${conf.completeness_percent ?? 0}%`;
    $("conf-supported").textContent = conf.evidence_supported_count ?? 0;
    $("conf-unclear").textContent = conf.unclear_count ?? 0;
    $("conf-missing").textContent = conf.missing_count ?? 0;
    $("conf-manual").textContent = conf.manual_verification_count ?? 0;
    $("conf-disclaimer").textContent = conf.disclaimer || "";

    $("list-confirmed").innerHTML = (a.confirmed_requirements || []).map((c) => `
      <div class="p-3 rounded-xl bg-emerald-950/30 border border-emerald-500/30">
        <p class="font-semibold text-emerald-200">${esc(c.requirement)}</p>
        <p class="text-xs text-slate-300 mt-1 italic">Quote: "${esc(c.supporting_phrase)}"</p>
        <span class="badge badge-confirmed mt-2">${esc(c.verification_status)}</span>
      </div>
    `).join("") || '<p class="text-slate-400">None</p>';

    $("list-unclear").innerHTML = (a.unclear_requirements || []).map((u) => `
      <div class="p-3 rounded-xl bg-amber-950/30 border border-amber-500/30">
        <p class="font-semibold text-amber-200">${esc(u.requirement)}</p>
        <p class="text-xs text-slate-300 mt-1">${esc(u.reason || "")}</p>
        <p class="text-xs text-slate-400 mt-1 italic">Quote: "${esc(u.supporting_phrase)}"</p>
      </div>
    `).join("") || '<p class="text-slate-400">None</p>';

    $("list-missing").innerHTML = (a.missing_requirements || []).map((m) => `
      <div class="p-3 rounded-xl bg-rose-950/30 border border-rose-500/30">
        <p class="font-semibold text-rose-200">${esc(m.requirement)}</p>
        <p class="text-xs text-slate-300 mt-1">${esc(m.impact || "")}</p>
      </div>
    `).join("") || '<p class="text-slate-400">None</p>';

    $("evidence-tbody").innerHTML = (a.evidence || []).map((ev) => `
      <tr>
        <td class="py-2.5 pr-3 font-medium">${esc(ev.requirement)}</td>
        <td class="py-2.5 pr-3 italic text-slate-300">"${esc(ev.original_phrase)}"</td>
        <td class="py-2.5 pr-3"><span class="badge ${ev.classification === "Confirmed" ? "badge-confirmed" : "badge-unclear"}">${esc(ev.classification)}</span></td>
        <td class="py-2.5 pr-3 text-slate-300">${esc(ev.explanation)}</td>
        <td class="py-2.5"><span class="badge badge-info">${esc(ev.verification_status)}</span></td>
      </tr>
    `).join("") || '<tr><td colspan="5" class="py-4 text-slate-400">No evidence rows.</td></tr>';
  }

  function renderQuestions() {
    const p = state.activeProject;
    if (!p) return;
    const qs = p.questions || [];
    const container = $("questions-list");
    if (!qs.length) {
      container.innerHTML = '<div class="glass-card p-6 text-sm text-slate-400">No questions generated.</div>';
      return;
    }
    container.innerHTML = qs.map((q, idx) => {
      const badgeCls = q.priority === "High" ? "badge-missing" : (q.priority === "Medium" ? "badge-unclear" : "badge-info");
      return `
        <div class="glass-card p-4 space-y-2.5">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <span class="badge ${badgeCls}">${esc(q.priority)} Priority</span>
            <div class="flex gap-2">
              <button class="btn-secondary text-xs py-1 px-2.5" onclick="window.brCopyQuestion(${idx})">Copy</button>
              <button class="btn-secondary text-xs py-1 px-2.5" onclick="window.brToggleQuestion(${idx})">${q.answered ? "✓ Answered" : "Mark Answered"}</button>
            </div>
          </div>
          <input type="text" class="input-dark text-sm font-semibold" value="${esc(q.question)}" onchange="window.brEditQuestion(${idx}, this.value)" />
          <p class="text-xs text-slate-400">${esc(q.reason || "")}</p>
        </div>
      `;
    }).join("");
  }

  function renderBrief() {
    const p = state.activeProject;
    if (!p) return;
    const b = p.brief || {};
    $("brief-title").value = b.project_title || p.title;
    $("brief-overview").value = b.project_overview || "To be confirmed";
    $("brief-constraints").value = b.technical_constraints || "To be confirmed";
    $("brief-timeline").value = b.timeline || "To be confirmed";
    $("brief-responsibilities").value = b.responsibilities || "To be confirmed";
    $("brief-confirmed").value = (b.confirmed_requirements || []).join("\n");
    $("brief-pending").value = (b.pending_decisions || []).join("\n");
  }

  function renderDeliverables() {
    const p = state.activeProject;
    if (!p) return;
    const list = p.deliverables || [];
    $("deliverables-list").innerHTML = list.map((d, idx) => `
      <div class="flex items-center justify-between gap-3 p-3 rounded-xl bg-slate-900/60 border border-slate-800">
        <label class="flex items-center gap-3 cursor-pointer flex-1">
          <input type="checkbox" ${d.completed ? "checked" : ""} onchange="window.brToggleDeliverable(${idx})" />
          <span class="${d.completed ? "line-through text-slate-500" : "text-slate-100"} text-sm font-medium">${esc(d.title)}</span>
        </label>
        <button class="btn-danger text-xs" onclick="window.brDeleteDeliverable(${idx})">Delete</button>
      </div>
    `).join("") || '<p class="text-sm text-slate-400">No deliverables yet.</p>';
  }

  async function saveActiveProjectUpdates(updates) {
    if (!state.activeProject) return;
    const res = await fetch(`/api/projects/${state.activeProject.id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(updates),
    });
    if (res.ok) {
      const data = await res.json();
      state.activeProject = data.project;
      await loadProjects();
    }
  }

  // Global handlers for inline onclicks
  window.brOpenProject = async (id) => {
    const res = await fetch(`/api/projects/${id}`);
    if (!res.ok) return toast("Project not found.");
    const data = await res.json();
    setActiveProject(data.project);
    switchPage("results");
  };

  window.brDeleteProject = async (id) => {
    const res = await fetch(`/api/projects/${id}`, { method: "DELETE" });
    if (res.ok) {
      if (state.activeProject?.id === id) setActiveProject(null);
      await loadProjects();
      toast("Project deleted.");
    }
  };

  window.brCopyQuestion = (idx) => {
    const q = state.activeProject?.questions?.[idx];
    if (!q) return;
    navigator.clipboard.writeText(q.question);
    toast("Question copied.");
  };

  window.brToggleQuestion = async (idx) => {
    const qs = state.activeProject.questions;
    qs[idx].answered = !qs[idx].answered;
    await saveActiveProjectUpdates({ questions: qs });
    renderQuestions();
    toast("Question status updated.");
  };

  window.brEditQuestion = async (idx, val) => {
    const qs = state.activeProject.questions;
    qs[idx].question = val;
    await saveActiveProjectUpdates({ questions: qs });
    toast("Question updated.");
  };

  window.brToggleDeliverable = async (idx) => {
    const dels = state.activeProject.deliverables;
    dels[idx].completed = !dels[idx].completed;
    await saveActiveProjectUpdates({ deliverables: dels });
    renderDeliverables();
  };

  window.brDeleteDeliverable = async (idx) => {
    const dels = state.activeProject.deliverables;
    dels.splice(idx, 1);
    await saveActiveProjectUpdates({ deliverables: dels });
    renderDeliverables();
    toast("Deliverable removed.");
  };

  // Event listeners
  $("landing-open-workspace").addEventListener("click", () => showWorkspace("dashboard"));
  $("hero-analyse-btn").addEventListener("click", () => showWorkspace("new-analysis"));
  $("hero-demo-btn").addEventListener("click", () => {
    showWorkspace("new-analysis");
    $("example-btn").click();
  });
  $("back-to-landing").addEventListener("click", showLanding);
  $("dash-new-btn").addEventListener("click", () => switchPage("new-analysis"));
  $("goto-questions-btn").addEventListener("click", () => switchPage("questions"));

  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchPage(btn.dataset.page));
  });

  $("dash-search").addEventListener("input", loadProjects);
  $("dash-filter").addEventListener("change", loadProjects);

  $("example-btn").addEventListener("click", () => {
    $("req-title").value = "Modern Shopping Website";
    $("req-text").value = "Build a modern shopping website as soon as possible with payment facilities.";
  });

  $("clear-req-btn").addEventListener("click", () => {
    $("req-title").value = "";
    $("req-text").value = "";
  });

  $("analyse-btn").addEventListener("click", async () => {
    const title = $("req-title").value.trim() || "Untitled Project";
    const client_request = $("req-text").value.trim();
    if (!client_request) return toast("Please paste a client request first.");

    $("analyse-spinner").classList.remove("hidden");
    $("analyse-btn").disabled = true;
    $("analyse-btn").setAttribute("aria-busy", "true");
    $("analyse-button-label").textContent = "Analysing request...";
    try {
      const res = await fetch("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title, client_request, save: true }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Analysis failed.");
      setActiveProject(data.project);
      await loadProjects();
      switchPage("results");
      toast(data.mode === "gemini" ? "Live Gemini analysis complete!" : "Demo Mode analysis complete!");
    } catch (err) {
      toast(err.message);
    } finally {
      $("analyse-spinner").classList.add("hidden");
      $("analyse-btn").disabled = false;
      $("analyse-btn").setAttribute("aria-busy", "false");
      $("analyse-button-label").textContent = "Analyse Request";
    }
  });

  $("copy-all-questions-btn").addEventListener("click", () => {
    const qs = state.activeProject?.questions || [];
    if (!qs.length) return;
    const text = qs.map((q) => `[${q.priority}] ${q.question}`).join("\n");
    navigator.clipboard.writeText(text);
    toast("All questions copied to clipboard.");
  });

  $("save-brief-btn").addEventListener("click", async () => {
    if (!state.activeProject) return toast("No active project.");
    const brief = {
      ...state.activeProject.brief,
      project_title: $("brief-title").value.trim(),
      project_overview: $("brief-overview").value.trim(),
      technical_constraints: $("brief-constraints").value.trim(),
      timeline: $("brief-timeline").value.trim(),
      responsibilities: $("brief-responsibilities").value.trim(),
      confirmed_requirements: $("brief-confirmed").value.split("\n").map((s) => s.trim()).filter(Boolean),
      pending_decisions: $("brief-pending").value.split("\n").map((s) => s.trim()).filter(Boolean),
    };
    await saveActiveProjectUpdates({ title: brief.project_title, brief, status: "Ready" });
    toast("Brief saved to SQLite.");
  });

  $("copy-brief-btn").addEventListener("click", () => {
    const text = [
      `PROJECT BRIEF: ${$("brief-title").value}`,
      `\nOVERVIEW:\n${$("brief-overview").value}`,
      `\nCONFIRMED REQUIREMENTS:\n${$("brief-confirmed").value}`,
      `\nTECHNICAL CONSTRAINTS: ${$("brief-constraints").value}`,
      `TIMELINE: ${$("brief-timeline").value}`,
      `RESPONSIBILITIES: ${$("brief-responsibilities").value}`,
      `\nPENDING DECISIONS:\n${$("brief-pending").value}`,
    ].join("\n");
    navigator.clipboard.writeText(text);
    toast("Project brief copied.");
  });

  $("export-pdf-btn").addEventListener("click", async () => {
    if (!state.activeProject) return toast("No active project.");

    const confirmed = $("brief-confirmed").value
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);
    const pending = $("brief-pending").value
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);
    const brief = {
      ...state.activeProject.brief,
      project_title: $("brief-title").value.trim(),
      project_overview: $("brief-overview").value.trim(),
      technical_constraints: $("brief-constraints").value.trim(),
      timeline: $("brief-timeline").value.trim(),
      responsibilities: $("brief-responsibilities").value.trim(),
      confirmed_requirements: confirmed,
      pending_decisions: pending,
    };

    try {
      const res = await fetch(`/api/projects/${state.activeProject.id}/pdf`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ brief }),
      });
      if (!res.ok) {
        const data = await res.json();
        throw new Error(data.error || "PDF export failed.");
      }

      const blob = await res.blob();
      const disposition = res.headers.get("Content-Disposition") || "";
      const filenameMatch = disposition.match(/filename="?([^";]+)"?/i);
      const filename = filenameMatch ? filenameMatch[1] : "BriefReady Project.pdf";
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      toast("PDF downloaded.");
    } catch (err) {
      toast(err.message);
    }
  });

  $("add-deliverable-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.activeProject) return toast("No active project.");
    const title = $("new-deliverable-input").value.trim();
    if (!title) return;
    const dels = state.activeProject.deliverables || [];
    dels.push({ id: `del-${Date.now()}`, title, based_on: "Manual entry", completed: false });
    $("new-deliverable-input").value = "";
    await saveActiveProjectUpdates({ deliverables: dels });
    renderDeliverables();
    toast("Deliverable added.");
  });

  // Init
  loadStatus();
  loadProjects();
})();
