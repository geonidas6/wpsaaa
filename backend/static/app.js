const $ = (id) => document.getElementById(id);
const pages = ["landing", "authView", "dashboardView", "createView", "studioView", "siteManageView", "billingView", "profileView", "adminView"];
let account = null;
let selectedSite = null;
let selections = [];
let selectingElement = false;
let selectionBridgeReady = false;
let selectionBridgeToken = crypto.randomUUID();
let sites = [];
let eventStream = null;
let pollTimer = null;
let manageTimer = null;
let managedSite = null;
let backupAction = null;
let authMode = "signup";
let resetToken = null;
let pendingCreateKey = null;
let adminTab = "users";
let deletingClient = null;
let draftFiles = [];
let unreadProgress = 0;

async function api(path, options = {}) {
  const response = await fetch(path, { ...options, credentials: "same-origin", headers: { "Content-Type": "application/json", ...(options.headers || {}) } });
  if (!response.ok) {
    let detail = `Erreur ${response.status}`;
    try {
      const data = await response.json();
      if (typeof data.detail === "string") detail = data.detail;
      else if (Array.isArray(data.detail) && data.detail.length) {
        const fields = { name: "Nom du site", description: "Description du site", language: "Langue", reference_url: "Site de référence" };
        detail = data.detail.map((item) => {
          const field = fields[item.loc?.at(-1)] || item.loc?.at(-1) || "Champ";
          if (item.type === "string_too_short") return `${field} : au moins ${item.ctx?.min_length || 1} caractère(s).`;
          if (item.type === "string_too_long") return `${field} : ${item.ctx?.max_length || "moins de"} caractères maximum.`;
          if (item.type === "missing") return `${field} est obligatoire.`;
          return `${field} : ${item.msg || "valeur invalide"}.`;
        }).join(" ");
      }
    } catch {}
    throw new Error(detail);
  }
  return response.status === 204 ? null : response.json();
}

function show(page) {
  pages.forEach((id) => { $(id).hidden = id !== page; });
  document.body.classList.toggle("studio-mode", page === "studioView");
  document.body.classList.toggle("landing-mode", page === "landing");
  $("privateNav").classList.remove("menu-open"); $("accountMenuButton").setAttribute("aria-expanded", "false");
  $("publicNav").hidden = Boolean(account);
  $("privateNav").hidden = !account;
  $("accountEmail").textContent = account?.email || "";
  $("adminNav").hidden = !account?.is_admin;
  $("impersonationBar").hidden = !account?.impersonating;
  $("impersonationText").textContent = account?.impersonating ? `Vous voyez le compte ${account.email} en tant que ${account.actor_email}. Toutes les actions sont tracées.` : "";
  if (page !== "studioView") { eventStream?.close(); eventStream = null; clearInterval(pollTimer); selectingElement = false; setAssistantOpen(false); }
  if (page !== "siteManageView") { clearInterval(manageTimer); manageTimer = null; }
  window.scrollTo({ top: 0 });
}

function setupLandingMotion() {
  if (!("IntersectionObserver" in window) || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  document.body.classList.add("landing-motion");
  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) { entry.target.classList.add("is-visible"); observer.unobserve(entry.target); }
    });
  }, { threshold: 0.1, rootMargin: "0px 0px -25px 0px" });
  document.querySelectorAll("#landing [data-reveal]").forEach((element) => observer.observe(element));
}
setupLandingMotion();

function humanStatus(status) {
  return ({ reserved: "En préparation", provisioning: "Installation", building: "Création", reviewing: "Vérification", waiting_for_input: "Réponse attendue", publishing: "Mise en ligne", published: "En ligne", updating: "Modification", failed: "Intervention nécessaire", stopped: "Arrêté", stopping: "Arrêt en cours", starting: "Démarrage en cours", backing_up: "Sauvegarde en cours", restoring: "Restauration en cours", deleting_backup: "Suppression de sauvegarde", deleting_site: "Suppression du site" })[status] || status;
}

function slugify(value) { return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 44) || "votre-site"; }
function error(id, text) { $(id).textContent = text; $(id).hidden = !text; }

function auth(mode) {
  authMode = mode;
  $("authTitle").textContent = ({ signup: "Créer un compte", login: "Heureux de vous revoir.", recover: "Retrouver votre compte", reset: "Nouveau mot de passe" })[mode];
  $("authLead").textContent = ({ signup: "Votre espace pour créer et faire évoluer vos sites.", login: "Retrouvez votre studio et vos sites.", recover: "Nous vous enverrons un lien si un compte utilise cette adresse.", reset: "Choisissez un mot de passe de 12 caractères minimum." })[mode];
  $("authSubmit").textContent = ({ signup: "Créer mon compte", login: "Se connecter", recover: "Recevoir un lien", reset: "Enregistrer le mot de passe" })[mode];
  $("authEmailLabel").hidden = mode === "reset"; $("authEmail").required = mode !== "reset";
  $("authPasswordLabel").hidden = mode === "recover"; $("authPassword").required = mode !== "recover";
  $("authPassword").autocomplete = mode === "login" ? "current-password" : "new-password";
  $("authPassword").minLength = mode === "login" ? 1 : 12;
  $("authHelp").hidden = mode !== "login";
  $("authSwitch").replaceChildren(document.createTextNode(mode === "signup" ? "Déjà un compte ? " : mode === "login" ? "Nouveau sur Wpsass ? " : ""));
  const button = document.createElement("button"); button.type = "button"; button.textContent = mode === "signup" ? "Se connecter" : mode === "login" ? "Créer un compte" : "Retour à la connexion";
  button.onclick = () => auth(mode === "signup" ? "login" : mode === "login" ? "signup" : "login"); $("authSwitch").append(button);
  error("authError", ""); show("authView");
}

async function dashboard() {
  if (!account) return auth("signup");
  show("dashboardView");
  try {
    account = await api("/api/me");
    const access = account.billing;
    const banner = $("trialBanner");
    banner.hidden = false;
    banner.replaceChildren();
    const text = document.createElement("span");
    text.textContent = access.subscribed ? `Abonnement actif jusqu’au ${new Date(access.subscription_ends_at).toLocaleDateString("fr-FR")}.` : access.trial_active ? `Essai gratuit · jusqu’au ${new Date(access.trial_ends_at).toLocaleDateString("fr-FR")}.` : "Votre essai est terminé. Choisissez une offre pour créer ou modifier vos sites avec l’IA.";
    const link = document.createElement("button"); link.type = "button"; link.textContent = "Voir les offres ↗"; link.onclick = () => billing();
    banner.append(text, link);
    const verify = $("verificationBanner"); verify.hidden = !(account.verification_required && !account.email_verified); verify.replaceChildren();
    if (!verify.hidden) {
      const notice = document.createElement("span"); notice.textContent = "Vérifiez votre adresse e-mail avant de créer un site. Consultez votre boîte de réception.";
      const resend = document.createElement("button"); resend.type = "button"; resend.textContent = "Renvoyer le lien";
      resend.onclick = async () => { try { const result = await api("/api/auth/verification/request", { method: "POST" }); notice.textContent = result.sent ? "Un nouveau lien de vérification a été envoyé." : "Un lien a déjà été envoyé récemment. Vérifiez votre boîte de réception."; } catch (e) { notice.textContent = e.message; } };
      verify.append(notice, resend);
    }
    sites = await api("/api/sites"); renderSites();
  } catch (e) { $("siteGrid").textContent = e.message; }
}

