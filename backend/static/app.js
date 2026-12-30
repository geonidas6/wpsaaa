const $ = (id) => document.getElementById(id);
const pages = ["landing", "authView", "dashboardView", "createView", "studioView", "adminView"];
let account = null;
let selectedSite = null;
let sites = [];
let eventStream = null;
let pollTimer = null;
let authMode = "signup";
let pendingCreateKey = null;
let adminTab = "users";

async function api(path, options = {}) {
  const response = await fetch(path, { credentials: "same-origin", headers: { "Content-Type": "application/json", ...(options.headers || {}) }, ...options });
  if (!response.ok) {
    let detail = `Erreur ${response.status}`;
    try { const data = await response.json(); detail = typeof data.detail === "string" ? data.detail : detail; } catch {}
    throw new Error(detail);
  }
  return response.status === 204 ? null : response.json();
}

function show(page) {
  pages.forEach((id) => { $(id).hidden = id !== page; });
  $("privateNav").classList.remove("menu-open"); $("accountMenuButton").setAttribute("aria-expanded", "false");
  $("publicNav").hidden = Boolean(account);
  $("privateNav").hidden = !account;
  $("accountEmail").textContent = account?.email || "";
  $("adminNav").hidden = !account?.is_admin;
  $("impersonationBar").hidden = !account?.impersonating;
  $("impersonationText").textContent = account?.impersonating ? `Vous voyez le compte ${account.email} en tant que ${account.actor_email}. Toutes les actions sont tracées.` : "";
  if (page !== "studioView") { eventStream?.close(); eventStream = null; clearInterval(pollTimer); setAssistantOpen(false); }
  window.scrollTo({ top: 0 });
}

function humanStatus(status) {
  return ({ reserved: "En préparation", provisioning: "Installation", building: "Création", reviewing: "Vérification", waiting_for_input: "Réponse attendue", publishing: "Mise en ligne", published: "En ligne", updating: "Modification", failed: "Intervention nécessaire", stopped: "Arrêté", stopping: "Arrêt en cours", starting: "Démarrage en cours" })[status] || status;
}

function slugify(value) { return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 44) || "votre-site"; }
function error(id, text) { $(id).textContent = text; $(id).hidden = !text; }

function auth(mode) {
  authMode = mode;
  $("authTitle").textContent = mode === "signup" ? "Créer un compte" : "Heureux de vous revoir.";
  $("authLead").textContent = mode === "signup" ? "Votre espace pour créer et faire évoluer vos sites." : "Retrouvez votre studio et vos sites.";
  $("authSubmit").textContent = mode === "signup" ? "Créer mon compte" : "Se connecter";
  $("authPassword").autocomplete = mode === "signup" ? "new-password" : "current-password";
  $("authPassword").minLength = mode === "signup" ? 12 : 1;
  $("authSwitch").replaceChildren(document.createTextNode(mode === "signup" ? "Déjà un compte ? " : "Nouveau sur Wpsass ? "));
  const button = document.createElement("button"); button.type = "button"; button.textContent = mode === "signup" ? "Se connecter" : "Créer un compte";
  button.onclick = () => auth(mode === "signup" ? "login" : "signup"); $("authSwitch").append(button);
  error("authError", ""); show("authView");
}

async function dashboard() {
  if (!account) return auth("signup");
  show("dashboardView");
  try { sites = await api("/api/sites"); renderSites(); } catch (e) { $("siteGrid").textContent = e.message; }
}

function renderSites() {
  $("siteGrid").replaceChildren();
  if (!sites.length) {
    const empty = document.createElement("div"); empty.className = "empty-sites";
    const title = document.createElement("h2"); title.textContent = "Votre prochain site commence ici.";
    const line = document.createElement("p"); line.textContent = "Décrivez votre idée et regardez-la prendre vie.";
    const button = document.createElement("button"); button.className = "button"; button.textContent = "Créer mon premier site ↗"; button.onclick = () => show("createView");
    empty.append(title, line, button); $("siteGrid").append(empty); return;
  }
  sites.forEach((site) => {
    const card = document.createElement("article"); card.className = "site-card"; card.tabIndex = 0;
    const art = document.createElement("div"); art.className = "site-card-art"; art.textContent = site.name.slice(0, 1).toUpperCase();
    const body = document.createElement("div"); body.className = "site-card-body";
    const title = document.createElement("h3"); title.textContent = site.name;
    const url = document.createElement("p"); url.textContent = site.url.replace("https://", "");
    const pill = document.createElement("span"); pill.className = "status-pill"; pill.textContent = humanStatus(site.status);
    body.append(title, url, pill); card.append(art, body);
    card.onclick = () => openStudio(site.id); card.onkeydown = (event) => { if (event.key === "Enter") openStudio(site.id); };
    $("siteGrid").append(card);
  });
}

