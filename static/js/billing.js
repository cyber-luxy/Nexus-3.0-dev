/* =========================================================
   NEXUS BILLING — tela "Plano e uso"
========================================================= */
(() => {
    "use strict";

    const $ = id => document.getElementById(id);

    function esc(value) {
        return String(value ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        }[char]));
    }

    function num(value) {
        return Number(value || 0).toLocaleString("pt-BR");
    }

    function money(cents) {
        return (Number(cents || 0) / 100).toLocaleString("pt-BR", {
            style: "currency",
            currency: "BRL"
        });
    }

    function day(iso) {
        if (!iso) return "";
        const date = new Date(iso);
        if (Number.isNaN(date.getTime())) return "";
        return date.toLocaleDateString("pt-BR", {
            day: "2-digit",
            month: "2-digit",
            year: "numeric"
        });
    }

    async function getJSON(url) {
        const response = await fetch(url, {
            credentials: "same-origin",
            headers: { Accept: "application/json" }
        });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json();
    }

    function meter(label, used, limit, hint) {
        const known = used !== null && used !== undefined;
        const pct = known && limit > 0
            ? Math.min(100, Math.round((used / limit) * 100))
            : 0;
        const state = pct >= 100 ? " is-full" : pct >= 80 ? " is-warn" : "";

        return `
            <div class="billing-meter${state}">
                <div class="billing-meter-top">
                    <span>${esc(label)}</span>
                    <strong>${known ? num(used) : "—"} / ${num(limit)}</strong>
                </div>
                <div class="billing-bar"><div class="billing-fill" style="width:${pct}%"></div></div>
                ${hint ? `<small>${esc(hint)}</small>` : ""}
            </div>`;
    }

    function feature(text, included) {
        return `<li class="${included ? "is-on" : "is-off"}">${included ? "✓" : "✕"} ${esc(text)}</li>`;
    }

    function statusLine(account) {
        const lines = [];

        if (account.pass) {
            lines.push(`Passe temporário do plano ${esc(account.pass.plan)} ativo até ${day(account.pass.expires_at)}.`);
        }

        if (account.status === "canceled" && account.current_period_end) {
            lines.push(`Assinatura cancelada: acesso até ${day(account.current_period_end)}.`);
        } else if (account.status === "past_due") {
            lines.push("Há um pagamento pendente na sua assinatura.");
        } else if (account.current_period_end) {
            lines.push(`Plano vigente até ${day(account.current_period_end)}.`);
        }

        return lines.map(line => `<p class="billing-status">${line}</p>`).join("");
    }

    function renderCurrent(account) {
        const usage = account.usage || {};
        const chat = usage.chat_messages || {};
        const credits = usage.creative_credits || {};
        const reminders = usage.reminders_pending || {};
        const memories = usage.memories || {};
        const features = account.features || {};
        const cost = account.credit_cost || {};

        const creditHint = credits.bonus_remaining
            ? `+ ${num(credits.bonus_remaining)} créditos extras disponíveis`
            : `Renova em ${day(credits.resets_at)}`;

        return `
            <div class="billing-card-head">
                <div>
                    <span class="billing-eyebrow">Seu plano</span>
                    <h2>${esc(account.plan_name)}</h2>
                </div>
            </div>
            ${statusLine(account)}
            <div class="billing-meters">
                ${meter("Mensagens hoje", chat.used, chat.limit, "Reinicia à meia-noite (horário de Brasília)")}
                ${meter("Créditos criativos no mês", credits.used, credits.limit, creditHint)}
                ${meter("Lembretes pendentes", reminders.used, reminders.limit)}
                ${meter("Memórias salvas", memories.used, memories.limit)}
            </div>
            <ul class="billing-features">
                ${feature("Edição de imagens (em breve)", features.image_edit)}
                ${feature("Geração de vídeos (em breve)", features.video)}
            </ul>
            <p class="billing-cost">
                Custo em créditos: imagem ${num(cost.image)} · edição de imagem ${num(cost.image_edit)} · vídeo ${num(cost.video)}
            </p>`;
    }

    function renderPlans(plans, currentCode) {
        return plans.map(plan => {
            const limits = plan.limits || {};
            const features = plan.features || {};
            const isCurrent = plan.code === currentCode;
            const free = !plan.price_month_cents;

            const yearly = plan.price_year_cents
                ? `<small>ou ${money(plan.price_year_cents)}/ano${plan.year_months_free ? ` (${plan.year_months_free} meses grátis)` : ""}</small>`
                : "";

            const action = isCurrent
                ? `<button type="button" class="billing-action" disabled>Seu plano atual</button>`
                : free
                    ? ""
                    : `<button type="button" class="billing-action" disabled title="Os pagamentos chegam em breve">Em breve</button>`;

            return `
                <article class="billing-plan${isCurrent ? " is-current" : ""}">
                    <h3>${esc(plan.name)}</h3>
                    <p class="billing-tagline">${esc(plan.tagline)}</p>
                    <p class="billing-price">
                        ${free ? "Grátis" : `${money(plan.price_month_cents)}<span>/mês</span>`}
                        ${yearly}
                    </p>
                    <ul class="billing-features">
                        <li class="is-on">✓ ${num(limits.chat_messages_per_day)} mensagens por dia</li>
                        <li class="is-on">✓ ${num(limits.creative_credits_per_month)} créditos criativos por mês</li>
                        <li class="is-on">✓ ${num(limits.reminders_pending_max)} lembretes pendentes</li>
                        <li class="is-on">✓ ${num(limits.memories_max)} memórias</li>
                        ${feature("Edição de imagens (em breve)", features.image_edit)}
                        ${feature("Geração de vídeos (em breve)", features.video)}
                    </ul>
                    ${action}
                </article>`;
        }).join("");
    }

    async function load() {
        const current = $("billing-current");
        const grid = $("billing-plans");
        if (!current || !grid) return;

        current.innerHTML = '<p class="billing-loading">Carregando…</p>';

        try {
            const [account, catalog] = await Promise.all([
                getJSON("/api/billing/me"),
                getJSON("/api/billing/plans")
            ]);

            current.innerHTML = renderCurrent(account);
            grid.innerHTML = renderPlans(catalog.plans || [], account.plan);
        } catch (error) {
            current.innerHTML = `
                <p class="billing-error">Não foi possível carregar seu plano agora.</p>
                <button type="button" class="billing-action" id="billing-retry">Tentar de novo</button>`;
            $("billing-retry")?.addEventListener("click", load);
            console.debug("[NEXUS BILLING]", error.message);
        }
    }

    window.NexusBilling = { load };
})();