function dateLabel(value) { return value ? new Date(value).toLocaleDateString("fr-FR") : "—"; }
function money(amount, currency) { return `${new Intl.NumberFormat("fr-FR").format(amount)} ${currency}`; }
function paymentStatus(value) { return ({ creating: "en préparation", pending: "en attente", paid: "payé", test_paid: "test validé", refunded: "remboursé", declined: "refusé", canceled: "annulé", expired: "expiré", failed: "en échec" })[value] || value; }
let fedapayScript = null;
function loadFedapay() {
  if (window.FedaPay) return Promise.resolve();
  fedapayScript ||= new Promise((resolve, reject) => {
    const script = document.createElement("script"); script.src = "https://cdn.fedapay.com/checkout.js?v=1.1.7";
    script.onload = resolve; script.onerror = () => reject(new Error("Le formulaire FedaPay ne peut pas être chargé")); document.head.append(script);
  }).catch((failure) => { fedapayScript = null; throw failure; });
  return fedapayScript;
}
async function billing(verifyLatest = false) {
  if (!account) return auth("login");
  show("billingView"); error("billingError", "");
  try {
    let data = await api("/api/billing");
    if (verifyLatest) {
      const recent = data.payments.find((payment) => ["pending", "declined", "canceled"].includes(payment.status));
      if (recent) {
        try { await api(`/api/billing/payments/${recent.id}/verify`, { method: "POST" }); data = await api("/api/billing"); account = await api("/api/me"); }
        catch (e) { error("billingError", e.message); }
      }
    }
    const access = data.entitlement;
    $("billingStatus").textContent = access.subscribed ? `Abonnement actif jusqu’au ${dateLabel(access.subscription_ends_at)} · ${access.site_limit} site(s).` : access.trial_active ? `Essai gratuit jusqu’au ${dateLabel(access.trial_ends_at)} · ${access.site_limit} site(s).` : "Essai terminé. Choisissez une offre pour continuer à créer.";
    if (data.environment === "sandbox" && data.checkout_ready) $("billingStatus").textContent += " Paiements en mode test : ils n’activent pas d’abonnement réel.";
    $("planGrid").replaceChildren();
    if (!data.plans.length) $("planGrid").textContent = "Les offres seront affichées ici dès leur configuration.";
    for (const plan of data.plans) {
      const card = document.createElement("article"); card.className = "plan-card";
      const title = document.createElement("h2"); title.textContent = plan.name;
      const price = document.createElement("strong"); price.textContent = money(plan.amount, plan.currency);
      const details = document.createElement("p"); details.textContent = `${plan.duration_days} jours · ${plan.site_limit} site(s) maximum`;
      const button = document.createElement("button"); button.type = "button"; button.className = "button small"; button.textContent = "Choisir cette offre"; button.disabled = !data.checkout_ready;
      button.onclick = async () => {
        button.disabled = true; error("billingError", "");
        try {
          const checkout = await api("/api/billing/checkout", { method: "POST", body: JSON.stringify({ plan_id: plan.id }) });
          await loadFedapay();
          const widget = window.FedaPay.init({ public_key: checkout.public_key, environment: checkout.environment, locale: "fr", transaction: { id: checkout.transaction_id }, onComplete: async () => {
            try { await api(`/api/billing/payments/${checkout.payment_id}/verify`, { method: "POST" }); account = await api("/api/me"); await billing(); }
            catch (e) { error("billingError", e.message); }
          }});
          widget.open();
        } catch (e) { error("billingError", e.message); }
        finally { button.disabled = !data.checkout_ready; }
      };
      card.append(title, price, details, button);
      if (!data.checkout_ready) { const note = document.createElement("small"); note.textContent = "Paiement en cours de configuration."; card.append(note); }
      $("planGrid").append(card);
    }
    $("paymentList").replaceChildren();
    if (!data.payments.length) $("paymentList").textContent = "Aucun paiement pour le moment.";
    for (const payment of data.payments) {
      const row = document.createElement("div"); row.className = "payment-row";
      const label = document.createElement("span"); label.textContent = `${dateLabel(payment.created_at)} · ${money(payment.amount, payment.currency)} · ${paymentStatus(payment.status)}`;
      row.append(label);
      if (["pending", "declined", "canceled"].includes(payment.status)) {
        const verify = document.createElement("button"); verify.type = "button"; verify.textContent = "Vérifier le paiement";
        verify.onclick = async () => { try { await api(`/api/billing/payments/${payment.id}/verify`, { method: "POST" }); account = await api("/api/me"); await billing(); } catch (e) { error("billingError", e.message); } };
        row.append(verify);
      }
      $("paymentList").append(row);
    }
  } catch (e) { error("billingError", e.message); }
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
    const card = document.createElement("article"); card.className = "site-card"; card.tabIndex = 0; card.dataset.siteId = site.id;
    const art = document.createElement("div"); art.className = "site-card-art"; art.textContent = site.name.slice(0, 1).toUpperCase();
    const body = document.createElement("div"); body.className = "site-card-body";
    const title = document.createElement("h3"); title.textContent = site.name;
    const url = document.createElement("p"); url.textContent = site.url.replace("https://", "");
    const pill = document.createElement("span"); pill.className = "status-pill"; pill.textContent = humanStatus(site.status);
    const footer = document.createElement("div"); footer.className = "site-card-footer";
    const remove = document.createElement("button"); remove.type = "button"; remove.className = "site-delete-link"; remove.textContent = "Supprimer";
    remove.setAttribute("aria-label", `Supprimer ${site.name}`);
    remove.disabled = !["reserved", "published", "waiting_for_input", "failed", "stopped"].includes(site.status);
    remove.title = remove.disabled ? "Attendez la fin du travail en cours" : `Supprimer ${site.name}`;
    remove.onclick = (event) => { event.stopPropagation(); openBackupAction("delete_site", null, site); };
    footer.append(pill, remove); body.append(title, url, footer); card.append(art, body);
    const manage = document.createElement("button"); manage.type = "button"; manage.className = "site-manage-link"; manage.textContent = "⚙"; manage.title = "Gérer les sauvegardes et l’historique"; manage.setAttribute("aria-label", `Gérer ${site.name}`);
    manage.onclick = (event) => { event.stopPropagation(); manageSite(site.id); }; card.append(manage);
    card.onclick = () => openStudio(site.id); card.onkeydown = (event) => { if (event.target === card && event.key === "Enter") openStudio(site.id); };
    $("siteGrid").append(card);
  });
}