async function openStudio(id) {
  try { selectedSite = await api(`/api/sites/${id}`); } catch { return dashboard(); }
  setAssistantOpen(false);
  show("studioView"); updateStudio();
  try { renderMessages(await api(`/api/sites/${id}/messages`)); } catch {}
  eventStream = new EventSource(`/api/sites/${id}/events`);
  eventStream.onmessage = (event) => { try { const data = JSON.parse(event.data); $("activityText").textContent = data.text; if (data.kind === "site_changed" && !$("siteFrame").hidden) refreshPreview(); refreshSite(); } catch {} };
  pollTimer = setInterval(refreshSite, 4000);
}

async function refreshSite() {
  if (!selectedSite) return;
  try {
    const site = await api(`/api/sites/${selectedSite.id}`);
    if (site.revision !== selectedSite.revision || site.status !== selectedSite.status || site.stage !== selectedSite.stage) { selectedSite = site; updateStudio(); }
    renderMessages(await api(`/api/sites/${site.id}/messages`));
  } catch {}
}

function updateStudio() {
  const site = selectedSite;
  $("studioName").textContent = site.name; $("studioStatus").textContent = humanStatus(site.status); $("activityText").textContent = site.stage || humanStatus(site.status);
  $("retrySite").hidden = !["failed", "stopped"].includes(site.status);
  $("showCredentials").hidden = ["reserved", "provisioning"].includes(site.status);
  $("assistantToggleText").textContent = site.status === "waiting_for_input" ? "Assistant · réponse attendue" : "Assistant";
  $("openSite").href = site.url; $("openAdmin").href = `${site.url}/wp-admin/`;
  const ready = !["reserved", "provisioning", "stopped", "stopping", "starting"].includes(site.status);
  $("previewEmpty").hidden = ready; $("siteFrame").hidden = !ready;
  if (ready && (!$("siteFrame").src || $("siteFrame").dataset.revision !== String(site.revision) || $("siteFrame").dataset.status !== site.status)) {
    refreshPreview();
    $("previewLabel").textContent = site.url.replace("https://", "");
  }
}

function setAssistantOpen(open) {
  $("studioLayout").classList.toggle("drawer-open", open);
  $("assistantToggle").setAttribute("aria-expanded", String(open));
  $("assistantToggle").setAttribute("aria-label", open ? "Fermer l’assistant" : "Ouvrir l’assistant");
  $("chatDrawer").setAttribute("aria-hidden", String(!open));
  $("chatDrawer").inert = !open;
  $("chatBackdrop").hidden = !open;
  if (open) $("messageText").focus();
}

async function refreshPreview() {
  const site = selectedSite;
  if (!site || $("siteFrame").hidden) return;
  try {
    const url = site.status === "published" ? site.url : (await api(`/api/sites/${site.id}/preview-ticket`, { method: "POST" })).url;
    if (selectedSite?.id !== site.id) return;
    $("siteFrame").src = `${url}${url.includes("?") ? "&" : "?"}view=${Date.now()}`;
    $("siteFrame").dataset.revision = String(site.revision);
    $("siteFrame").dataset.status = site.status;
  } catch (e) { $("activityText").textContent = e.message; }
}

function renderMessages(items) {
  const box = $("chatMessages");
  const current = box.dataset.last || "";
  const last = items.at(-1)?.id || "";
  if (current === last) return;
  box.replaceChildren();
  for (const msg of items) { const row = document.createElement("div"); row.className = `chat-message ${msg.role === "user" ? "user" : "assistant"}`; row.textContent = msg.content; box.append(row); }
  if (!items.length) { const row = document.createElement("div"); row.className = "chat-message assistant"; row.textContent = "Bonjour ! Je prépare votre site. Dites-moi à tout moment ce que vous aimeriez changer."; box.append(row); }
  box.dataset.last = last; box.scrollTop = box.scrollHeight;
}

