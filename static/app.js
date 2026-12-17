const PAGE_SIZE = 10;
let currentOffset = 0;
let lastTotal = 0;
const $ = (id) => document.getElementById(id);

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
}

function formatNumber(value) {
  return new Intl.NumberFormat("ru-RU").format(value ?? 0);
}

function money(job) {
  if (job.salary_from == null && job.salary_to == null) return '<span class="salary-muted">Не указана</span>';
  const amount = [job.salary_from, job.salary_to].filter((x) => x != null).map(formatNumber).join("–");
  return `<span class="salary">${amount} ${escapeHtml(job.currency || "")}</span>`;
}

function showToast(message) {
  const toast = $("toast");
  toast.textContent = message;
  toast.classList.add("show");
  window.setTimeout(() => toast.classList.remove("show"), 3600);
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let detail = `Ошибка ${response.status}`;
    try { detail = (await response.json()).detail || detail; } catch (_) { /* keep status */ }
    throw new Error(detail);
  }
  return response.json();
}

async function loadAnalytics() {
  const data = await requestJson("/api/analytics");
  $("stat-vacancies").textContent = formatNumber(data.vacancies);
  $("chart-week-count").textContent = formatNumber((data.last_7_days || []).reduce((total, day) => total + day.count, 0));
  $("stat-remote").textContent = formatNumber(data.remote);
  $("remote-share").textContent = data.vacancies ? `${Math.round(data.remote / data.vacancies * 100)}%` : "0%";
  $("stat-salary").textContent = data.rub_salary_average == null ? "—" : `${formatNumber(Math.round(data.rub_salary_average))} ₽`;
  const top = data.top_skills[0];
  $("stat-skill").textContent = top?.[0] || "—";
  $("skill-count").textContent = top ? `${top[1]} упоминаний` : "Загрузите вакансии для анализа";
  const max = Math.max(1, ...(data.top_skills || []).map(([, count]) => count));
  $("skills-list").innerHTML = data.top_skills.length ? data.top_skills.map(([skill, count]) => `
    <div class="skill-row"><span class="skill-name">${escapeHtml(skill)}</span><div class="skill-bar"><span style="width:${Math.max(4, count / max * 100)}%"></span></div><span class="skill-count">${count}</span></div>`).join("") : '<div class="empty-state">Пока нет данных о навыках.</div>';
  const labels = { "hh.ru": "Вакансии России", remoteok: "Удалённые вакансии", demo: "Пример для демонстрации" };
  const logos = { "hh.ru": "hh", remoteok: "r", demo: "✳" };
  const sources = Object.entries(data.by_source || {}).sort((a, b) => b[1] - a[1]);
  $("sources-list").innerHTML = sources.length ? sources.map(([source, count]) => {
    const sourceClass = source === "hh.ru" ? "hh" : source === "remoteok" ? "remote" : "demo";
    return `<div class="source-row"><div class="source-left"><span class="source-logo ${sourceClass}">${logos[source] || "•"}</span><div><div class="source-name">${escapeHtml(source)}</div><div class="source-kind">${labels[source] || "Источник вакансий"}</div></div></div><span class="source-count">${formatNumber(count)}</span></div>`;
  }).join("") : '<div class="empty-state">Источники появятся после загрузки данных.</div>';
  const days = data.last_7_days || [];
  const counts = days.map((item) => item.count);
  const peak = Math.max(1, ...counts);
  const points = counts.map((count, index) => {
    const x = days.length < 2 ? 180 : index * 360 / (days.length - 1);
    const y = 96 - count / peak * 76;
    return [x, y];
  });
  const line = points.map(([x, y], index) => `${index ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
  $("chart-line").setAttribute("d", line);
  $("chart-area").setAttribute("d", points.length ? `${line} L360 112 L0 112 Z` : "");
  $("chart-days").innerHTML = days.map(({ day }) => {
    const label = new Date(`${day}T12:00:00`).toLocaleDateString("ru-RU", { weekday: "short" }).replace(".", "").toUpperCase();
    return `<span title="${escapeHtml(day)}">${escapeHtml(label)}</span>`;
  }).join("");
}

function readFilters() {
  const params = new URLSearchParams({ limit: PAGE_SIZE, offset: currentOffset });
  [["q", "filter-q"], ["location", "filter-location"], ["skill", "filter-skill"], ["source", "filter-source"]].forEach(([key, id]) => {
    const value = $(id).value.trim();
    if (value) params.set(key, value);
  });
  return params;
}

async function loadJobs() {
  const data = await requestJson(`/api/jobs?${readFilters()}`);
  lastTotal = data.total;
  $("jobs-count").textContent = `${formatNumber(data.total)} вакансий найдено`;
  $("page-label").textContent = `Страница ${Math.floor(currentOffset / PAGE_SIZE) + 1}`;
  $("prev-page").disabled = currentOffset === 0;
  $("next-page").disabled = currentOffset + PAGE_SIZE >= lastTotal;
  if (!data.items.length) {
    $("jobs-body").innerHTML = '<tr><td colspan="6" class="empty-state">Ничего не найдено. Загрузите демо-данные или измените фильтры.</td></tr>';
    return;
  }
  $("jobs-body").innerHTML = data.items.map((job) => {
    const sourceClass = job.source === "hh.ru" ? "hh" : job.source === "remoteok" ? "remoteok" : "demo";
    const tags = (job.tags || []).slice(0, 3).map((tag) => `<span class="tag-chip">${escapeHtml(tag)}</span>`).join("") || '<span class="salary-muted">—</span>';
    return `<tr>
      <td><div class="job-title">${escapeHtml(job.title)}</div><div class="job-company">${escapeHtml(job.company)}</div></td>
      <td>${escapeHtml(job.location)}${job.remote ? '<div class="job-company">Удалённо</div>' : ""}</td>
      <td><div class="job-tags">${tags}</div></td>
      <td>${money(job)}</td>
      <td><span class="source-chip ${sourceClass}">${escapeHtml(job.source)}</span></td>
      <td><a class="open-link" href="${escapeHtml(job.url)}" target="_blank" rel="noopener noreferrer" aria-label="Открыть вакансию">↗</a></td>
    </tr>`;
  }).join("");
}

async function loadRuns() {
  const runs = await requestJson("/api/etl/runs?limit=6");
  if (!runs.length) {
    $("runs-list").innerHTML = '<div class="empty-state">Здесь появятся результаты запуска ETL.</div>';
    return;
  }
  const names = { success: "Успешно", partial: "Частично", failed: "Ошибка", running: "Выполняется" };
  $("runs-list").innerHTML = runs.map((run) => {
    const date = run.started_at ? new Date(run.started_at).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" }) : "";
    const summary = `${run.inserted} добавлено · ${run.updated} обновлено · ${run.errors} ошибок`;
    return `<div class="run-row"><div class="run-main"><div class="run-title">Запуск #${run.id} · ${summary}</div><div class="run-message">${escapeHtml(run.message || "")}</div></div><div class="run-meta"><div class="run-status ${escapeHtml(run.status)}">${names[run.status] || escapeHtml(run.status)}</div><div class="run-date">${escapeHtml(date)}</div></div></div>`;
  }).join("");
}