const backupReady = (site) => ["published", "waiting_for_input", "failed"].includes(site.status);
function renderQuality(root, quality) {
  root.replaceChildren();
  if (!quality) { root.textContent = "Le contrôle visuel sera disponible après la première construction."; return; }
  const summary = document.createElement("p");
  summary.textContent = `${new Date(quality.checked_at).toLocaleString("fr-FR")} · ${quality.pages_reviewed} vue(s) contrôlée(s) · ${quality.issues.length} défaut(s) détecté(s)`;
  root.append(summary);
  const items = [...quality.issues.map((text) => ({ text, kind: "issue" })), ...quality.warnings.map((text) => ({ text, kind: "warning" }))];
  if (!items.length) { const ok = document.createElement("p"); ok.textContent = "Les contrôles automatiques n'ont relevé aucun défaut. Une vérification humaine reste utile."; root.append(ok); }
  else { const list = document.createElement("ul"); list.className = "quality-findings"; for (const item of items.slice(0, 12)) { const line = document.createElement("li"); line.className = item.kind; line.textContent = item.text; list.append(line); } root.append(list); }
  if (quality.commerce_checks?.cart && quality.commerce_checks.cart !== "not_tested") { const cart = document.createElement("p"); cart.textContent = `Parcours panier : ${quality.commerce_checks.cart === "passed" ? "vérifié" : "à corriger"}.`; root.append(cart); }
}
async function requestBackup(site, button) {
  if (!site || !backupReady(site)) return;
  button.disabled = true; button.classList.add("is-saving");
  try {
    await api(`/api/sites/${site.id}/backups`, { method: "POST" });
    if (button === $("studioBackup")) { button.textContent = "↻ Sauvegarde…"; $("activityText").textContent = "Sauvegarde demandée"; }
    if (managedSite?.id === site.id && $("siteManageView").hidden === false) await refreshManage();
  } catch (e) {
    button.classList.remove("is-saving"); button.disabled = false;
    if (button === $("studioBackup")) alert(e.message); else error("manageError", e.message);
  }
}
async function manageSite(id) {
  try { managedSite = await api(`/api/sites/${id}`); } catch { return dashboard(); }
  if (!$('qualityPanel')) { const panel = document.createElement("section"); panel.id = "qualityPanel"; panel.className = "manage-panel"; const title = document.createElement("h2"); title.textContent = "Qualité du site"; const content = document.createElement("div"); content.id = "qualityList"; panel.append(title, content); document.querySelector("#siteManageView .manage-grid").prepend(panel); }
  show("siteManageView"); error("manageError", "");
  await refreshManage();
  manageTimer = setInterval(refreshManage, 4000);
}
async function refreshManage() {
  if (!managedSite || $("siteManageView").hidden) return;
  try {
    const [site, data, history, quality] = await Promise.all([
      api(`/api/sites/${managedSite.id}`), api(`/api/sites/${managedSite.id}/backups`), api(`/api/sites/${managedSite.id}/history`), api(`/api/sites/${managedSite.id}/quality`),
    ]);
    managedSite = site;
    renderQuality($("qualityList"), quality);
    $("manageTitle").textContent = site.name;
    $("manageSubtitle").textContent = `${site.url.replace("https://", "")} · ${humanStatus(site.status)}`;
    const busy = Boolean(data.active_operation);
    $("manageBackup").disabled = busy || !backupReady(site);
    $("manageBackup").classList.toggle("is-saving", busy && data.active_operation.kind === "backup");
    $("manageOperation").textContent = busy ? `${({ backup: "Sauvegarde", restore: "Restauration", delete_backup: "Suppression de sauvegarde", delete_site: "Suppression du site" })[data.active_operation.kind]} ${data.active_operation.status === "pending" ? "en attente" : "en cours"}…` : "";
    $("manageDelete").disabled = busy || !["published", "waiting_for_input", "failed", "stopped"].includes(site.status);
    const list = $("backupList"); list.replaceChildren();
    if (!data.backups.length) list.textContent = "Aucune sauvegarde disponible.";
    for (const backup of data.backups) {
      const row = document.createElement("div"); row.className = "backup-row";
      const info = document.createElement("div"); const title = document.createElement("strong"); title.textContent = new Date(backup.created_at).toLocaleString("fr-FR");
      const detail = document.createElement("small"); detail.textContent = `${({ manual: "Manuelle", scheduled: "Automatique", safety: "Avant restauration", pre_ai: "Avant modification IA", imported: "Existante" })[backup.source] || backup.source} · ${(backup.size_bytes / 1048576).toFixed(1)} Mo`;
      info.append(title, detail);
      const actions = document.createElement("div"); actions.className = "backup-row-actions";
      const restore = document.createElement("button"); restore.type = "button"; restore.textContent = "Restaurer"; restore.disabled = busy || !backupReady(site); restore.onclick = () => openBackupAction("restore", backup);
      const remove = document.createElement("button"); remove.type = "button"; remove.textContent = "Supprimer"; remove.disabled = busy || !["published", "waiting_for_input", "failed", "stopped"].includes(site.status); remove.onclick = () => openBackupAction("delete", backup);
      actions.append(restore, remove); row.append(info, actions); list.append(row);
    }
    const log = $("historyList"); log.replaceChildren();
    if (!history.length) log.textContent = "Aucune opération enregistrée.";
    for (const item of history) {
      const row = document.createElement("div"); row.className = "history-row";
      const kind = ({ provision: "Installation", build: "Modification IA", verify: "Publication", backup: "Sauvegarde", restore: "Restauration", delete_backup: "Suppression de sauvegarde", stop: "Arrêt", start: "Démarrage" })[item.kind] || item.kind;
      row.textContent = `${new Date(item.created_at).toLocaleString("fr-FR")} · ${kind} · ${item.status}`; log.append(row);
    }
  } catch (e) { if (e.message === "Site introuvable") dashboard(); else error("manageError", e.message); }
}
function openBackupAction(mode, backup, site = managedSite) {
  backupAction = { mode, backup, site };
  $("backupActionTitle").textContent = mode === "restore" ? "Restaurer cette sauvegarde ?" : mode === "delete_site" ? "Supprimer ce site définitivement ?" : "Supprimer cette sauvegarde ?";
  $("backupActionText").textContent = mode === "restore" ? "La restauration remplace les données actuelles du site. Une sauvegarde de sécurité sera créée avant. Les boutiques WooCommerce actives nécessitent une restauration spécifique." : mode === "delete_site" ? "Le WordPress, ses volumes et toutes ses sauvegardes seront supprimés définitivement." : "Cette archive chiffrée sera supprimée définitivement.";
  $("backupConfirmLabel").firstChild.textContent = mode === "restore" || mode === "delete_site" ? "Saisissez le nom du site" : "Saisissez SUPPRIMER";
  $("backupConfirmInput").value = ""; error("backupActionError", ""); $("backupActionDialog").showModal();
}
$("closeBackupAction").onclick = () => $("backupActionDialog").close();
$("backupActionForm").onsubmit = async (event) => {
  event.preventDefault(); if (!backupAction?.site) return;
  const { mode, backup, site } = backupAction;
  const fromDashboard = !$("dashboardView").hidden;
  const expected = mode === "restore" || mode === "delete_site" ? site.name : "SUPPRIMER";
  if ($("backupConfirmInput").value !== expected) return error("backupActionError", `Saisissez exactement « ${expected} ».`);
  $("backupActionSubmit").disabled = true;
  try {
    if (mode === "delete_site") {
      await api(`/api/sites/${site.id}`, { method: "DELETE", body: JSON.stringify({ confirm_name: expected }) });
    } else {
      await api(`/api/sites/${site.id}/backups/${backup.id}${mode === "restore" ? "/restore" : ""}`,
        mode === "restore" ? { method: "POST", body: JSON.stringify({ confirm_name: expected }) } : { method: "DELETE" });
    }
    $("backupActionDialog").close();
    if (fromDashboard && mode === "delete_site") { await dashboard(); watchSiteRemoval(site.id); }
    else await refreshManage();
  } catch (e) { error("backupActionError", e.message); }
  finally { $("backupActionSubmit").disabled = false; }
};
async function watchSiteRemoval(siteId) {
  for (let attempt = 0; attempt < 60 && !$("dashboardView").hidden; attempt++) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    if ($("dashboardView").hidden) return;
    try {
      sites = await api("/api/sites"); renderSites();
      const current = sites.find((item) => item.id === siteId);
      if (!current || current.status === "failed") return;
    } catch { return; }
  }
}
$("manageBackup").onclick = () => requestBackup(managedSite, $("manageBackup"));
$("manageDelete").onclick = () => managedSite && openBackupAction("delete_site", null);
$("manageOpenStudio").onclick = () => managedSite && openStudio(managedSite.id);
$("studioManage").onclick = () => selectedSite && manageSite(selectedSite.id);
$("studioBackup").onclick = () => requestBackup(selectedSite, $("studioBackup"));

async function openStudio(id) {
  try { selectedSite = await api(`/api/sites/${id}`); } catch { return dashboard(); }
  unreadProgress = 0;
  draftFiles.forEach((item) => item.url && URL.revokeObjectURL(item.url)); draftFiles = []; renderDraftFiles(); error("chatError", "");
  delete $("chatMessages").dataset.last;
  selections = []; selectingElement = false; selectionBridgeReady = false; selectionBridgeToken = crypto.randomUUID(); renderSelections(); updateSelectionButton();
  setAssistantOpen(false);
  show("studioView"); updateStudio();
  try { renderMessages(await api(`/api/sites/${id}/messages`)); } catch {}
  eventStream = new EventSource(`/api/sites/${id}/events`);
  eventStream.onmessage = (event) => { try { const data = JSON.parse(event.data); if (data.kind === "chat_progress") { if (!$("studioLayout").classList.contains("drawer-open")) unreadProgress++; updateAssistantToggleLabel(); refreshMessages().catch(() => {}); return; } $("activityText").textContent = data.text; if (selectedSite?.active_job?.kind === "build" && selectedSite.active_job.status !== "pending") { $("assistantProgressText").textContent = data.text; $("previewWorkingText").textContent = data.text; } if (data.kind === "site_changed" && !$("siteFrame").hidden) refreshPreview(); refreshSite(); } catch {} };
  pollTimer = setInterval(refreshSite, 4000);
}

async function refreshSite() {
  if (!selectedSite) return;
  try {
    const site = await api(`/api/sites/${selectedSite.id}`);
    if (site.revision !== selectedSite.revision || site.status !== selectedSite.status || site.stage !== selectedSite.stage || JSON.stringify(site.active_job) !== JSON.stringify(selectedSite.active_job)) { selectedSite = site; updateStudio(); }
    await refreshMessages();
  } catch {}
}

async function refreshMessages() {
  const siteId = selectedSite?.id;
  if (!siteId) return;
  const items = await api(`/api/sites/${siteId}/messages`);
  if (selectedSite?.id === siteId) renderMessages(items);
}

function updateAssistantToggleLabel() {
  if (unreadProgress) $("assistantToggleText").textContent = `Atelier · ${unreadProgress} étape${unreadProgress > 1 ? "s" : ""} à lire`;
  else $("assistantToggleText").textContent = selectedSite?.status === "waiting_for_input" ? "Atelier · réponse attendue" : "Atelier";
}