document.addEventListener("click", async (event) => {
  const action = event.target.closest("[data-action]")?.dataset.action;
  if (action === "auth") auth("login");
  if (action === "start") account ? show("createView") : auth("signup");
  if (action === "new-site") show("createView");
  if (action === "dashboard") dashboard();
  if (action === "admin") admin();
  if (action === "logout") { try { await api("/api/auth/logout", { method: "POST" }); } catch {} account = null; show("landing"); }
});
$("accountMenuButton").onclick = () => { const opened = $("privateNav").classList.toggle("menu-open"); $("accountMenuButton").setAttribute("aria-expanded", String(opened)); };

$("authForm").addEventListener("submit", async (event) => {
  event.preventDefault(); error("authError", "");
  $("authSubmit").disabled = true;
  try { await api(authMode === "signup" ? "/api/auth/signup" : "/api/auth/login", { method: "POST", body: JSON.stringify({ email: $("authEmail").value, password: $("authPassword").value }) }); account = await api("/api/me"); account.is_admin && !account.impersonating ? await admin() : await dashboard(); }
  catch (e) { error("authError", e.message); }
  finally { $("authSubmit").disabled = false; }
});

$("siteName").addEventListener("input", () => { $("slugPreview").textContent = `Adresse prévue : ${slugify($("siteName").value)}.it-sefako.com`; });
$("createForm").addEventListener("submit", async (event) => {
  event.preventDefault(); error("createError", ""); $("createSubmit").disabled = true;
  try {
    pendingCreateKey ||= crypto.randomUUID();
    const site = await api("/api/sites", { method: "POST", headers: { "Idempotency-Key": pendingCreateKey }, body: JSON.stringify({ name: $("siteName").value, description: $("siteDescription").value, language: $("siteLanguage").value, reference_url: $("referenceUrl").value || null }) });
    pendingCreateKey = null;
    $("createForm").reset(); openStudio(site.id);
  } catch (e) { error("createError", e.message); } finally { $("createSubmit").disabled = false; }
});
$("messageForm").addEventListener("submit", async (event) => {
  event.preventDefault(); if (!selectedSite || !$("messageText").value.trim()) return;
  const content = $("messageText").value.trim(); $("messageText").value = "";
  try { await api(`/api/sites/${selectedSite.id}/messages`, { method: "POST", body: JSON.stringify({ content }) }); refreshSite(); }
  catch (e) { $("messageText").value = content; alert(e.message); }
});
$("refreshPreview").onclick = refreshPreview;
$("retrySite").onclick = async () => { if (!selectedSite) return; try { selectedSite = await api(`/api/sites/${selectedSite.id}/retry`, { method: "POST" }); updateStudio(); } catch (e) { alert(e.message); } };
$("openAdmin").onclick = async (event) => {
  event.preventDefault();
  if (!selectedSite) return;
  const tab = window.open("about:blank", "_blank");
  try { const ticket = await api(`/api/sites/${selectedSite.id}/wp-admin-ticket`, { method: "POST" }); if (tab) tab.location.href = ticket.url; else window.location.href = ticket.url; }
  catch (e) { if (tab) tab.close(); alert(e.message); }
};
$("assistantToggle").onclick = () => setAssistantOpen($("assistantToggle").getAttribute("aria-expanded") !== "true");
$("closeAssistant").onclick = () => setAssistantOpen(false);
$("chatBackdrop").onclick = () => setAssistantOpen(false);
document.addEventListener("keydown", (event) => { if (event.key === "Escape" && $("studioLayout").classList.contains("drawer-open")) setAssistantOpen(false); });
$("showCredentials").onclick = async () => {
  if (!selectedSite) return;
  try {
    const credentials = await api(`/api/sites/${selectedSite.id}/admin-credentials`, { method: "POST" });
    $("credentialUrl").value = credentials.url; $("credentialUser").value = credentials.username;
    $("credentialPassword").value = credentials.password; $("credentialPassword").type = "password";
    $("togglePassword").textContent = "Afficher le mot de passe"; $("credentialsDialog").showModal();
  } catch (e) { alert(e.message); }
};
$("togglePassword").onclick = () => { const field = $("credentialPassword"); field.type = field.type === "password" ? "text" : "password"; $("togglePassword").textContent = field.type === "password" ? "Afficher le mot de passe" : "Masquer le mot de passe"; };
$("copyPassword").onclick = async () => { try { await navigator.clipboard.writeText($("credentialPassword").value); $("copyPassword").textContent = "Copié"; setTimeout(() => { $("copyPassword").textContent = "Copier"; }, 1800); } catch { alert("Copie indisponible sur ce navigateur"); } };
$("credentialsDialog").addEventListener("close", () => { $("credentialUrl").value = ""; $("credentialUser").value = ""; $("credentialPassword").value = ""; $("credentialPassword").type = "password"; });
$("desktopTab").onclick = () => { $("previewArea").classList.remove("mobile"); $("desktopTab").classList.add("selected"); $("mobileTab").classList.remove("selected"); };
$("mobileTab").onclick = () => { $("previewArea").classList.add("mobile"); $("mobileTab").classList.add("selected"); $("desktopTab").classList.remove("selected"); };