async function refreshAll() {
  try { await Promise.all([loadAnalytics(), loadJobs(), loadRuns()]); }
  catch (error) { showToast(`Не удалось загрузить данные: ${error.message}`); }
}

async function runAction(button, endpoint, message) {
  button.disabled = true;
  const original = button.innerHTML;
  button.innerHTML = "Выполняется…";
  try {
    const result = await requestJson(endpoint, { method: "POST" });
    showToast(message(result));
    await refreshAll();
  } catch (error) { showToast(`Ошибка: ${error.message}`); }
  finally { button.disabled = false; button.innerHTML = original; }
}

$("etl-button").addEventListener("click", () => runAction($("etl-button"), "/api/etl/run", (r) => `Сбор завершён: добавлено ${r.inserted}, обновлено ${r.updated}, ошибок ${r.errors}.`));
$("demo-button").addEventListener("click", () => runAction($("demo-button"), "/api/demo/load", (r) => `Демо-данные загружены: ${r.inserted} новых вакансий.`));
$("refresh-button").addEventListener("click", refreshAll);
$("filter-form").addEventListener("submit", (event) => { event.preventDefault(); currentOffset = 0; loadJobs().catch((error) => showToast(error.message)); });
$("prev-page").addEventListener("click", () => { currentOffset = Math.max(0, currentOffset - PAGE_SIZE); loadJobs().catch((error) => showToast(error.message)); });
$("next-page").addEventListener("click", () => { if (currentOffset + PAGE_SIZE < lastTotal) currentOffset += PAGE_SIZE; loadJobs().catch((error) => showToast(error.message)); });
refreshAll();