function updateStudio() {
  const site = selectedSite;
  $("studioName").textContent = site.name; $("studioStatus").textContent = humanStatus(site.status); $("activityText").textContent = site.stage || humanStatus(site.status);
  $("activityText").parentElement.hidden = site.status === "published" && !site.active_job;
  const building = site.active_job?.kind === "build" || ["building", "updating"].includes(site.status);
  const checking = site.active_job?.kind === "verify" || site.status === "reviewing";
  const working = building || checking;
  const progress = building ? site.active_job?.status === "pending" ? "Demande reçue · l’IA va commencer…" : (site.stage || "L’IA modifie votre site…") : "L’IA vérifie le site modifié…";
  $("assistantProgress").hidden = !working; $("previewWorking").hidden = !working;
  $("assistantProgressText").textContent = progress; $("previewWorkingText").textContent = progress;
  $("assistantToggle").classList.toggle("assistant-working", working);
  $("retrySite").hidden = !["failed", "stopped"].includes(site.status);
  const saving = site.status === "backing_up";
  $("studioBackup").disabled = !["published", "waiting_for_input", "failed"].includes(site.status);
  $("studioBackup").classList.toggle("is-saving", saving);
  $("studioBackup").textContent = saving ? "Sauvegarde…" : "Sauvegarder";
  $("showCredentials").hidden = ["reserved", "provisioning"].includes(site.status);
  updateAssistantToggleLabel();
  $("openSite").href = site.url; $("openAdmin").href = `${site.url}/wp-admin/`;
  const ready = !["reserved", "provisioning", "stopped", "stopping", "starting", "restoring", "deleting_site"].includes(site.status);
  updateSelectionButton();
  $("previewEmpty").hidden = ready; $("siteFrame").hidden = !ready;
  if (ready && (!$("siteFrame").src || $("siteFrame").dataset.revision !== String(site.revision) || $("siteFrame").dataset.status !== site.status)) {
    refreshPreview();
    $("previewLabel").textContent = site.url.replace("https://", "");
  }
}

function setAssistantOpen(open) {
  if (open) unreadProgress = 0;
  $("studioLayout").classList.toggle("drawer-open", open);
  $("assistantToggle").setAttribute("aria-expanded", String(open));
  $("assistantToggle").setAttribute("aria-label", open ? "Fermer l’assistant" : "Ouvrir l’assistant");
  $("chatDrawer").setAttribute("aria-hidden", String(!open));
  $("chatDrawer").inert = !open;
  $("chatBackdrop").hidden = !open;
  updateAssistantToggleLabel();
  if (open) $("closeAssistant").focus();
  else if ($("chatDrawer").contains(document.activeElement)) $("assistantToggle").focus();
}

async function refreshPreview() {
  const site = selectedSite;
  if (!site || $("siteFrame").hidden) return;
  try {
    const url = site.status === "published" ? site.url : (await api(`/api/sites/${site.id}/preview-ticket`, { method: "POST" })).url;
    if (selectedSite?.id !== site.id) return;
    $("siteFrame").src = `${url}${url.includes("?") ? "&" : "?"}view=${Date.now()}`;
    selectionBridgeReady = false; updateSelectionButton();
    $("siteFrame").dataset.revision = String(site.revision);
    $("siteFrame").dataset.status = site.status;
  } catch (e) { $("activityText").textContent = e.message; }
}

function sendSelectionBridge(type, extra = {}) {
  if (!selectedSite || !$("siteFrame").contentWindow) return;
  $("siteFrame").contentWindow.postMessage({ type, token: selectionBridgeToken, ...extra }, selectedSite.url);
}
function updateSelectionButton() {
  const button = $("selectElement");
  button.disabled = !selectionBridgeReady || selections.length >= 5 || $("siteFrame").hidden;
  button.setAttribute("aria-pressed", String(selectingElement));
  button.textContent = selectingElement ? "Annuler" : "Sélectionner";
  $("selectionNotice").hidden = !selectingElement;
}
function setSelecting(enabled) {
  selectingElement = Boolean(enabled) && selectionBridgeReady && selections.length < 5;
  if (selectingElement) setAssistantOpen(false);
  sendSelectionBridge("wpsass:select", { enabled: selectingElement });
  updateSelectionButton();
}
function renderSelections() {
  const panel = $("selectionDrafts"); panel.replaceChildren(); panel.hidden = !selections.length;
  if (!selections.length) { $("messageText").placeholder = "Une idée, une couleur, une page à ajouter…"; return; }
  const heading = document.createElement("div"); heading.className = "selection-heading";
  const title = document.createElement("strong"); title.textContent = `Éléments à modifier · ${selections.length}/5`;
  const add = document.createElement("button"); add.type = "button"; add.textContent = "+ Ajouter"; add.disabled = selections.length >= 5 || !selectionBridgeReady; add.onclick = () => setSelecting(true);
  heading.append(title, add); panel.append(heading);
  selections.forEach((item, index) => {
    const card = document.createElement("div"); card.className = "selection-card";
    const line = document.createElement("div"); line.className = "selection-card-title";
    const label = document.createElement("strong"); label.textContent = `${index + 1}. ${item.tag || "Élément"} · ${item.page}`;
    const remove = document.createElement("button"); remove.type = "button"; remove.textContent = "Retirer"; remove.onclick = () => { selections.splice(index, 1); renderSelections(); sendSelectionBridge("wpsass:markers", { targets: selections }); updateSelectionButton(); };
    line.append(label, remove);
    const excerpt = document.createElement("small"); excerpt.textContent = item.text || "Zone visuelle sélectionnée";
    const input = document.createElement("textarea"); input.rows = 2; input.maxLength = 1500; input.placeholder = "Que faut-il changer ici ?"; input.setAttribute("aria-label", `Modification de l’élément ${index + 1}`); input.value = item.instruction || ""; input.oninput = () => { item.instruction = input.value; };
    card.append(line, excerpt, input); panel.append(card);
  });
  $("messageText").placeholder = "Consigne générale facultative pour ces éléments…";
}
$("selectElement").onclick = () => setSelecting(!selectingElement);
$("siteFrame").addEventListener("load", () => { selectionBridgeReady = false; updateSelectionButton(); sendSelectionBridge("wpsass:ping"); });
window.addEventListener("message", (event) => {
  if (!selectedSite || event.origin !== selectedSite.url || event.source !== $("siteFrame").contentWindow || event.data?.token !== selectionBridgeToken) return;
  if (event.data.type === "wpsass:ready") {
    selectionBridgeReady = true; updateSelectionButton(); sendSelectionBridge("wpsass:markers", { targets: selections });
    if (selectingElement) sendSelectionBridge("wpsass:select", { enabled: true });
  } else if (event.data.type === "wpsass:cancel") setSelecting(false);
  else if (event.data.type === "wpsass:target" && selectingElement) {
    const target = event.data.target;
    if (!target || typeof target.page !== "string" || !target.page.startsWith("/") || target.page.startsWith("//") || typeof target.selector !== "string" || !target.selector || target.selector.length > 500) return;
    selections.push({ page: target.page.slice(0, 2048), selector: target.selector, elementor_id: String(target.elementor_id || "").slice(0, 80), tag: String(target.tag || "").slice(0, 32), text: String(target.text || "").slice(0, 180), instruction: "" });
    setSelecting(false); renderSelections(); sendSelectionBridge("wpsass:markers", { targets: selections }); setAssistantOpen(true);
    $("selectionDrafts").querySelector(".selection-card:last-child textarea")?.focus();
  }
});

function renderMessages(items) {
  const box = $("chatMessages");
  const current = box.dataset.last || "";
  const last = items.at(-1)?.id || "";
  if (current === last) return;
  box.replaceChildren();
  for (const msg of items) {
    const row = document.createElement("div"); row.className = `chat-message ${msg.role === "user" ? "user" : msg.role === "progress" ? "progress" : "assistant"}`;
    if (msg.role === "progress") { const heading = document.createElement("small"); heading.className = "progress-label"; heading.textContent = "Étape du travail"; row.append(heading); }
    const content = document.createElement("span"); content.textContent = msg.content; row.append(content);
    for (const target of msg.targets || []) {
      const detail = document.createElement("div"); detail.className = "sent-selection";
      detail.textContent = `◈ ${target.page} · ${target.instruction}`; row.append(detail);
    }
    for (const item of msg.attachments || []) {
      const file = document.createElement("span"); file.className = "sent-attachment";
      file.textContent = `↥ ${item.name} · ${Math.max(1, Math.round(item.size / 1024))} Ko`;
      row.append(file);
    }
    box.append(row);
  }
  if (!items.length) { const row = document.createElement("div"); row.className = "chat-message assistant"; row.textContent = "Bonjour ! Je prépare votre site. Dites-moi à tout moment ce que vous aimeriez changer."; box.append(row); }
  box.dataset.last = last; box.scrollTop = box.scrollHeight;
}

