(() => {
    "use strict";
    const API = "/api/reminders";
    let reminders = [];
    let initialized = false;
    let pollingTimer = null;
    let editingId = null;
    let submitLabel = "";
    const $ = id => document.getElementById(id);

    async function request(url, options = {}) {
        const response = await fetch(url, {
            ...options,
            credentials: "same-origin",
            headers: {
                "Content-Type": "application/json",
                ...(options.headers || {})
            }
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(data.error || data.message || "Não foi possível concluir a operação.");
        }
        return data;
    }

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
        })[char]);
    }

    function formatDate(value) {
        const date = new Date(value);
        if (Number.isNaN(date.getTime())) return "Data não disponível";
        return date.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
    }

    function siteToast(message) {
        let toast = $("nexus-reminder-toast");
        if (!toast) {
            toast = document.createElement("div");
            toast.id = "nexus-reminder-toast";
            toast.setAttribute("role", "status");
            Object.assign(toast.style, {
                position: "fixed", right: "20px", bottom: "20px",
                zIndex: "99999", maxWidth: "min(360px, calc(100vw - 40px))",
                padding: "14px 18px", borderRadius: "12px",
                background: "#171522", color: "#fff",
                border: "1px solid #7657c8",
                boxShadow: "0 10px 35px rgba(0,0,0,.35)",
                fontSize: "14px", lineHeight: "1.45"
            });
            document.body.appendChild(toast);
        }
        toast.textContent = message;
        toast.hidden = false;
        clearTimeout(siteToast.timer);
        siteToast.timer = setTimeout(() => toast.remove(), 7000);
    }

    function render() {
        const list = $("reminders-list");
        const total = $("reminders-total");
        const pending = $("reminders-pending");
        if (!list) return;

        const active = reminders.filter(item => item.status === "pending");
        if (total) total.textContent = reminders.length;
        if (pending) pending.textContent = active.length;

        if (!reminders.length) {
            list.innerHTML = `<div class="reminders-empty">
                <div class="reminders-empty-icon">◷</div>
                <h3>Nenhum lembrete por enquanto</h3>
                <p>Seus compromissos aparecerão aqui.</p>
            </div>`;
            return;
        }

        list.innerHTML = reminders.map(item => {
            const status = item.status || "pending";
            const isPending = status === "pending";
            return `<article class="reminder-card">
                <div class="reminder-card-icon">◷</div>
                <div class="reminder-card-content">
                    <strong>${escapeHTML(item.content)}</strong>
                    <span>${escapeHTML(formatDate(item.due_at))}</span>
                    <small class="reminder-status ${escapeHTML(status)}">
                        ${isPending ? "Pendente" : status === "delivered" ? "Entregue" :
                          status === "processing" ? "Em processamento" : "Cancelado"}
                    </small>
                </div>
                ${isPending ? `<button class="reminder-edit"
                    data-edit-reminder="${escapeHTML(item.id)}"
                    title="Editar lembrete">✎</button><button class="reminder-cancel"
                    data-cancel-reminder="${escapeHTML(item.id)}"
                    title="Cancelar lembrete">×</button>` : ""}
            </article>`;
        }).join("");
    }

    async function load() {
        const list = $("reminders-list");
        if (!list) return;
        try {
            const result = await request(API);
            reminders = Array.isArray(result) ? result : (result.reminders || []);
            render();
        } catch (error) {
            list.innerHTML = `<div class="reminders-empty">
                <h3>Não foi possível carregar</h3>
                <p>${escapeHTML(error.message)}</p>
                <button id="reminders-retry" class="reminders-button">Tentar novamente</button>
            </div>`;
            $("reminders-retry")?.addEventListener("click", load);
        }
    }

    async function pollDue() {
        try {
            const due = await request(`${API}/due`, { method: "POST", body: "{}" });
            if (!Array.isArray(due) || !due.length) return;

            siteToast(due.length === 1
                ? `Lembrete: ${due[0].content}`
                : `${due.length} lembretes: ` + due.map(item => item.content).join(" • "));

            for (const item of due) {
                if ("Notification" in window && Notification.permission === "granted") {
                    try {
                        new Notification("NEXUS — Lembrete", {
                            body: String(item.content || ""),
                            tag: String(item.id || "")
                        });
                    } catch (error) {
                        console.warn("[NEXUS] Notificação do navegador indisponível:", error);
                    }
                }
            }

            // Só agora o servidor marca como entregue.
            await Promise.allSettled(due.map(item =>
                request(`${API}/${encodeURIComponent(item.id)}/ack`, {
                    method: "POST",
                    body: "{}"
                })
            ));
            await load();
        } catch (error) {
            console.debug("[NEXUS REMINDERS] Poll:", error.message);
        }
    }

    async function enableNotifications() {
        if (!("Notification" in window)) {
            siteToast("Este navegador não oferece notificações nativas.");
            return;
        }
        if (!window.isSecureContext) {
            siteToast("Notificações do navegador exigem HTTPS ou localhost.");
            return;
        }
        try {
            const permission = await Notification.requestPermission();
            siteToast(permission === "granted"
                ? "Notificações do navegador ativadas!"
                : "Permissão de notificações não concedida.");
        } catch {
            siteToast("Não foi possível solicitar a permissão de notificações.");
        }
    }

    function resetForm() {
        editingId = null;
        $("reminder-form")?.reset();
        const button = $("reminder-submit");
        if (button && submitLabel) button.textContent = submitLabel;
    }

    function startEdit(id) {
        const item = reminders.find(reminder => String(reminder.id) === String(id));
        if (!item || item.status !== "pending") return;

        const due = new Date(item.due_at);
        const contentInput = $("reminder-content");
        const dateInput = $("reminder-date");
        const timeInput = $("reminder-time");
        if (Number.isNaN(due.getTime()) || !contentInput || !dateInput || !timeInput) return;

        const pad = value => String(value).padStart(2, "0");
        editingId = item.id;
        contentInput.value = item.content || "";
        dateInput.value = `${due.getFullYear()}-${pad(due.getMonth() + 1)}-${pad(due.getDate())}`;
        timeInput.value = `${pad(due.getHours())}:${pad(due.getMinutes())}`;

        const button = $("reminder-submit");
        if (button) button.textContent = "Salvar alterações";
        const feedback = $("reminder-feedback");
        if (feedback) feedback.textContent = "Editando lembrete. Pressione Esc para cancelar.";

        contentInput.focus();
        $("reminder-form")?.scrollIntoView({ behavior: "smooth", block: "center" });
    }

    async function create(event) {
        event.preventDefault();
        const content = $("reminder-content")?.value.trim();
        const date = $("reminder-date")?.value;
        const time = $("reminder-time")?.value;
        const feedback = $("reminder-feedback");
        const button = $("reminder-submit");

        if (!content || !date || !time) {
            if (feedback) feedback.textContent = "Preencha a descrição, a data e o horário.";
            return;
        }
        const due = new Date(`${date}T${time}:00`);
        if (Number.isNaN(due.getTime()) || due <= new Date()) {
            if (feedback) feedback.textContent = "Escolha uma data e horário no futuro.";
            return;
        }

        if (button) button.disabled = true;
        if (feedback) feedback.textContent = "Salvando...";
        try {
            await request(editingId ? `${API}/${encodeURIComponent(editingId)}` : API, {
                method: editingId ? "PATCH" : "POST",
                body: JSON.stringify({
                    content, due_at: due.toISOString(),
                    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "America/Sao_Paulo"
                })
            });
            const wasEditing = Boolean(editingId);
            resetForm();
            if (feedback) {
                feedback.textContent = wasEditing
                    ? "Lembrete atualizado!"
                    : "Lembrete criado com sucesso!";
            }
            await load();
        } catch (error) {
            if (feedback) feedback.textContent = error.message;
        } finally {
            if (button) button.disabled = false;
        }
    }

    async function cancel(id) {
        if (!confirm("Deseja cancelar este lembrete?")) return;
        try {
            await request(`${API}/${encodeURIComponent(id)}`, { method: "DELETE" });
            if (String(editingId) === String(id)) resetForm();
            await load();
        } catch (error) {
            siteToast(error.message);
        }
    }

    function init() {
        if (initialized) return;
        initialized = true;
        submitLabel = $("reminder-submit")?.textContent || "";
        $("reminder-form")?.addEventListener("keydown", event => {
            if (event.key === "Escape" && editingId) {
                resetForm();
                const feedback = $("reminder-feedback");
                if (feedback) feedback.textContent = "Edição cancelada.";
            }
        });
        $("reminder-form")?.addEventListener("submit", create);
        $("reminder-notifications")?.addEventListener("click", enableNotifications);
        $("reminders-list")?.addEventListener("click", event => {
            const editButton = event.target.closest("[data-edit-reminder]");
            if (editButton) {
                startEdit(editButton.dataset.editReminder);
                return;
            }
            const button = event.target.closest("[data-cancel-reminder]");
            if (button) cancel(button.dataset.cancelReminder);
        });
        $("reminders-refresh")?.addEventListener("click", load);
        load();
        pollDue();
        pollingTimer = window.setInterval(pollDue, 15000);
    }

    window.NexusReminders = { init, load, pollDue };
})();