function adminCell(textValue) { const cell = document.createElement("span"); cell.textContent = textValue ?? "—"; return cell; }
async function admin() {
  if (!account?.is_admin) return dashboard();
  show("adminView"); error("adminError", "");
  try {
    const metrics = await api("/api/admin/overview");
    $("adminMetrics").replaceChildren();
    for (const [label, value] of [["Clients", metrics.users], ["Sites", metrics.sites], ["En ligne", metrics.published], ["En échec", metrics.failed], ["En attente", metrics.pending_jobs], ["En cours", metrics.running_jobs]]) {
      const card = document.createElement("div"); const number = document.createElement("strong"); number.textContent = value; const name = document.createElement("span"); name.textContent = label; card.append(number, name); $("adminMetrics").append(card);
    }
    await renderAdminTab();
  } catch (e) { error("adminError", e.message); }
}
async function renderAdminTab() {
  $("adminDetail").hidden = true; $("adminTable").replaceChildren();
  document.querySelectorAll("[data-admin-tab]").forEach((tab) => tab.classList.toggle("selected", tab.dataset.adminTab === adminTab));
  $("adminSearch").hidden = adminTab !== "users";
  try {
    if (adminTab === "users") {
      const users = await api(`/api/admin/users?search=${encodeURIComponent($("adminSearch").value)}`);
      for (const user of users) {
        const row = document.createElement("div"); row.className = "admin-row";
        row.append(adminCell(user.email), adminCell(user.is_admin ? "Administrateur" : (user.is_disabled ? "Suspendu" : "Client")), adminCell(`${user.sites} site(s)`), adminCell(new Date(user.created_at).toLocaleDateString("fr-FR")));
        if (!user.is_admin) { const actions = document.createElement("div"); actions.className = "admin-actions"; const button = document.createElement("button"); button.type = "button"; button.textContent = "Impersonate"; button.onclick = async () => { try { await api(`/api/admin/users/${user.id}/impersonate`, { method: "POST" }); account = await api("/api/me"); await dashboard(); } catch (e) { error("adminError", e.message); } }; const toggle = document.createElement("button"); toggle.type = "button"; toggle.textContent = user.is_disabled ? "Réactiver" : "Suspendre"; toggle.onclick = async () => { try { await api(`/api/admin/users/${user.id}`, { method: "PATCH", body: JSON.stringify({ disabled: !user.is_disabled }) }); await renderAdminTab(); } catch (e) { error("adminError", e.message); } }; actions.append(button, toggle); row.append(actions); }
        $("adminTable").append(row);
      }
    } else if (adminTab === "sites") {
      const rows = await api("/api/admin/sites");
      for (const site of rows) {
        const row = document.createElement("div"); row.className = "admin-row";
        row.append(adminCell(site.name), adminCell(site.owner_email), adminCell(humanStatus(site.status)), adminCell(site.url));
        const button = document.createElement("button"); button.type = "button"; button.textContent = "Détails"; button.onclick = () => adminSiteDetail(site.id); row.append(button); $("adminTable").append(row);
      }
    } else {
      const entries = await api("/api/admin/audit");
      for (const entry of entries) { const row = document.createElement("div"); row.className = "admin-row"; row.append(adminCell(new Date(entry.created_at).toLocaleString("fr-FR")), adminCell(entry.action), adminCell(entry.actor_user_id), adminCell(entry.target_user_id || entry.target_site_id)); $("adminTable").append(row); }
    }
    if (!$("adminTable").children.length) $("adminTable").textContent = "Aucun résultat.";
  } catch (e) { error("adminError", e.message); }
}
async function adminSiteDetail(id) {
  try {
    const data = await api(`/api/admin/sites/${id}`); const panel = $("adminDetail"); panel.replaceChildren(); panel.hidden = false;
    const title = document.createElement("h2"); title.textContent = `${data.site.name} · ${humanStatus(data.site.status)}`;
    const owner = document.createElement("p"); owner.textContent = `${data.owner_email} · ${data.site.url} · révision ${data.site.revision}`;
    panel.append(title, owner);
    if (data.site.status === "stopped") { const start = document.createElement("button"); start.type = "button"; start.textContent = "Démarrer le site"; start.onclick = async () => { try { await api(`/api/admin/sites/${id}/start`, { method: "POST" }); admin(); } catch (e) { error("adminError", e.message); } }; panel.append(start); }
    else if (!["reserved", "provisioning", "stopping", "starting", "building", "updating", "reviewing"].includes(data.site.status)) { const stop = document.createElement("button"); stop.type = "button"; stop.textContent = "Arrêter le site"; stop.onclick = async () => { try { await api(`/api/admin/sites/${id}/stop`, { method: "POST" }); admin(); } catch (e) { error("adminError", e.message); } }; panel.append(stop); }
    const jobsTitle = document.createElement("h3"); jobsTitle.textContent = "Tâches"; panel.append(jobsTitle);
    for (const job of data.jobs) { const line = document.createElement("p"); line.textContent = `${job.kind} · ${job.status} · ${job.attempts} tentative(s)`; panel.append(line); }
    if (data.jobs[0]?.status === "failed") { const retry = document.createElement("button"); retry.type = "button"; retry.textContent = "Relancer la tâche"; retry.onclick = async () => { try { await api(`/api/admin/sites/${id}/retry`, { method: "POST" }); admin(); } catch (e) { error("adminError", e.message); } }; panel.append(retry); }
    const messagesTitle = document.createElement("h3"); messagesTitle.textContent = "Conversation récente"; panel.append(messagesTitle);
    for (const msg of data.messages) { const line = document.createElement("p"); line.textContent = `${msg.role} : ${msg.content}`; panel.append(line); }
  } catch (e) { error("adminError", e.message); }
}
document.querySelectorAll("[data-admin-tab]").forEach((button) => button.onclick = () => { adminTab = button.dataset.adminTab; renderAdminTab(); });
$("adminRefresh").onclick = admin;
$("adminSearch").oninput = () => { if (adminTab === "users") renderAdminTab(); };
$("stopImpersonation").onclick = async () => { try { await api("/api/admin/impersonation/stop", { method: "POST" }); account = await api("/api/me"); await admin(); } catch (e) { alert(e.message); } };

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (Recognition) {
  const recognition = new Recognition(); recognition.lang = "fr-FR"; recognition.interimResults = false;
  recognition.onresult = (event) => { $("messageText").value = `${$("messageText").value} ${event.results[0][0].transcript}`.trim(); $("messageText").focus(); };
  recognition.onend = () => { $("voiceButton").classList.remove("recording"); $("voiceHint").textContent = ""; };
  $("voiceButton").onclick = () => { recognition.lang = selectedSite?.language?.replace("_", "-") || "fr-FR"; recognition.start(); $("voiceButton").classList.add("recording"); $("voiceHint").textContent = "Écoute en cours…"; };
} else { $("voiceButton").hidden = true; $("voiceHint").textContent = "Dictée indisponible sur ce navigateur"; }

(async () => { try { account = await api("/api/me"); account.is_admin && !account.impersonating ? admin() : dashboard(); } catch { show("landing"); } })();