document.addEventListener("click", async (event) => {
  const action = event.target.closest("[data-action]")?.dataset.action;
  if (action === "auth") auth("login");
  if (action === "start") account ? show("createView") : auth("signup");
  if (action === "new-site") show("createView");
  if (action === "dashboard") dashboard();
  if (action === "billing") billing();
  if (action === "profile") profile();
  if (action === "admin") admin();
  if (action === "logout") { try { await api("/api/auth/logout", { method: "POST" }); } catch {} account = null; show("landing"); }
});
async function profile() {
  if (!account) return auth("login");
  show("profileView"); error("profileError", "");
  account = await api("/api/me");
  $("profileName").value = account.full_name || "";
  $("profileEmail").value = account.email;
  $("profilePhone").value = account.phone || "";
  $("profileNotice").textContent = account.impersonating ? "Quittez l’impersonation pour modifier votre propre profil." : account.verification_required && !account.email_verified ? "Votre adresse e-mail doit être vérifiée pour créer un site." : "";
  for (const field of document.querySelectorAll("#profileView input, #profileView button[type=submit]")) field.disabled = account.impersonating;
}
$("profileForm").addEventListener("submit", async (event) => {
  event.preventDefault(); error("profileError", "");
  try {
    const result = await api("/api/me/profile", { method: "PUT", body: JSON.stringify({ full_name: $("profileName").value, email: $("profileEmail").value, phone: $("profilePhone").value, current_password: $("profileCurrentPassword").value }) });
    $("profileCurrentPassword").value = ""; account = await api("/api/me");
    $("accountEmail").textContent = account.email;
    $("profileNotice").textContent = result.email_changed && account.verification_required ? result.verification_sent ? "Profil enregistré. Vérifiez la nouvelle adresse e-mail avec le lien reçu." : "Profil enregistré. L’e-mail de vérification n’a pas pu être envoyé ; vous pourrez le redemander depuis Mes sites." : "Profil enregistré.";
  } catch (e) { error("profileError", e.message); }
});
$("passwordForm").addEventListener("submit", async (event) => {
  event.preventDefault(); error("profileError", "");
  if ($("passwordNew").value !== $("passwordConfirm").value) return error("profileError", "Les nouveaux mots de passe ne correspondent pas.");
  try {
    await api("/api/me/password", { method: "PUT", body: JSON.stringify({ current_password: $("passwordCurrent").value, new_password: $("passwordNew").value }) });
    $("passwordForm").reset(); $("profileNotice").textContent = "Mot de passe modifié. Les autres sessions ont été déconnectées.";
  } catch (e) { error("profileError", e.message); }
});
$("accountMenuButton").onclick = () => { const opened = $("privateNav").classList.toggle("menu-open"); $("accountMenuButton").setAttribute("aria-expanded", String(opened)); };
$("authHelp").onclick = () => auth("recover");

$("authForm").addEventListener("submit", async (event) => {
  event.preventDefault(); error("authError", "");
  $("authSubmit").disabled = true;
  try {
    if (authMode === "recover") {
      await api("/api/auth/recovery", { method: "POST", body: JSON.stringify({ email: $("authEmail").value }) });
      $("authLead").textContent = "Si cette adresse possède un compte, un lien a été envoyé. Vérifiez aussi vos courriers indésirables.";
    } else if (authMode === "reset") {
      await api("/api/auth/reset", { method: "POST", body: JSON.stringify({ token: resetToken, password: $("authPassword").value }) });
      resetToken = null; auth("login"); $("authLead").textContent = "Mot de passe modifié. Connectez-vous avec le nouveau mot de passe.";
    } else {
      await api(authMode === "signup" ? "/api/auth/signup" : "/api/auth/login", { method: "POST", body: JSON.stringify({ email: $("authEmail").value, password: $("authPassword").value }) });
      account = await api("/api/me"); account.is_admin && !account.impersonating ? await admin() : await dashboard();
    }
  }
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

const MAX_CHAT_FILES = 5;
const MAX_CHAT_FILE_BYTES = 20 * 1024 * 1024;
function renderDraftFiles() {
  const box = $("attachmentDrafts"); box.replaceChildren(); box.hidden = !draftFiles.length;
  draftFiles.forEach((item, index) => {
    const chip = document.createElement("div"); chip.className = "attachment-chip";
    if (item.url) { const image = document.createElement("img"); image.src = item.url; image.alt = ""; chip.append(image); }
    const name = document.createElement("span"); name.textContent = `${item.file.name} · ${Math.max(1, Math.round(item.file.size / 1024))} Ko`;
    const remove = document.createElement("button"); remove.type = "button"; remove.textContent = "×"; remove.setAttribute("aria-label", `Retirer ${item.file.name}`);
    remove.onclick = () => { if (item.url) URL.revokeObjectURL(item.url); draftFiles.splice(index, 1); renderDraftFiles(); };
    chip.append(name, remove); box.append(chip);
  });
}
function addDraftFiles(files) {
  error("chatError", "");
  for (const file of files) {
    if (draftFiles.length >= MAX_CHAT_FILES) { error("chatError", "Cinq fichiers maximum par message."); break; }
    if (file.size > MAX_CHAT_FILE_BYTES) { error("chatError", `${file.name} dépasse 20 Mo.`); continue; }
    if (!/\.(png|jpe?g|webp|gif|avif|svg|pdf|docx?|odt|rtf|txt|md|csv|xlsx?|pptx?)$/i.test(file.name)) { error("chatError", `Format non accepté : ${file.name}.`); continue; }
    if (draftFiles.some((item) => item.file.name === file.name && item.file.size === file.size)) continue;
    draftFiles.push({ file, url: /\.(png|jpe?g|webp|gif|avif)$/i.test(file.name) ? URL.createObjectURL(file) : null });
  }
  renderDraftFiles();
}
$("attachFile").onclick = () => $("chatFileInput").click();
$("chatFileInput").onchange = () => { addDraftFiles(Array.from($("chatFileInput").files)); $("chatFileInput").value = ""; };
$("messageForm").addEventListener("dragover", (event) => { event.preventDefault(); event.dataTransfer.dropEffect = "copy"; });
$("messageForm").addEventListener("drop", (event) => { event.preventDefault(); addDraftFiles(Array.from(event.dataTransfer.files)); });
async function uploadChatFile(siteId, file) {
  const body = new FormData(); body.append("file", file, file.name);
  const response = await fetch(`/api/sites/${siteId}/uploads`, { method: "POST", credentials: "same-origin", body });
  if (!response.ok) {
    let detail = `Envoi impossible (${response.status})`;
    try { const data = await response.json(); if (typeof data.detail === "string") detail = data.detail; } catch {}
    throw new Error(detail);
  }
  return response.json();
}
$("messageForm").addEventListener("submit", async (event) => {
  event.preventDefault(); if (!selectedSite || (!$("messageText").value.trim() && !selections.length && !draftFiles.length)) return;
  const missingInstruction = selections.findIndex((item) => !item.instruction.trim());
  if (missingInstruction !== -1) { $("selectionDrafts").querySelectorAll(".selection-card textarea")[missingInstruction]?.focus(); alert("Décrivez le changement souhaité pour chaque élément sélectionné."); return; }
  const content = $("messageText").value.trim() || (draftFiles.length ? "Utilise les fichiers joints pour améliorer mon site et indique ce que tu as intégré." : "Modifie les éléments sélectionnés selon mes annotations.");
  const targets = selections.map((item) => ({ ...item, instruction: item.instruction.trim() }));
  const pending = [...draftFiles]; const siteId = selectedSite.id;
  const submit = $("messageSubmit"); submit.disabled = true; error("chatError", "");
  try {
    const attachments = [];
    for (let index = 0; index < pending.length; index++) {
      submit.textContent = `Envoi ${index + 1}/${pending.length}…`;
      const uploaded = await uploadChatFile(siteId, pending[index].file); attachments.push(uploaded.id);
    }
    submit.textContent = "Transmission…";
    await api(`/api/sites/${siteId}/messages`, { method: "POST", body: JSON.stringify({ content, targets, attachments }) });
    $("messageText").value = ""; draftFiles.forEach((item) => item.url && URL.revokeObjectURL(item.url)); draftFiles = []; renderDraftFiles(); selections = []; renderSelections(); sendSelectionBridge("wpsass:markers", { targets: [] }); updateSelectionButton(); refreshSite();
  } catch (e) { error("chatError", e.message); }
  finally { submit.disabled = false; submit.textContent = "Envoyer"; }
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
function adminField(label, name, value, type = "text") {
  const wrapper = document.createElement("label"); wrapper.textContent = label;
  const input = document.createElement("input"); input.name = name; input.type = type; input.value = value ?? ""; wrapper.append(input);
  return wrapper;
}
function formValues(form) { return Object.fromEntries(new FormData(form)); }
async function renderAdminSmtp() {
  const data = await api("/api/admin/smtp");
  const panel = $("adminDetail"); panel.replaceChildren(); panel.hidden = false; panel.classList.add("billing-admin");
  const title = document.createElement("h2"); title.textContent = "E-mails de la plateforme";
  const note = document.createElement("p"); note.textContent = "Ce SMTP sert à vérifier les adresses et à récupérer les comptes Wpsass. Les sites WordPress utilisent leurs propres paramètres. Sans SMTP, les inscriptions continuent et la vérification n’est pas exigée.";
  const form = document.createElement("form"); form.className = "admin-form";
  const enabledLabel = document.createElement("label"); enabledLabel.textContent = "Activer les e-mails de compte "; const enabled = document.createElement("input"); enabled.type = "checkbox"; enabled.name = "enabled"; enabled.checked = data.enabled; enabledLabel.append(enabled);
  const tlsLabel = document.createElement("label"); tlsLabel.textContent = "Chiffrement"; const tls = document.createElement("select"); tls.name = "tls_mode";
  for (const value of ["starttls", "ssl"]) { const option = document.createElement("option"); option.value = value; option.textContent = value; option.selected = data.tls_mode === value; tls.append(option); } tlsLabel.append(tls);
  form.append(enabledLabel, adminField("Serveur SMTP", "host", data.host), adminField("Port", "port", data.port, "number"), tlsLabel,
    adminField("Utilisateur SMTP (facultatif)", "username", data.username), adminField("Mot de passe SMTP (laisser vide pour conserver)", "password", "", "password"), adminField("Adresse expéditrice", "sender", data.sender, "email"));
  const secret = document.createElement("small"); secret.textContent = data.password_configured ? "Mot de passe enregistré de façon chiffrée." : "Aucun mot de passe enregistré.";
  const save = document.createElement("button"); save.type = "submit"; save.textContent = "Enregistrer le SMTP"; form.append(secret, save);
  form.onsubmit = async (event) => { event.preventDefault(); try { const values = formValues(form); await api("/api/admin/smtp", { method: "PUT", body: JSON.stringify({ ...values, enabled: enabled.checked, port: Number(values.port), password: values.password || null, host: values.host || null, username: values.username || null, sender: values.sender || null }) }); await renderAdminSmtp(); } catch (e) { error("adminError", e.message); } };
  const test = document.createElement("button"); test.type = "button"; test.textContent = "Envoyer un e-mail de test à mon adresse"; test.disabled = !data.ready;
  test.onclick = async () => { try { await api("/api/admin/smtp/test", { method: "POST" }); note.textContent = "E-mail de test envoyé. Vérifiez votre boîte de réception."; } catch (e) { error("adminError", e.message); } };
  panel.append(title, note, form, test);
}
async function adminUserAccess(user) {
  try {
    const data = await api("/api/admin/billing");
    const panel = $("adminDetail"); panel.replaceChildren(); panel.hidden = false;
    const title = document.createElement("h2"); title.textContent = `Accès de ${user.email}`;
    const state = document.createElement("p"); state.textContent = `Essai : ${dateLabel(user.billing.trial_ends_at)} · Abonnement : ${dateLabel(user.billing.subscription_ends_at)} · ${user.billing.site_limit} site(s) · E-mail ${user.email_verified ? "vérifié" : "non vérifié"}.`;
    const trialForm = document.createElement("form"); trialForm.className = "admin-form";
    trialForm.append(adminField("Jours d’essai à partir d’aujourd’hui", "days_from_now", "7", "number"));
    const trialSave = document.createElement("button"); trialSave.type = "submit"; trialSave.textContent = "Mettre à jour l’essai"; trialForm.append(trialSave);
    trialForm.onsubmit = async (event) => { event.preventDefault(); try { await api(`/api/admin/users/${user.id}/trial`, { method: "POST", body: JSON.stringify({ days_from_now: Number(formValues(trialForm).days_from_now) }) }); await renderAdminTab(); } catch (e) { error("adminError", e.message); } };
    const subForm = document.createElement("form"); subForm.className = "admin-form";
    const label = document.createElement("label"); label.textContent = "Offre à attribuer";
    const select = document.createElement("select"); select.name = "plan_id";
    const manual = document.createElement("option"); manual.value = ""; manual.textContent = "Accès manuel sans offre payante"; select.append(manual);
    for (const plan of data.plans) { const option = document.createElement("option"); option.value = plan.id; option.textContent = `${plan.name} · ${plan.site_limit} site(s)`; select.append(option); }
    label.append(select); subForm.append(label, adminField("Durée accordée en jours", "days", "30", "number"), adminField("Nombre de sites (accès manuel)", "site_limit", String(user.billing.site_limit || 3), "number"));
    const limit = subForm.elements.namedItem("site_limit"); limit.min = "1"; limit.max = "100";
    select.onchange = () => { limit.disabled = Boolean(select.value); };
    const grant = document.createElement("button"); grant.type = "submit"; grant.textContent = "Attribuer l’abonnement"; subForm.append(grant);
    subForm.onsubmit = async (event) => { event.preventDefault(); grant.disabled = true; try { const values = formValues(subForm); const result = await api(`/api/admin/users/${user.id}/subscription`, { method: "POST", body: JSON.stringify({ plan_id: values.plan_id || null, days: Number(values.days), site_limit: Number(values.site_limit || 3) }) }); state.textContent = `Abonnement actif jusqu’au ${dateLabel(result.current_period_end)}. Actualisez la liste pour voir le nouveau quota.`; grant.textContent = "Abonnement attribué"; } catch (e) { error("adminError", e.message); grant.disabled = false; } };
    panel.append(title, state, trialForm, subForm);
    if (user.verification_required && !user.email_verified) {
      const verified = document.createElement("button"); verified.type = "button"; verified.textContent = "Marquer l’e-mail comme vérifié";
      verified.onclick = async () => { try { await api(`/api/admin/users/${user.id}/verify-email`, { method: "POST" }); await renderAdminTab(); } catch (e) { error("adminError", e.message); } };
      panel.append(verified);
    }
    if (user.billing.subscribed) {
      const cancel = document.createElement("button"); cancel.type = "button"; cancel.textContent = "Désactiver l’abonnement";
      cancel.onclick = async () => { try { await api(`/api/admin/users/${user.id}/subscription/cancel`, { method: "POST" }); await renderAdminTab(); } catch (e) { error("adminError", e.message); } };
      panel.append(cancel);
    }
  } catch (e) { error("adminError", e.message); }
}
async function renderAdminBilling() {
  const data = await api("/api/admin/billing");
  const panel = $("adminDetail"); panel.replaceChildren(); panel.hidden = false; panel.classList.add("billing-admin");
  const settingsTitle = document.createElement("h2"); settingsTitle.textContent = "Réglages commerciaux";
  const settingsForm = document.createElement("form"); settingsForm.className = "admin-form";
  settingsForm.append(adminField("Durée de l’essai en jours", "trial_days", data.settings.trial_days, "number"), adminField("Sites autorisés pendant l’essai", "trial_site_limit", data.settings.trial_site_limit, "number"), adminField("Capacité totale de sites sur ce serveur", "global_site_limit", data.settings.global_site_limit, "number"), adminField("Sauvegardes maximum par site", "max_backups_per_site", data.settings.max_backups_per_site, "number"));
  const envLabel = document.createElement("label"); envLabel.textContent = "Environnement FedaPay";
  const env = document.createElement("select"); env.name = "fedapay_environment";
  for (const value of ["sandbox", "live"]) { const option = document.createElement("option"); option.value = value; option.textContent = value; option.selected = value === data.settings.fedapay_environment; env.append(option); } envLabel.append(env);
  settingsForm.append(envLabel, adminField("Clé publique FedaPay", "fedapay_public_key", data.settings.fedapay_public_key), adminField("Clé secrète FedaPay (laisser vide pour conserver)", "fedapay_secret_key", "", "password"));
  const saved = document.createElement("small"); saved.textContent = data.settings.fedapay_secret_configured ? "Clé secrète configurée." : "Clé secrète manquante.";
  const save = document.createElement("button"); save.type = "submit"; save.textContent = "Enregistrer les réglages"; settingsForm.append(saved, save);
  settingsForm.onsubmit = async (event) => { event.preventDefault(); try { const values = formValues(settingsForm); await api("/api/admin/billing/settings", { method: "PUT", body: JSON.stringify({ ...values, trial_days: Number(values.trial_days), trial_site_limit: Number(values.trial_site_limit), global_site_limit: Number(values.global_site_limit), max_backups_per_site: Number(values.max_backups_per_site), fedapay_secret_key: values.fedapay_secret_key || null }) }); await renderAdminBilling(); } catch (e) { error("adminError", e.message); } };
  const webhook = document.createElement("div"); webhook.className = "webhook-box";
  const webhookTitle = document.createElement("h3"); webhookTitle.textContent = "Webhook FedaPay";
  const instructions = document.createElement("p"); instructions.textContent = `URL : ${data.settings.webhook_url}. Configurez les événements transaction.approved et transaction.updated, puis ajoutez l’en-tête personnalisé X-Wpsass-Webhook-Key dans FedaPay. Autorisez aussi le domaine wpsass.it-sefako.com dans Applications avant de lancer Checkout.js.`;
  const rotate = document.createElement("button"); rotate.type = "button"; rotate.textContent = data.settings.webhook_configured ? "Renouveler la clé du webhook" : "Créer la clé du webhook";
  rotate.onclick = async () => { try { const result = await api("/api/admin/billing/webhook-token", { method: "POST" }); const field = document.createElement("input"); field.readOnly = true; field.value = result.token; field.setAttribute("aria-label", "Clé du webhook à copier maintenant"); webhook.append(field); field.select(); rotate.disabled = true; } catch (e) { error("adminError", e.message); } };
  webhook.append(webhookTitle, instructions, rotate);
  const plansTitle = document.createElement("h2"); plansTitle.textContent = "Offres";
  const planForm = document.createElement("form"); planForm.className = "admin-form"; planForm.dataset.planId = "";
  planForm.append(adminField("Nom de l’offre", "name", ""), adminField("Prix entier", "amount", "", "number"), adminField("Devise ISO", "currency", "XOF"), adminField("Durée en jours", "duration_days", "30", "number"), adminField("Nombre maximal de sites", "site_limit", "3", "number"));
  const enabledLabel = document.createElement("label"); enabledLabel.textContent = "Offre visible aux clients "; const enabled = document.createElement("input"); enabled.type = "checkbox"; enabled.name = "enabled"; enabledLabel.append(enabled); planForm.append(enabledLabel);
  const planSave = document.createElement("button"); planSave.type = "submit"; planSave.textContent = "Créer l’offre"; planForm.append(planSave);
  planForm.onsubmit = async (event) => { event.preventDefault(); try { const v = formValues(planForm); const body = { name: v.name, amount: Number(v.amount), currency: v.currency.toUpperCase(), duration_days: Number(v.duration_days), site_limit: Number(v.site_limit), enabled: enabled.checked }; await api(planForm.dataset.planId ? `/api/admin/billing/plans/${planForm.dataset.planId}` : "/api/admin/billing/plans", { method: planForm.dataset.planId ? "PUT" : "POST", body: JSON.stringify(body) }); await renderAdminBilling(); } catch (e) { error("adminError", e.message); } };
  const planList = document.createElement("div"); planList.className = "plan-list";
  for (const plan of data.plans) {
    const line = document.createElement("div"); line.className = "payment-row";
    const text = document.createElement("span"); text.textContent = `${plan.name} · ${money(plan.amount, plan.currency)} / ${plan.duration_days} jours · ${plan.site_limit} site(s) · ${plan.enabled ? "visible" : "masquée"}`;
    const edit = document.createElement("button"); edit.type = "button"; edit.textContent = "Modifier"; edit.onclick = () => { planForm.dataset.planId = plan.id; for (const [key, value] of Object.entries(plan)) { const input = planForm.elements.namedItem(key); if (input && key !== "enabled") input.value = value; } enabled.checked = plan.enabled; planSave.textContent = "Enregistrer l’offre"; planForm.scrollIntoView({ behavior: "smooth" }); };
    line.append(text, edit); planList.append(line);
  }
  panel.append(settingsTitle, settingsForm, webhook, plansTitle, planList, planForm);
  $("adminTable").replaceChildren();
  const paymentsTitle = document.createElement("h2"); paymentsTitle.textContent = "Paiements récents"; $("adminTable").append(paymentsTitle);
  for (const payment of data.payments) { const row = document.createElement("div"); row.className = "payment-row"; const label = document.createElement("span"); label.textContent = `${payment.email} · ${money(payment.amount, payment.currency)} · ${paymentStatus(payment.status)} · ${dateLabel(payment.created_at)}`; row.append(label); if (["pending", "declined", "canceled"].includes(payment.status)) { const button = document.createElement("button"); button.type = "button"; button.textContent = "Vérifier chez FedaPay"; button.onclick = async () => { try { await api(`/api/admin/billing/payments/${payment.id}/verify`, { method: "POST" }); await renderAdminBilling(); } catch (e) { error("adminError", e.message); } }; row.append(button); } $("adminTable").append(row); }
  const subsTitle = document.createElement("h2"); subsTitle.textContent = "Abonnements"; $("adminTable").append(subsTitle);
  for (const sub of data.subscriptions) { const row = document.createElement("div"); row.className = "payment-row"; row.textContent = `${sub.email} · ${sub.status} · jusqu’au ${dateLabel(sub.current_period_end)} · ${sub.site_limit} site(s)`; $("adminTable").append(row); }
}
async function admin() {
  if (!account?.is_admin) return dashboard();
  show("adminView"); error("adminError", "");
  try {
    const metrics = await api("/api/admin/overview");
    $("adminMetrics").replaceChildren();
    for (const [label, value] of [["Clients", metrics.users], ["Sites", metrics.sites], ["En ligne", metrics.published], ["En échec", metrics.failed], ["En attente", metrics.pending_jobs], ["En cours", metrics.running_jobs], ["Abonnements", metrics.active_subscriptions], ["Paiements", metrics.paid_payments]]) {
      const card = document.createElement("div"); const number = document.createElement("strong"); number.textContent = value; const name = document.createElement("span"); name.textContent = label; card.append(number, name); $("adminMetrics").append(card);
    }
    await renderCodexQuota();
    await renderAdminTab();
  } catch (e) { error("adminError", e.message); }
}
async function renderCodexQuota() {
  const box = $("codexQuota"); box.replaceChildren();
  const title = document.createElement("h2"); title.textContent = "Quota Codex du serveur";
  const refresh = document.createElement("button"); refresh.type = "button"; refresh.textContent = "Actualiser"; refresh.onclick = renderCodexQuota;
  box.append(title, refresh);
  try {
    const current = await api("/api/admin/codex/model");
    const form = document.createElement("form"); form.className = "admin-form";
    const label = document.createElement("label"); label.textContent = "Modèle Codex utilisé pour les prochains travaux";
    const input = document.createElement("select"); input.name = "model";
    const defaultOption = document.createElement("option"); defaultOption.value = ""; defaultOption.textContent = "Modèle par défaut du Codex CLI"; input.append(defaultOption);
    for (const model of current.models || []) {
      const option = document.createElement("option"); option.value = model.id; option.textContent = model.name === model.id ? model.id : `${model.name} (${model.id})`; option.disabled = current.stale; input.append(option);
    }
    if (current.model && !(current.models || []).some((model) => model.id === current.model)) {
      const previous = document.createElement("option"); previous.value = current.model; previous.textContent = `${current.model} (plus disponible)`; previous.disabled = true; input.append(previous);
    }
    input.value = current.model || "";
    const note = document.createElement("small"); note.textContent = current.stale ? "Catalogue Codex indisponible ou ancien. Actualisez dans quelques instants ; le modèle par défaut reste disponible." : "Les modèles sont fournis par le compte Codex connecté au serveur. Le changement s’applique aux nouvelles tâches.";
    const save = document.createElement("button"); save.type = "submit"; save.textContent = "Enregistrer le modèle";
    input.onchange = () => { save.disabled = !!input.selectedOptions[0]?.disabled; };
    input.onchange();
    label.append(input); form.append(label, note, save); box.append(form);
    form.onsubmit = async (event) => { event.preventDefault(); save.disabled = true; try { const result = await api("/api/admin/codex/model", { method: "PUT", body: JSON.stringify({ model: input.value || null }) }); input.value = result.model || ""; note.textContent = `Modèle enregistré : ${result.model || "défaut du CLI"}. Il sera utilisé pour les nouvelles tâches.`; error("adminError", ""); } catch (e) { error("adminError", e.message); } finally { save.disabled = false; } };
  } catch (e) { error("adminError", e.message); }
  try {
    const data = await api("/api/admin/codex/usage");
    const note = document.createElement("small");
    note.textContent = data.updated_at ? `${data.stale ? "Dernier relevé disponible" : "Mis à jour"} le ${new Date(data.updated_at).toLocaleString("fr-FR")}` : "En attente du premier relevé Codex.";
    box.append(note);
    if (!data.windows.length) return;
    const grid = document.createElement("div"); grid.className = "codex-quota-grid";
    for (const window of data.windows) {
      const card = document.createElement("div"); card.className = "codex-quota-window";
      const label = document.createElement("strong");
      label.textContent = window.duration_minutes === 10080 ? "Limite hebdomadaire" : window.duration_minutes >= 60 && window.duration_minutes % 60 === 0 ? `Limite sur ${window.duration_minutes / 60} h` : window.duration_minutes ? `Limite sur ${window.duration_minutes} min` : window.kind === "secondary" ? "Limite longue" : "Limite courte";
      const percent = document.createElement("span"); percent.textContent = `${new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 }).format(window.remaining_percent)} % restants`;
      const meter = document.createElement("meter"); meter.min = 0; meter.max = 100; meter.value = window.remaining_percent;
      const reset = document.createElement("small"); reset.textContent = window.resets_at ? `Réinitialisation le ${new Date(window.resets_at * 1000).toLocaleString("fr-FR")}` : "Date de réinitialisation indisponible";
      card.append(label, percent, meter, reset); grid.append(card);
    }
    box.append(grid);
  } catch { const note = document.createElement("small"); note.textContent = "Limites Codex indisponibles pour le moment."; box.append(note); }
}
async function renderAdminTab() {
  $("adminDetail").hidden = true; $("adminDetail").classList.toggle("billing-admin", adminTab === "billing"); $("adminTable").replaceChildren();
  $("adminMetrics").hidden = ["billing", "smtp"].includes(adminTab);
  $("adminTable").hidden = adminTab === "smtp";
  if (["billing", "smtp"].includes(adminTab)) $("adminTable").before($("adminDetail")); else $("adminTable").after($("adminDetail"));
  document.querySelectorAll("[data-admin-tab]").forEach((tab) => tab.classList.toggle("selected", tab.dataset.adminTab === adminTab));
  $("adminSearch").hidden = adminTab !== "users";
  try {
    if (adminTab === "billing") { await renderAdminBilling(); return; }
    if (adminTab === "smtp") { await renderAdminSmtp(); return; }
    if (adminTab === "users") {
      const users = await api(`/api/admin/users?search=${encodeURIComponent($("adminSearch").value)}`);
      for (const user of users) {
        const row = document.createElement("div"); row.className = "admin-row";
        row.append(adminCell(user.email), adminCell(user.is_admin ? "Administrateur" : user.deletion_pending ? "Suppression en cours" : (user.is_disabled ? "Suspendu" : "Client")), adminCell(`${user.sites} site(s)`), adminCell(new Date(user.created_at).toLocaleDateString("fr-FR")));
        if (!user.is_admin) {
          const actions = document.createElement("div"); actions.className = "admin-actions";
          if (!user.deletion_pending) {
            const button = document.createElement("button"); button.type = "button"; button.textContent = "Impersonate"; button.onclick = async () => { try { await api(`/api/admin/users/${user.id}/impersonate`, { method: "POST" }); account = await api("/api/me"); await dashboard(); } catch (e) { error("adminError", e.message); } };
            const toggle = document.createElement("button"); toggle.type = "button"; toggle.textContent = user.is_disabled ? "Réactiver" : "Suspendre"; toggle.onclick = async () => { try { await api(`/api/admin/users/${user.id}`, { method: "PATCH", body: JSON.stringify({ disabled: !user.is_disabled }) }); await renderAdminTab(); } catch (e) { error("adminError", e.message); } };
            const access = document.createElement("button"); access.type = "button"; access.textContent = "Essai / abonnement"; access.onclick = () => adminUserAccess(user);
            const remove = document.createElement("button"); remove.type = "button"; remove.textContent = "Supprimer"; remove.className = "danger-action"; remove.onclick = () => openClientDelete(user);
            actions.append(button, toggle, access, remove);
          }
          row.append(actions);
        }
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
    const quality = document.createElement("section"); const qualityTitle = document.createElement("h3"); qualityTitle.textContent = "Qualité du site"; const qualityContent = document.createElement("div"); renderQuality(qualityContent, data.quality); quality.append(qualityTitle, qualityContent); panel.append(quality);
    if (data.site.status === "stopped") { const start = document.createElement("button"); start.type = "button"; start.textContent = "Démarrer le site"; start.onclick = async () => { try { await api(`/api/admin/sites/${id}/start`, { method: "POST" }); admin(); } catch (e) { error("adminError", e.message); } }; panel.append(start); }
    else if (!["reserved", "provisioning", "stopping", "starting", "building", "updating", "reviewing"].includes(data.site.status)) { const stop = document.createElement("button"); stop.type = "button"; stop.textContent = "Arrêter le site"; stop.onclick = async () => { try { await api(`/api/admin/sites/${id}/stop`, { method: "POST" }); admin(); } catch (e) { error("adminError", e.message); } }; panel.append(stop); }
    const jobsTitle = document.createElement("h3"); jobsTitle.textContent = "Tâches"; panel.append(jobsTitle);
    for (const job of data.jobs) { const line = document.createElement("p"); line.textContent = `${job.kind} · ${job.status} · ${job.attempts} tentative(s)`; panel.append(line); }
    if (data.jobs[0]?.status === "failed") { const retry = document.createElement("button"); retry.type = "button"; retry.textContent = "Relancer la tâche"; retry.onclick = async () => { try { await api(`/api/admin/sites/${id}/retry`, { method: "POST" }); admin(); } catch (e) { error("adminError", e.message); } }; panel.append(retry); }
    const messagesTitle = document.createElement("h3"); messagesTitle.textContent = "Conversation récente"; panel.append(messagesTitle);
    for (const msg of data.messages) { const line = document.createElement("p"); line.textContent = `${msg.role} : ${msg.content}`; panel.append(line); }
  } catch (e) { error("adminError", e.message); }
}
function openClientDelete(user) {
  deletingClient = user;
  $("clientDeleteText").textContent = `${user.email} et ses ${user.sites} site(s) seront supprimés définitivement, avec leurs sauvegardes de site et accès WordPress. Les anciennes archives globales expirent selon leur durée de conservation.`;
  $("clientDeleteEmail").value = "";
  error("clientDeleteError", "");
  $("clientDeleteDialog").showModal();
}
$("closeClientDelete").onclick = () => $("clientDeleteDialog").close();
$("clientDeleteForm").onsubmit = async (event) => {
  event.preventDefault();
  if (!deletingClient) return;
  if ($("clientDeleteEmail").value.trim() !== deletingClient.email) return error("clientDeleteError", "Saisissez exactement l’adresse e-mail du client.");
  $("clientDeleteSubmit").disabled = true;
  try {
    await api(`/api/admin/users/${deletingClient.id}`, { method: "DELETE", body: JSON.stringify({ confirm_email: deletingClient.email }) });
    $("clientDeleteDialog").close();
    await renderAdminTab();
  } catch (e) { error("clientDeleteError", e.message); }
  finally { $("clientDeleteSubmit").disabled = false; }
};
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

(async () => {
  const fragment = new URLSearchParams(location.hash.slice(1));
  if (fragment.has("reset")) { resetToken = fragment.get("reset"); history.replaceState(null, "", location.pathname + location.search); auth("reset"); return; }
  if (fragment.has("verify")) {
    const token = fragment.get("verify"); history.replaceState(null, "", location.pathname + location.search);
    try { await api("/api/auth/verify", { method: "POST", body: JSON.stringify({ token }) }); try { account = await api("/api/me"); await dashboard(); } catch { auth("login"); $("authLead").textContent = "Adresse vérifiée. Connectez-vous pour continuer."; } }
    catch (e) { auth("login"); $("authLead").textContent = e.message; }
    return;
  }
  try { account = await api("/api/me"); if (new URLSearchParams(location.search).get("billing") === "return") { history.replaceState(null, "", "/"); billing(true); } else account.is_admin && !account.impersonating ? admin() : dashboard(); } catch { show("landing"); }
})();
