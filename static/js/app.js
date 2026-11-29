"use strict";


/* =========================================================
   NEXUS 3.0
========================================================= */

const state = {
    user: null,

    currentConversationId: null,
    currentConversation: null,

    conversations: [],
    memories: [],
    projects: [],

    pendingImage: null,

    sending: false,
    streamController: null,
    streamRequestId: 0,
    activeProjectId: null,
    lastUserMessage: null,

    device: null,
    status: null,

    selectedConversationMenuId: null,

    lastFirstTokenMs: null,
    lastDurationMs: null,

    authMode: "login"
};


/* =========================================================
   ELEMENTOS
========================================================= */

const $ = (selector) =>
    document.querySelector(selector);


const $$ = (selector) =>
    [...document.querySelectorAll(selector)];


const el = {
    authScreen: $("#auth-screen"),
    mainApp: $("#main-app"),

    authTitle: $("#auth-title"),
    authDescription: $("#auth-description"),
    authError: $("#auth-error"),
    authSwitch: $("#auth-switch"),

    loginForm: $("#login-form"),
    loginEmail: $("#login-email"),
    loginPassword: $("#login-password"),

    registerForm: $("#register-form"),
    registerName: $("#register-name"),
    registerEmail: $("#register-email"),
    registerPassword: $("#register-password"),

    sidebar: $("#sidebar"),
    sidebarOverlay: $("#sidebar-overlay"),
    sidebarCollapse: $("#sidebar-collapse"),
    desktopSidebarOpen: $("#desktop-sidebar-open"),

    menuButton: $("#menu-button"),
    mobileNew: $("#mobile-new"),

    newChat: $("#new-chat"),

    conversationList: $("#conversation-list"),
    conversationSearch: $("#conversation-search"),
    refreshConversations: $("#refresh-conversations"),

    chatTitle: $("#chat-title"),
    chatSubtitle: $("#chat-subtitle"),
    chatStateDot: $("#chat-state-dot"),

    renameChat: $("#rename-chat"),

    messages: $("#messages"),
    welcome: $("#welcome"),

    composer: $("#composer"),
    messageInput: $("#message-input"),
    send: $("#send-button"),

    composerStatus: $("#composer-status"),
    characterCounter: $("#character-counter"),

    attachButton: $("#attach-button"),
    fileInput: $("#file-input"),

    imagePreview: $("#image-preview"),
    previewImage: $("#preview-image"),
    removeImage: $("#remove-image"),

    captureButton: $("#capture-button"),
    screenShortcut: $("#screen-shortcut"),

    jumpBottom: $("#jump-bottom"),

    memoryBadge: $("#memory-count-badge"),
    memorySearch: $("#memory-search"),
    memorySummary: $("#memory-summary"),
    memoryList: $("#memory-list"),
    addMemory: $("#add-memory"),

    projectList: $("#project-list"),
    addProject: $("#add-project"),

    deviceGrid: $("#device-grid"),
    askAboutDevice: $("#ask-about-device"),
    deviceShortcut: $("#device-shortcut"),

    refreshStatus: $("#refresh-status"),
    statusOrb: $("#status-orb"),
    statusMainTitle: $("#status-main-title"),
    statusMainDescription: $("#status-main-description"),

    statusAi: $("#status-ai"),
    statusModel: $("#status-model"),
    statusDb: $("#status-db"),
    statusMemory: $("#status-memory"),
    statusNetwork: $("#status-network"),
    statusVersion: $("#status-version"),
    statusApi: $("#status-api"),
    statusLastCheck: $("#status-last-check"),

    sidebarStatusLight: $("#sidebar-status-light"),
    sidebarStatusTitle: $("#sidebar-status-title"),
    sidebarStatusSubtitle: $("#sidebar-status-subtitle"),

    accountAvatar: $("#account-avatar"),
    accountName: $("#account-name"),
    accountEmail: $("#account-email"),
    logout: $("#logout-button"),

    modalBackdrop: $("#modal-backdrop"),
    modal: $("#modal"),
    modalEyebrow: $("#modal-eyebrow"),
    modalTitle: $("#modal-title"),
    modalContent: $("#modal-content"),
    modalActions: $("#modal-actions"),
    modalClose: $("#modal-close"),

    conversationMenu: $("#conversation-menu"),
    conversationMenuRename: $("#conversation-menu-rename"),
    conversationMenuDelete: $("#conversation-menu-delete"),

    toast: $("#toast"),

    toolScreen: $("#tool-screen"),
    toolDevice: $("#tool-device"),
    toolMemory: $("#tool-memory"),
    toolNewChat: $("#tool-new-chat")
};


/* =========================================================
   API
========================================================= */

async function api(
    url,
    options = {}
) {
    const response = await fetch(
        url,
        {
            credentials: "same-origin",
            ...options,
            headers: {
                ...(options.body
                    ? {
                        "Content-Type":
                            "application/json"
                    }
                    : {}),
                ...(options.headers || {})
            }
        }
    );

    let data = null;

    try {
        data = await response.json();
    } catch {
        data = null;
    }

    if (!response.ok) {
        const error = new Error(
            data?.error ||
            `Erro HTTP ${response.status}`
        );

        error.status = response.status;
        error.data = data;

        throw error;
    }

    return data;
}


/* =========================================================
   UTILIDADES
========================================================= */

function escapeHTML(value = "") {
    return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}


function renderMarkdown(text = "") {
    let html = escapeHTML(text);

    const blocks = [];

    html = html.replace(
        /```([\s\S]*?)```/g,
        (_, code) => {
            const index = blocks.length;

            blocks.push(`<div class="nexus-code-block">
            <button class="nexus-code-copy" type="button"
                onclick="NexusCopyCode(this)">Copiar</button>
            <pre><code>${code.trim()}</code></pre>
        </div>`);

            return `%%BLOCK${index}%%`;
        }
    );

    html = html.replace(
        /`([^`\n]+)`/g,
        "<code>$1</code>"
    );

    html = html.replace(
        /\*\*([^*]+)\*\*/g,
        "<strong>$1</strong>"
    );

    html = html.replace(
        /\*([^*\n]+)\*/g,
        "<em>$1</em>"
    );

    html = html.replace(
        /^### (.+)$/gm,
        "<h3>$1</h3>"
    );

    html = html.replace(
        /^## (.+)$/gm,
        "<h2>$1</h2>"
    );

    html = html.replace(
        /^# (.+)$/gm,
        "<h1>$1</h1>"
    );

    html = html
        .split(/\n{2,}/)
        .map((part) => {
            if (
                part.startsWith("<h") ||
                part.startsWith("%%BLOCK")
            ) {
                return part;
            }

            return (
                "<p>" +
                part.replaceAll("\n", "<br>") +
                "</p>"
            );
        })
        .join("");

    blocks.forEach(
        (block, index) => {
            html = html.replace(
                `%%BLOCK${index}%%`,
                block
            );
        }
    );

    return html;
}


function toast(
    message,
    duration = 2600
) {
    el.toast.textContent = message;
    el.toast.classList.remove("hidden");

    clearTimeout(toast.timer);

    toast.timer = setTimeout(
        () => {
            el.toast.classList.add("hidden");
        },
        duration
    );
}


function sleep(ms) {
    return new Promise(
        resolve =>
            setTimeout(resolve, ms)
    );
}


function scrollBottom(
    behavior = "smooth"
) {
    el.messages.scrollTo({
        top: el.messages.scrollHeight,
        behavior
    });
}


function initials(name = "N") {
    return name
        .trim()
        .slice(0, 1)
        .toUpperCase() || "N";
}


function formatMs(ms) {
    if (
        ms === null ||
        ms === undefined
    ) {
        return "—";
    }

    if (ms < 1000) {
        return `${ms} ms`;
    }

    return `${(ms / 1000).toFixed(2)} s`;
}


/* =========================================================
   AUTH
========================================================= */

function showAuth() {
    el.mainApp.classList.add("hidden");
    el.authScreen.classList.remove("hidden");
}


function showApplication() {
    el.authScreen.classList.add("hidden");
    el.mainApp.classList.remove("hidden");
}


function setAuthError(message = "") {
    if (!message) {
        el.authError.classList.add("hidden");
        el.authError.textContent = "";
        return;
    }

    el.authError.textContent = message;
    el.authError.classList.remove("hidden");
}


function setAuthMode(mode) {
    state.authMode = mode;

    if (typeof resetUI !== "undefined") {
        resetUI.forgotForm?.classList.add("hidden");
        resetUI.resetForm?.classList.add("hidden");
        resetUI.forgotButton?.classList.toggle(
            "hidden",
            mode !== "login"
        );
        el.authSwitch?.classList.remove("hidden");
    }

    setAuthError();

    const register =
        mode === "register";

    el.loginForm.classList.toggle(
        "hidden",
        register
    );

    el.registerForm.classList.toggle(
        "hidden",
        !register
    );

    if (register) {
        el.authTitle.textContent =
            "Criar conta";

        el.authDescription.textContent =
            "Crie sua conta pessoal da Nexus.";

        el.authSwitch.innerHTML =
            `Já possui uma conta?
             <strong>Entrar</strong>`;
    } else {
        el.authTitle.textContent =
            "Bem-vindo";

        el.authDescription.textContent =
            "Entre na sua conta para continuar.";

        el.authSwitch.innerHTML =
            `Não tem uma conta?
             <strong>Criar conta</strong>`;
    }
}


async function checkAuth() {
    try {
        const result =
            await api("/api/auth/me");

        if (
            result.authenticated &&
            result.user
        ) {
            state.user = result.user;

            showApplication();
            renderAccount();

            await initializeApp();

            return;
        }
    } catch (error) {
        console.error(
            "[NEXUS AUTH]",
            error
        );
    }

    showAuth();
}


async function login(event) {
    event.preventDefault();

    setAuthError();

    try {
        const result =
            await api(
                "/api/auth/login",
                {
                    method: "POST",
                    body: JSON.stringify({
                        email:
                            el.loginEmail.value,
                        password:
                            el.loginPassword.value
                    })
                }
            );

        state.user = result.user;

        showApplication();
        renderAccount();

        await initializeApp();

    } catch (error) {
        setAuthError(error.message);
    }
}


async function register(event) {
    event.preventDefault();

    setAuthError();

    try {
        const result =
            await api(
                "/api/auth/register",
                {
                    method: "POST",
                    body: JSON.stringify({
                        username:
                            el.registerName.value,
                        email:
                            el.registerEmail.value,
                        password:
                            el.registerPassword.value
                    })
                }
            );

        state.user = result.user;

        showApplication();
        renderAccount();

        await initializeApp();

    } catch (error) {
        setAuthError(error.message);
    }
}


async function logout() {
    if (state.sending) {
        stopStreamingResponse();
    }

    try {
        await api(
            "/api/auth/logout",
            {
                method: "POST"
            }
        );
    } catch {
        // sessão local será limpa mesmo assim
    }

    state.user = null;
    state.currentConversationId = null;
    state.conversations = [];
    state.memories = [];
    state.projects = [];

    resetChat();

    showAuth();
}


function renderAccount() {
    if (!state.user) {
        return;
    }

    el.accountName.textContent =
        state.user.username ||
        "Usuário";

    el.accountEmail.textContent =
        state.user.email ||
        "";

    el.accountAvatar.textContent =
        initials(
            state.user.username
        );
}


/* =========================================================
   NAVEGAÇÃO
========================================================= */

function showPage(pageName) {
    $$(".page").forEach(
        page => {
            page.classList.remove("active");
        }
    );

    $$(".nav-button").forEach(
        button => {
            button.classList.toggle(
                "active",
                button.dataset.page ===
                    pageName
            );
        }
    );

    const page =
        $(`#page-${pageName}`);

    if (page) {
        page.classList.add("active");
    }

    closeMobileSidebar();

    if (pageName === "memories") {
        loadMemories();
    }

    if (pageName === "projects") {
        loadProjects();
    }

    if (pageName === "device") {
        renderDevice();
    }

    if (pageName === "status") {
        loadStatus();
    }

    if (pageName === "billing") {
        window.NexusBilling?.load();
    }

    if (pageName === "reminders") {
        window.NexusReminders?.load();
    }
}


function openMobileSidebar() {
    el.sidebar.classList.add(
        "mobile-open"
    );

    el.sidebarOverlay.classList.add(
        "active"
    );
}


function closeMobileSidebar() {
    el.sidebar.classList.remove(
        "mobile-open"
    );

    el.sidebarOverlay.classList.remove(
        "active"
    );
}


/* =========================================================
   DEVICE
========================================================= */

function collectDeviceInfo() {
    const connection =
        navigator.connection ||
        navigator.mozConnection ||
        navigator.webkitConnection;

    return {
        platform:
            navigator.userAgent,

        language:
            navigator.language,

        logical_processors:
            navigator.hardwareConcurrency ||
            null,

        memory_gb:
            navigator.deviceMemory ||
            null,

        screen_width:
            screen.width,

        screen_height:
            screen.height,

        viewport_width:
            innerWidth,

        viewport_height:
            innerHeight,

        pixel_ratio:
            devicePixelRatio,

        touch_points:
            navigator.maxTouchPoints || 0,

        online:
            navigator.onLine,

        connection_type:
            connection?.effectiveType ||
            null,

        connection_downlink:
            connection?.downlink ||
            null,

        timezone:
            Intl
                .DateTimeFormat()
                .resolvedOptions()
                .timeZone
    };
}


function renderDevice() {
    state.device =
        collectDeviceInfo();

    const labels = {
        platform: "Navegador / sistema",
        language: "Idioma",
        logical_processors:
            "Processadores lógicos",
        memory_gb:
            "Memória aproximada",
        screen_width:
            "Largura da tela",
        screen_height:
            "Altura da tela",
        viewport_width:
            "Viewport — largura",
        viewport_height:
            "Viewport — altura",
        pixel_ratio:
            "Pixel ratio",
        touch_points:
            "Pontos de toque",
        online:
            "Internet",
        connection_type:
            "Tipo de conexão",
        connection_downlink:
            "Downlink",
        timezone:
            "Fuso horário"
    };

    el.deviceGrid.innerHTML =
        Object.entries(state.device)
            .map(
                ([key, value]) => `
                    <div class="device-card">
                        <span>
                            ${escapeHTML(
                                labels[key] ||
                                key
                            )}
                        </span>

                        <strong>
                            ${escapeHTML(
                                String(
                                    value ?? "Indisponível"
                                )
                            )}
                        </strong>
                    </div>
                `
            )
            .join("");
}


/* =========================================================
   CONVERSAS
========================================================= */

async function loadConversations() {
    try {
        state.conversations =
            await api(
                "/api/conversations"
            );

        renderConversations();

    } catch (error) {
        console.error(
            "[NEXUS CONVERSATIONS]",
            error
        );
    }
}


function renderConversations(
    list = state.conversations
) {
    if (!list.length) {
        el.conversationList.innerHTML =
            `
            <div style="
                padding:15px 10px;
                color:#777482;
                font-size:11px;
            ">
                Nenhuma conversa ainda.
            </div>
            `;

        return;
    }

    el.conversationList.innerHTML =
        list
            .map(
                conversation => `
                <div
                    class="conversation-item ${
                        String(conversation.id) ===
                        String(
                            state.currentConversationId
                        )
                            ? "active"
                            : ""
                    }"
                    data-id="${escapeHTML(
                        conversation.id
                    )}"
                >
                    <button
                        class="conversation-open"
                        data-id="${escapeHTML(
                            conversation.id
                        )}"
                    >
                        ${escapeHTML(
                            conversation.title ||
                            "Nova conversa"
                        )}
                    </button>

                    <button
                        class="conversation-more"
                        data-id="${escapeHTML(
                            conversation.id
                        )}"
                    >                        •••
                    </button>
                </div>
                `
            )
            .join("");
}


async function createNewChat() {
    if (state.sending) {
        stopStreamingResponse();
    }

    state.currentConversationId =
        null;

    state.currentConversation =
        null;

    state.activeProjectId = null;
    delete el.messageInput.dataset.projectId;

    resetChat();

    showPage("chat");

    renderConversations();

    el.messageInput.focus();
}


async function openConversation(id) {
    if (state.sending) {
        stopStreamingResponse();
    }

    const conversation =
        state.conversations.find(
            item =>
                String(item.id) ===
                String(id)
        );

    if (!conversation) {
        return;
    }

    state.currentConversationId =
        conversation.id;

    state.currentConversation =
        conversation;

    state.activeProjectId =
        conversation.project_id || null;

    if (state.activeProjectId) {
        el.messageInput.dataset.projectId =
            state.activeProjectId;
    } else {
        delete el.messageInput.dataset.projectId;
    }

    el.chatTitle.textContent =
        conversation.title ||
        "Nova conversa";

    el.welcome.classList.add(
        "hidden"
    );

    el.messages.innerHTML = "";

    try {
        const messages =
            await api(
                `/api/conversations/${id}/messages`
            );

        if (!messages.length) {
            resetChat(false);
            return;
        }

        messages.forEach(
            message => {
                appendMessage(
                    message.role,
                    message.content,
                    {
                        messageId:
                            message.id
                    }
                );
            }
        );

        scrollBottom("auto");

    } catch (error) {
        toast(error.message);
    }

    renderConversations();
    showPage("chat");
}


function resetChat(
    resetTitle = true
) {
    el.messages.innerHTML = "";
    el.messages.appendChild(
        el.welcome
    );

    el.welcome.classList.remove(
        "hidden"
    );

    if (resetTitle) {
        el.chatTitle.textContent =
            "Nova conversa";
    }

    el.chatSubtitle.textContent =
        "NEXUS pronta";

    setComposerStatus(
        "NEXUS pode cometer erros."
    );
}


/* =========================================================
   MENSAGENS
========================================================= */

function appendMessage(
    role,
    content,
    options = {}
) {
    el.welcome.classList.add(
        "hidden"
    );

    const row =
        document.createElement("div");

    row.className =
        `message-row ${role}`;

    if (options.messageId) {
        row.dataset.messageId =
            options.messageId;
    }

    const inner =
        document.createElement("div");

    inner.className =
        "message-inner";

    const bubble =
        document.createElement("div");

    bubble.className =
        "message-bubble";

    if (role === "assistant") {
        const label =
            document.createElement("div");

        label.className =
            "assistant-label";

        label.textContent =
            "NEXUS";

        inner.appendChild(label);

        bubble.innerHTML =
            renderMarkdown(content);

    } else {
        bubble.textContent =
            content;
    }

    inner.appendChild(bubble);
    const actions = document.createElement("div");
    actions.className = "message-actions";



    if (
        role === "user" &&
        options.messageId
    ) {
        const edit =
            document.createElement("button");

        edit.className =
            "message-action";

        edit.textContent =
            "Editar";

        edit.onclick =
            () => editMessage(
                options.messageId,
                content
            );

        actions.appendChild(edit);
    }

    inner.appendChild(actions);

    row.appendChild(inner);

    el.messages.appendChild(row);

    return {
        row,
        bubble
    };
}


function createStreamingMessage() {
    const result =
        appendMessage(
            "assistant",
            ""
        );

    result.bubble.classList.add(
        "streaming-cursor"
    );

    return result;
}


function renderStreamingText(
    bubble,
    text
) {
    bubble.innerHTML =
        renderMarkdown(text);
}


async function editMessage(
    messageId,
    currentContent
) {
    openModal({
        eyebrow: "MENSAGEM",
        title: "Editar mensagem",

        content: `
            <label class="modal-field">
                <span>Mensagem</span>

                <textarea
                    id="edit-message-input"
                >${escapeHTML(
                    currentContent
                )}</textarea>
            </label>
        `,

        actions: [
            {
                label: "Cancelar",
                type: "secondary",
                action: closeModal
            },
            {
                label: "Salvar",
                type: "primary",

                action: async () => {
                    const value =
                        $("#edit-message-input")
                            .value
                            .trim();

                    if (!value) {
                        return;
                    }

                    try {
                        await api(
                            `/api/messages/${messageId}`,
                            {
                                method: "PATCH",
                                body:
                                    JSON.stringify({
                                        content:
                                            value
                                    })
                            }
                        );

                        closeModal();

                        await openConversation(
                            state.currentConversationId
                        );

                        toast(
                            "Mensagem atualizada."
                        );

                    } catch (error) {
                        toast(error.message);
                    }
                }
            }
        ]
    });
}


/* =========================================================
   COMPOSER
========================================================= */

function autoResizeInput() {
    el.messageInput.style.height =
        "auto";

    el.messageInput.style.height =
        Math.min(
            el.messageInput.scrollHeight,
            180
        ) + "px";

    el.characterCounter.textContent =
        `${el.messageInput.value.length} / 16000`;
}


function setComposerStatus(text) {
    el.composerStatus.textContent =
        text;
}


function setSendButtonMode(mode) {
    if (mode === "stop") {
        el.send.textContent = "■";
        el.send.classList.add("stop");
        el.send.title =
            "Parar resposta";
    } else {
        el.send.textContent = "↑";
        el.send.classList.remove(
            "stop"
        );

        el.send.title = "Enviar";
    }
}


function stopStreamingResponse() {
    const controller =
        state.streamController;

    setComposerStatus(
        "Interrompendo resposta..."
    );

    if (controller) {
        controller.abort();
    }
}


/* =========================================================
   STREAM
========================================================= */

async function readStreamingResponse(
    response,
    onEvent
) {
    if (!response.body) {
        throw new Error(
            "O navegador não recebeu o stream."
        );
    }

    const reader =
        response.body.getReader();

    const decoder =
        new TextDecoder("utf-8", { fatal: false });

    let buffer = "";

    while (true) {
        const {
            value,
            done
        } = await reader.read();

        if (done) {
            break;
        }

        buffer += decoder.decode(
            value,
            {
                stream: true
            }
        );

        const lines =
            buffer.split("\n");

        buffer =
            lines.pop() || "";

  for (const line of lines) {
    if (!line.trim()) {
        continue;
    }

    let event;

    try {
        event = JSON.parse(line);
    } catch {
        continue;
    }

    await onEvent(event);

    if (event.type === "done") {
        await reader.cancel();
        return;
    }
}
    }

    if (buffer.trim()) {
        try {
            await onEvent(
                JSON.parse(buffer)
            );
        } catch {
            // ignora fragmento incompleto
        }
    }
}


/* =========================================================
   ENVIAR MENSAGEM
========================================================= */

async function sendMessage(
    forcedMessage = null
) {
    if (state.sending) {
        return;
    }

    const message =
        forcedMessage !== null
            ? String(forcedMessage)
            : el.messageInput.value.trim();

    if (
        !message &&
        !state.pendingImage
    ) {
        return;
    }

    const image =
        state.pendingImage;

    el.messageInput.value = "";
    autoResizeInput();

    clearPendingImage();

    appendMessage(
        "user",
        message ||
        "[Imagem enviada]"
    );

    scrollBottom();

    state.sending = true;
    window.NexusNeural?.setState("thinking");
    state.lastUserMessage =
        message || null;

    const requestId =
        ++state.streamRequestId;

    const controller =
        new AbortController();

    state.streamController =
        controller;

    setSendButtonMode("stop");

    setComposerStatus(
        "NEXUS está pensando..."
    );

    const streamMessage =
        createStreamingMessage();

    let fullText = "";

    let renderTimer = null;

    const scheduleRender =
        () => {
            if (renderTimer) {
                return;
            }

            renderTimer =
                setTimeout(
                    () => {
                        renderTimer = null;

                        renderStreamingText(
                            streamMessage.bubble,
                            fullText
                        );

                        scrollBottom(
                            "auto"
                        );
                    },
                    70
                );
        };

    try {
        const response =
            await fetch(
                "/api/chat/stream",
                {
                    method: "POST",

                    credentials:
                        "same-origin",

                    headers: {
                        "Content-Type":
                            "application/json"
                    },

                    signal:
                        controller.signal,

                    body:
                        JSON.stringify({
                            message,
                            image,

                            conversation_id:
                                state
                                    .currentConversationId,

                            project_id:
                                state.activeProjectId ||
                                el.messageInput.dataset.projectId ||
                                null,

                            device:
                                collectDeviceInfo()
                        })
                }
            );

        if (!response.ok) {
            let data = null;

            try {
                data =
                    await response.json();
            } catch {
                data = null;
            }

            if (
                response.status === 401
            ) {
                showAuth();

                throw new Error(
                    "Sua sessão expirou."
                );
            }

            throw new Error(
                data?.error ||
                `Erro HTTP ${response.status}`
            );
        }
        console.log("[TESTE] Iniciando leitura do stream");
        await readStreamingResponse(
            response,

            async event => {
                if (
                    requestId !==
                    state.streamRequestId
                ) {
                    return;
                }

                if (
                    event.type ===
                    "start"
                ) {
                    if (
                        event.conversation_id
                    ) {
                        state.currentConversationId =
                            event.conversation_id;
                    }

                    return;
                }


                if (
                    event.type ===
                    "delta"
                ) {
                    fullText +=
                        event.text || "";

                    scheduleRender();

                    return;
                }


                if (
                    event.type ===
                    "memory_saved"
                ) {
                    await loadMemories();

                    toast(
                        "Memória salva."
                    );

                    return;
                }


                if (
                    event.type ===
                    "done"
                ) {
                    state.lastFirstTokenMs =
                        event.first_token_ms ??
                        null;

                    state.lastDurationMs =
                        event.duration_ms ??
                        null;

                    return;
                }


                if (
                    event.type ===
                    "error"
                ) {
                    const serverDetails = event.details || "";

                    console.error(
                        "[NEXUS STREAM] ERRO REAL DO SERVIDOR:",
                        serverDetails || "Detalhes não fornecidos."
                    );

                    throw new Error(
                        serverDetails
                            ? `${event.error || "Erro durante a resposta."} | Detalhes: ${serverDetails}`
                            : event.error || "Erro durante a resposta."
                    );
                }
            }
        );


        console.log("[TESTE] Leitura do stream terminou");
        if (renderTimer) {
            clearTimeout(renderTimer);
            renderTimer = null;
        }

        renderStreamingText(
            streamMessage.bubble,
            fullText
        );

        streamMessage.bubble
            .classList
            .remove(
                "streaming-cursor"
            );

        window.NexusNeural?.setState("completed");

        setComposerStatus(
            state.lastFirstTokenMs
                ? `Primeiro token em ${
                    formatMs(
                        state.lastFirstTokenMs
                    )
                }`
                : "Resposta concluída"
        );

        // Libera o envio antes de atualizar as conversas
        state.sending = false;
        state.streamController = null;
        setSendButtonMode("send");

        // Atualiza as conversas sem bloquear o envio
        void loadConversations();

        const conversation =
            state.conversations.find(
                item =>
                    String(item.id) ===
                    String(
                        state.currentConversationId
                    )
            );

        if (conversation) {
            state.currentConversation =
                conversation;

            el.chatTitle.textContent =
                conversation.title;
        }

    } catch (error) {

        if (
            error.name ===
            "AbortError"
        ) {
            window.NexusNeural?.setState("idle");
            streamMessage.bubble
                .classList
                .remove(
                    "streaming-cursor"
                );

            return;
        }

        window.NexusNeural?.setState("error");

        console.error(
            "[NEXUS STREAM]",
            error
        );

        streamMessage.bubble
            .classList
            .remove(
                "streaming-cursor"
            );

        if (!fullText) {
            streamMessage.bubble
                .textContent =
                    `Não consegui concluir: ${
                        error.message
                    }`;
        }

        setComposerStatus(
            "Erro na resposta"
        );

        toast(error.message);

    } finally {

        if (
            state.streamController ===
            controller &&
            requestId ===
            state.streamRequestId
        ) {
            state.streamController =
                null;

            state.sending =
                false;

            setSendButtonMode(
                "send"
            );
        }
    }
}


function handleSendButtonClick() {
    if (state.sending) {
        stopStreamingResponse();
        return;
    }

    sendMessage();
}


async function regenerateLastResponse() {
    if (state.sending) {
        return;
    }

    let message =
        state.lastUserMessage;

    if (
        !message &&
        state.currentConversationId
    ) {
        try {
            const messages =
                await api(
                    `/api/conversations/${state.currentConversationId}/messages`
                );

            const lastUser =
                [...messages]
                    .reverse()
                    .find(
                        item =>
                            item.role ===
                            "user"
                    );

            message =
                lastUser?.content ||
                null;

        } catch (error) {
            toast(error.message);
            return;
        }
    }

    if (!message) {
        toast(
            "Não encontrei uma mensagem para regenerar."
        );
        return;
    }

    toast(
        "Gerando uma nova resposta..."
    );

    await sendMessage(message);
}


/* =========================================================
   IMAGENS
========================================================= */

function fileToDataURL(file) {
    return new Promise(
        (resolve, reject) => {
            const reader =
                new FileReader();

            reader.onload =
                () =>
                    resolve(
                        reader.result
                    );

            reader.onerror =
                reject;

            reader.readAsDataURL(
                file
            );
        }
    );
}


async function selectImage(file) {
    if (!file) {
        return;
    }

    if (
        !file.type.startsWith(
            "image/"
        )
    ) {
        toast(
            "Selecione uma imagem."
        );

        return;
    }

    if (
        file.size >
        9 * 1024 * 1024
    ) {
        toast(
            "A imagem é grande demais."
        );

        return;
    }

    state.pendingImage =
        await fileToDataURL(file);

    el.previewImage.src =
        state.pendingImage;

    el.imagePreview.classList
        .remove("hidden");
}


function clearPendingImage() {
    state.pendingImage = null;

    el.previewImage.removeAttribute(
        "src"
    );

    el.imagePreview.classList
        .add("hidden");

    el.fileInput.value = "";
}


/* =========================================================
   SCREEN CAPTURE
========================================================= */

async function captureScreen() {
    if (
        !navigator.mediaDevices ||
        !navigator.mediaDevices
            .getDisplayMedia
    ) {
        toast(
            "Captura de tela não suportada."
        );

        return;
    }

    let stream;

    try {
        stream =
            await navigator
                .mediaDevices
                .getDisplayMedia({
                    video: true,
                    audio: false
                });

        const video =
            document.createElement(
                "video"
            );

        video.srcObject = stream;

        await video.play();

        await sleep(250);

        const canvas =
            document.createElement(
                "canvas"
            );

        canvas.width =
            video.videoWidth;

        canvas.height =
            video.videoHeight;

        const ctx =
            canvas.getContext("2d");

        ctx.drawImage(
            video,
            0,
            0,
            canvas.width,
            canvas.height
        );

        state.pendingImage =
            canvas.toDataURL(
                "image/jpeg",
                0.82
            );

        el.previewImage.src =
            state.pendingImage;

        el.imagePreview.classList
            .remove("hidden");

        showPage("chat");

        toast(
            "Captura adicionada."
        );

    } catch (error) {
        if (
            error.name !==
            "NotAllowedError"
        ) {
            toast(
                "Não foi possível capturar a tela."
            );
        }
    } finally {
        if (stream) {
            stream
                .getTracks()
                .forEach(
                    track =>
                        track.stop()
                );
        }
    }
}


/* =========================================================
   MEMÓRIAS
========================================================= */

async function loadMemories() {
    try {
        state.memories =
            await api(
                "/api/memories"
            );

        renderMemories();

    } catch (error) {
        console.error(
            "[NEXUS MEMORY]",
            error
        );
    }
}


function renderMemories(
    list = state.memories
) {
    el.memoryBadge.textContent =
        state.memories.length;

    el.memorySummary.textContent =
        state.memories.length
            ? `${state.memories.length} memória(s) armazenada(s) nesta conta.`
            : "Nenhuma memória armazenada nesta conta.";

    if (!list.length) {
        el.memoryList.innerHTML =
            `
            <div class="summary-card">
                Nenhuma memória encontrada.
            </div>
            `;

        return;
    }

    el.memoryList.innerHTML =
        list
            .map(
                memory => `
                <article
                    class="memory-card"
                    data-id="${memory.id}"
                >
                    <h3>
                        ${escapeHTML(
                            memory.category ||
                            "general"
                        )}
                    </h3>

                    <p>
                        ${escapeHTML(
                            memory.content
                        )}
                    </p>

                    <div class="memory-meta">
                        Importância:
                        ${memory.importance || 3}/5
                    </div>

                    <div class="card-actions">

                        <button
                            class="secondary-button edit-memory"
                            data-id="${memory.id}"
                        >
                            Editar
                        </button>

                        <button
                            class="danger-button delete-memory"
                            data-id="${memory.id}"
                        >
                            Excluir
                        </button>

                    </div>
                </article>
                `
            )
            .join("");
}


function openNewMemoryModal() {
    openModal({
        eyebrow: "MEMÓRIA",
        title: "Nova memória",

        content: `
            <label class="modal-field">
                <span>O que a Nexus deve lembrar?</span>

                <textarea
                    id="memory-content-input"
                    placeholder="Ex.: Meu editor favorito é o VS Code."
                ></textarea>
            </label>

            <label class="modal-field">
                <span>Categoria</span>

                <input
                    id="memory-category-input"
                    value="general"
                >
            </label>
        `,

        actions: [
            {
                label: "Cancelar",
                type: "secondary",
                action: closeModal
            },
            {
                label: "Salvar",
                type: "primary",

                action:
                    async () => {
                        const content =
                            $("#memory-content-input")
                                .value
                                .trim();

                        const category =
                            $("#memory-category-input")
                                .value
                                .trim();

                        if (!content) {
                            return;
                        }

                        try {
                            await api(
                                "/api/memories",
                                {
                                    method:
                                        "POST",

                                    body:
                                        JSON.stringify({
                                            content,
                                            category,
                                            importance:
                                                3
                                        })
                                }
                            );

                            closeModal();

                            await loadMemories();

                            toast(
                                "Memória adicionada."
                            );

                        } catch (error) {
                            toast(
                                error.message
                            );
                        }
                    }
            }
        ]
    });
}


function openEditMemoryModal(
    memory
) {
    openModal({
        eyebrow: "MEMÓRIA",
        title: "Editar memória",

        content: `
            <label class="modal-field">
                <span>Conteúdo</span>

                <textarea
                    id="memory-edit-content"
                >${escapeHTML(
                    memory.content
                )}</textarea>
            </label>

            <label class="modal-field">
                <span>Categoria</span>

                <input
                    id="memory-edit-category"
                    value="${escapeHTML(
                        memory.category ||
                        "general"
                    )}"
                >
            </label>

            <label class="modal-field">
                <span>Importância (1–5)</span>

                <input
                    id="memory-edit-importance"
                    type="number"
                    min="1"
                    max="5"
                    value="${
                        memory.importance || 3
                    }"
                >
            </label>
        `,

        actions: [
            {
                label: "Cancelar",
                type: "secondary",
                action: closeModal
            },

            {
                label: "Salvar",
                type: "primary",

                action:
                    async () => {
                        try {
                            await api(
                                `/api/memories/${memory.id}`,
                                {
                                    method:
                                        "PATCH",

                                    body:
                                        JSON.stringify({
                                            content:
                                                $("#memory-edit-content")
                                                    .value
                                                    .trim(),

                                            category:
                                                $("#memory-edit-category")
                                                    .value
                                                                                                        .trim(),

                                            importance:
                                                Number(
                                                    $("#memory-edit-importance")
                                                        .value
                                                )
                                        })
                                }
                            );

                            closeModal();

                            await loadMemories();

                            toast(
                                "Memória atualizada."
                            );

                        } catch (error) {
                            toast(
                                error.message
                            );
                        }
                    }
            }
        ]
    });
}


/* =========================================================
   PROJETOS
========================================================= */

async function loadProjects() {
    try {
        state.projects =
            await api(
                "/api/projects"
            );

        renderProjects();

    } catch (error) {
        console.error(
            "[NEXUS PROJECTS]",
            error
        );
    }
}


function renderProjects() {
    if (!state.projects.length) {
        el.projectList.innerHTML =
            `
            <div class="summary-card">
                Nenhum projeto criado ainda.
            </div>
            `;

        return;
    }

    el.projectList.innerHTML =
        state.projects
            .map(
                project => `
                <article
                    class="project-card"
                    data-id="${project.id}"
                >
                    <h3>
                        ${escapeHTML(
                            project.name
                        )}
                    </h3>

                    <p>
                        ${escapeHTML(
                            project.description ||
                            "Sem descrição."
                        )}
                    </p>

                    <div class="card-actions">

                        <button
                            class="secondary-button project-chat"
                            data-id="${project.id}"
                        >
                            Conversar
                        </button>

                        <button
                            class="secondary-button project-edit"
                            data-id="${project.id}"
                        >
                            Editar
                        </button>

                        <button
                            class="danger-button project-delete"
                            data-id="${project.id}"
                        >
                            Excluir
                        </button>

                    </div>
                </article>
                `
            )
            .join("");
}


function openProjectModal(
    project = null
) {
    const editing =
        Boolean(project);

    openModal({
        eyebrow: "PROJETO",

        title:
            editing
                ? "Editar projeto"
                : "Novo projeto",

        content: `
            <label class="modal-field">
                <span>Nome</span>

                <input
                    id="project-name-input"
                    maxlength="100"
                    value="${escapeHTML(
                        project?.name ||
                        ""
                    )}"
                    placeholder="Nome do projeto"
                >
            </label>

            <label class="modal-field">
                <span>Descrição</span>

                <textarea
                    id="project-description-input"
                    placeholder="Do que se trata?"
                >${escapeHTML(
                    project?.description ||
                    ""
                )}</textarea>
            </label>

            <label class="modal-field">
                <span>Instruções para a Nexus</span>

                <textarea
                    id="project-instructions-input"
                    placeholder="Como a Nexus deve trabalhar neste projeto?"
                >${escapeHTML(
                    project?.instructions ||
                    ""
                )}</textarea>
            </label>
        `,

        actions: [
            {
                label: "Cancelar",
                type: "secondary",
                action: closeModal
            },

            {
                label:
                    editing
                        ? "Salvar"
                        : "Criar",

                type: "primary",

                action:
                    async () => {
                        const payload = {
                            name:
                                $("#project-name-input")
                                    .value
                                    .trim(),

                            description:
                                $("#project-description-input")
                                    .value
                                    .trim(),

                            instructions:
                                $("#project-instructions-input")
                                    .value
                                    .trim()
                        };

                        if (!payload.name) {
                            toast(
                                "Digite um nome."
                            );

                            return;
                        }

                        try {
                            if (editing) {
                                await api(
                                    `/api/projects/${project.id}`,
                                    {
                                        method:
                                            "PATCH",

                                        body:
                                            JSON.stringify(
                                                payload
                                            )
                                    }
                                );
                            } else {
                                await api(
                                    "/api/projects",
                                    {
                                        method:
                                            "POST",

                                        body:
                                            JSON.stringify(
                                                payload
                                            )
                                    }
                                );
                            }

                            closeModal();

                            await loadProjects();

                            toast(
                                editing
                                    ? "Projeto atualizado."
                                    : "Projeto criado."
                            );

                        } catch (error) {
                            toast(
                                error.message
                            );
                        }
                    }
            }
        ]
    });
}


async function startProjectChat(
    projectId
) {
    if (state.sending) {
        stopStreamingResponse();
    }

    state.currentConversationId =
        null;

    state.currentConversation =
        null;

    state.activeProjectId =
        projectId;

    resetChat();

    showPage("chat");

    el.messageInput.dataset.projectId =
        projectId;

    const project =
        state.projects.find(
            item =>
                String(item.id) ===
                String(projectId)
        );

    if (project) {
        el.chatTitle.textContent =
            project.name;

        el.chatSubtitle.textContent =
            "Conversa do projeto";
    }

    el.messageInput.focus();
}


/* =========================================================
   STATUS
========================================================= */

async function loadStatus() {
    try {
        const status =
            await api(
                "/api/status"
            );

        state.status =
            status;

        el.statusOrb.classList
            .toggle(
                "online",
                Boolean(status.ok)
            );

        el.statusMainTitle.textContent =
            status.ok
                ? "Nexus online"
                : "Nexus com problemas";

        el.statusMainDescription.textContent =
            status.ok
                ? "Os serviços principais estão respondendo."
                : "Um dos serviços não respondeu corretamente.";

        el.statusAi.textContent =
            status.ok
                ? "Online"
                : "Indisponível";

        el.statusModel.textContent =
            status.model ||
            "—";

        el.statusDb.textContent =
            status.database ||
            "—";

        el.statusMemory.textContent =
            String(
                state.memories.length
            );

        el.statusNetwork.textContent =
            formatMs(
                state.lastFirstTokenMs
            );

        el.statusVersion.textContent =
            status.version ||
            "—";

        el.statusApi.textContent =
            status.streaming
                ? "Streaming"
                : "Normal";

        el.statusLastCheck.textContent =
            new Date()
                .toLocaleTimeString();

        el.sidebarStatusLight
            .classList
            .toggle(
                "online",
                Boolean(status.ok)
            );

        el.sidebarStatusTitle.textContent =
            status.ok
                ? "NEXUS Online"
                : "NEXUS";

        el.sidebarStatusSubtitle.textContent =
            status.ok
                ? "Sistema operacional"
                : "Verificar sistema";

    } catch (error) {

        el.statusOrb.classList
            .remove("online");

        el.statusMainTitle.textContent =
            "Nexus offline";

        el.statusMainDescription.textContent =
            error.message;

        el.sidebarStatusLight
            .classList
            .remove("online");

        el.sidebarStatusSubtitle.textContent =
            "Falha na conexão";
    }
}


/* =========================================================
   MODAL
========================================================= */

function openModal({
    eyebrow = "NEXUS",
    title = "",
    content = "",
    actions = []
}) {
    el.modalEyebrow.textContent =
        eyebrow;

    el.modalTitle.textContent =
        title;

    el.modalContent.innerHTML =
        content;

    el.modalActions.innerHTML =
        "";

    actions.forEach(
        item => {
            const button =
                document.createElement(
                    "button"
                );

            button.textContent =
                item.label;

            button.className =
                item.type === "primary"
                    ? "primary-button"
                    : item.type === "danger"
                        ? "danger-button"
                        : "secondary-button";

            button.onclick =
                item.action;

            el.modalActions
                .appendChild(button);
        }
    );

    el.modalBackdrop
        .classList
        .remove("hidden");
}


function closeModal() {
    el.modalBackdrop
        .classList
        .add("hidden");

    el.modalContent.innerHTML =
        "";

    el.modalActions.innerHTML =
        "";
}


/* =========================================================
   MENU DE CONVERSA
========================================================= */

function openConversationMenu(
    id,
    x,
    y
) {
    state.selectedConversationMenuId =
        id;

    el.conversationMenu.style.left =
        `${Math.min(
            x,
            innerWidth - 165
        )}px`;

    el.conversationMenu.style.top =
        `${Math.min(
            y,
            innerHeight - 100
        )}px`;

    el.conversationMenu
        .classList
        .remove("hidden");
}


function closeConversationMenu() {
    el.conversationMenu
        .classList
        .add("hidden");

    state.selectedConversationMenuId =
        null;
}


async function renameSelectedConversation() {
    const id =
        state.selectedConversationMenuId;

    const conversation =
        state.conversations.find(
            item =>
                String(item.id) ===
                String(id)
        );

    closeConversationMenu();

    if (!conversation) {
        return;
    }

    openModal({
        eyebrow: "CONVERSA",
        title: "Renomear conversa",

        content: `
            <label class="modal-field">
                <span>Novo nome</span>

                <input
                    id="rename-conversation-input"
                    maxlength="120"
                    value="${escapeHTML(
                        conversation.title
                    )}"
                >
            </label>
        `,

        actions: [
            {
                label: "Cancelar",
                type: "secondary",
                action: closeModal
            },

            {
                label: "Salvar",
                type: "primary",

                action:
                    async () => {
                        const title =
                            $("#rename-conversation-input")
                                .value
                                .trim();

                        if (!title) {
                            return;
                        }

                        try {
                            await api(
                                `/api/conversations/${id}`,
                                {
                                    method:
                                        "PATCH",

                                    body:
                                        JSON.stringify({
                                            title
                                        })
                                }
                            );

                            closeModal();

        await loadConversations();

                            if (
                                String(
                                    state.currentConversationId
                                ) ===
                                String(id)
                            ) {
                                el.chatTitle.textContent =
                                    title;
                            }

                        } catch (error) {
                            toast(
                                error.message
                            );
                        }
                    }
            }
        ]
    });
}


async function deleteSelectedConversation() {
    const id =
        state.selectedConversationMenuId;

    closeConversationMenu();

    if (!id) {
        return;
    }

    openModal({
        eyebrow: "CONVERSA",
        title: "Excluir conversa?",

        content: `
            <p style="
                color:#aaa7b5;
                line-height:1.6;
                margin:0;
            ">
                Essa conversa e suas mensagens
                serão removidas.
            </p>
        `,

        actions: [
            {
                label: "Cancelar",
                type: "secondary",
                action: closeModal
            },

            {
                label: "Excluir",
                type: "danger",

                action:
                    async () => {
                        try {
                            await api(
                                `/api/conversations/${id}`,
                                {
                                    method:
                                        "DELETE"
                                }
                            );

                            closeModal();

                            if (
                                String(
                                    state.currentConversationId
                                ) ===
                                String(id)
                            ) {
                                await createNewChat();
                            }

                            await loadConversations();

                            toast(
                                "Conversa excluída."
                            );

                        } catch (error) {
                            toast(
                                error.message
                            );
                        }
                    }
            }
        ]
    });
}


/* =========================================================
   EVENTOS
========================================================= */


/* =========================================================
   NEXUS PASSWORD RESET UI
========================================================= */

const resetUI = {
    forgotButton: $("#forgot-password-button"),
    forgotForm: $("#forgot-password-form"),
    forgotEmail: $("#forgot-password-email"),
    resetForm: $("#reset-password-form"),
    resetPassword: $("#reset-new-password")
};

let recoveryToken = null;

function showRecoveryMode(mode) {
    const login = mode === "login";
    const forgot = mode === "forgot";
    const reset = mode === "reset";

    state.authMode = mode;

    el.loginForm.classList.toggle("hidden", !login);
    el.registerForm.classList.add("hidden");

    resetUI.forgotForm.classList.toggle("hidden", !forgot);
    resetUI.resetForm.classList.toggle("hidden", !reset);

    resetUI.forgotButton.classList.toggle("hidden", !login);

    el.authSwitch.classList.toggle("hidden", reset);

    setAuthError();

    if (forgot) {
        el.authTitle.textContent = "Recuperar senha";
        el.authDescription.textContent =
            "Informe o e-mail cadastrado na NEXUS.";
        el.authSwitch.innerHTML =
            "Lembrou sua senha? <strong>Voltar ao login</strong>";
    }

    if (reset) {
        el.authTitle.textContent = "Nova senha";
        el.authDescription.textContent =
            "Escolha uma nova senha para sua conta.";
    }

    if (login) {
        setAuthMode("login");
    }
}

async function submitForgotPassword(event) {
    event.preventDefault();
    setAuthError();

    const button = resetUI.forgotForm.querySelector(
        'button[type="submit"]'
    );

    button.disabled = true;

    try {
        const result = await api(
            "/api/auth/forgot-password",
            {
                method: "POST",
                body: JSON.stringify({
                    email: resetUI.forgotEmail.value
                })
            }
        );

        el.authDescription.textContent =
            result.message ||
            "Se o e-mail estiver cadastrado, enviaremos um link.";

    } catch (error) {
        setAuthError(error.message);
    } finally {
        button.disabled = false;
    }
}

async function submitResetPassword(event) {
    event.preventDefault();
    setAuthError();

    const button = resetUI.resetForm.querySelector(
        'button[type="submit"]'
    );

    button.disabled = true;

    try {
        await api(
            "/api/auth/reset-password",
            {
                method: "POST",
                body: JSON.stringify({
                    token: recoveryToken,
                    password: resetUI.resetPassword.value
                })
            }
        );

        recoveryToken = null;
        resetUI.resetPassword.value = "";

        showRecoveryMode("login");

        el.authDescription.textContent =
            "Senha alterada! Entre com sua nova senha.";

    } catch (error) {
        setAuthError(error.message);
    } finally {
        button.disabled = false;
    }
}

function setupPasswordRecovery() {
    resetUI.forgotButton?.addEventListener(
        "click",
        () => showRecoveryMode("forgot")
    );

    resetUI.forgotForm?.addEventListener(
        "submit",
        submitForgotPassword
    );

    resetUI.resetForm?.addEventListener(
        "submit",
        submitResetPassword
    );

    const params = new URLSearchParams(window.location.search);
    const token = params.get("reset_token");

    if (token) {
        recoveryToken = token;

        window.history.replaceState(
            {},
            document.title,
            window.location.pathname
        );

        showRecoveryMode("reset");
    }
}

function setupEvents() {
    setupPasswordRecovery();


    el.authSwitch
        ?.addEventListener(
            "click",
            () => {
                setAuthMode(
                    state.authMode ===
                    "login"
                        ? "register"
                        : "login"
                );
            }
        );


    el.loginForm
        ?.addEventListener(
            "submit",
            login
        );


    el.registerForm
        ?.addEventListener(
            "submit",
            register
        );


    el.logout
        ?.addEventListener(
            "click",
            logout
        );


    el.menuButton
        ?.addEventListener(
            "click",
            openMobileSidebar
        );


    el.sidebarOverlay
        ?.addEventListener(
            "click",
            closeMobileSidebar
        );


    $$(".nav-button")
        .forEach(
            button => {
                button.addEventListener(
                    "click",
                    () =>
                        showPage(
                            button.dataset.page
                        )
                );
            }
        );


    el.systemPill =
        $("#system-pill");

    el.systemPill
        ?.addEventListener(
            "click",
            () =>
                showPage("status")
        );


    el.sidebarStatusLight
        ?.closest(".sidebar-status")
        ?.addEventListener(
            "click",
            () =>
                showPage("status")
        );


    el.newChat
        ?.addEventListener(
            "click",
            createNewChat
        );


    el.mobileNew
        ?.addEventListener(
            "click",
            createNewChat
        );


    el.toolNewChat
        ?.addEventListener(
            "click",
            createNewChat
        );


    el.refreshConversations
        ?.addEventListener(
            "click",
            loadConversations
        );


    el.conversationSearch
        ?.addEventListener(
            "input",
            event => {
                const query =
                    event.target
                        .value
                        .toLowerCase()
                        .trim();

                if (!query) {
                    renderConversations();
                    return;
                }

                renderConversations(
                    state.conversations.filter(
                        conversation =>
                            (
                                conversation.title ||
                                ""
                            )
                                .toLowerCase()
                                .includes(query)
                    )
                );
            }
        );
            el.conversationList
        ?.addEventListener(
            "click",
            event => {
                const open =
                    event.target.closest(
                        ".conversation-open"
                    );

                const more =
                    event.target.closest(
                        ".conversation-more"
                    );

                if (open) {
                    openConversation(
                        open.dataset.id
                    );

                    return;
                }

                if (more) {
                    const rect =
                        more.getBoundingClientRect();

                    openConversationMenu(
                        more.dataset.id,
                        rect.left,
                        rect.bottom + 5
                    );
                }
            }
        );


    el.conversationMenuRename
        ?.addEventListener(
            "click",
            renameSelectedConversation
        );


    el.conversationMenuDelete
        ?.addEventListener(
            "click",
            deleteSelectedConversation
        );


    document.addEventListener(
        "click",
        event => {
            if (
                !event.target.closest(
                    "#conversation-menu"
                ) &&
                !event.target.closest(
                    ".conversation-more"
                )
            ) {
                closeConversationMenu();
            }
        }
    );


    el.renameChat
        ?.addEventListener(
            "click",
            () => {
                if (
                    !state.currentConversationId
                ) {
                    return;
                }

                state.selectedConversationMenuId =
                    state.currentConversationId;

                renameSelectedConversation();
            }
        );


    el.messageInput
        ?.addEventListener(
            "input",
            autoResizeInput
        );


    el.messageInput
        ?.addEventListener(
            "keydown",
            event => {
                if (
                    event.key === "Enter" &&
                    !event.shiftKey
                ) {
                    event.preventDefault();

                    if (!state.sending) {
                        sendMessage();
                    }
                }
            }
        );


    el.send
        ?.addEventListener(
            "click",
            handleSendButtonClick
        );


    el.attachButton
        ?.addEventListener(
            "click",
            () =>
                el.fileInput.click()
        );


    el.fileInput
        ?.addEventListener(
            "change",
            event => {
                selectImage(
                    event.target
                        .files?.[0]
                );
            }
        );


    el.removeImage
        ?.addEventListener(
            "click",
            clearPendingImage
        );


    el.captureButton
        ?.addEventListener(
            "click",
            captureScreen
        );


    el.screenShortcut
        ?.addEventListener(
            "click",
            captureScreen
        );


    el.toolScreen
        ?.addEventListener(
            "click",
            captureScreen
        );


    el.deviceShortcut
        ?.addEventListener(
            "click",
            () =>
                showPage("device")
        );


    el.toolDevice
        ?.addEventListener(
            "click",
            () =>
                showPage("device")
        );


    el.toolMemory
        ?.addEventListener(
            "click",
            () =>
                showPage("memories")
        );


    el.askAboutDevice
        ?.addEventListener(
            "click",
            () => {
                showPage("chat");

                sendMessage(
                    "Analise as informações do meu dispositivo."
                );
            }
        );


    el.addMemory
        ?.addEventListener(
            "click",
            openNewMemoryModal
        );


    el.memorySearch
        ?.addEventListener(
            "input",
            event => {
                const query =
                    event.target
                        .value
                        .toLowerCase()
                        .trim();

                if (!query) {
                    renderMemories();
                    return;
                }

                renderMemories(
                    state.memories.filter(
                        memory =>
                            memory.content
                                .toLowerCase()
                                .includes(query) ||
                            (
                                memory.category ||
                                ""
                            )
                                .toLowerCase()
                                .includes(query)
                    )
                );
            }
        );


    el.memoryList
        ?.addEventListener(
            "click",
            async event => {
                const edit =
                    event.target.closest(
                        ".edit-memory"
                    );

                const remove =
                    event.target.closest(
                        ".delete-memory"
                    );

                if (edit) {
                    const memory =
                        state.memories.find(
                            item =>
                                String(item.id) ===
                                String(
                                    edit.dataset.id
                                )
                        );

                    if (memory) {
                        openEditMemoryModal(
                            memory
                        );
                    }

                    return;
                }

                if (remove) {
                    try {
                        await api(
                            `/api/memories/${remove.dataset.id}`,
                            {
                                method:
                                    "DELETE"
                            }
                        );

                        await loadMemories();

                        toast(
                            "Memória excluída."
                        );

                    } catch (error) {
                        toast(
                            error.message
                        );
                    }
                }
            }
        );


    el.addProject
        ?.addEventListener(
            "click",
            () =>
                openProjectModal()
        );


    el.projectList
        ?.addEventListener(
            "click",
            async event => {
                const chat =
                    event.target.closest(
                        ".project-chat"
                    );

                const edit =
                    event.target.closest(
                        ".project-edit"
                    );

                const remove =
                    event.target.closest(
                        ".project-delete"
                    );

                if (chat) {
                    startProjectChat(
                        chat.dataset.id
                    );

                    return;
                }

                if (edit) {
                    const project =
                        state.projects.find(
                            item =>
                                String(item.id) ===
                                String(
                                    edit.dataset.id
                                )
                        );

                    if (project) {
                        openProjectModal(
                            project
                        );
                    }

                    return;
                }

                if (remove) {
                    try {
                        await api(
                            `/api/projects/${remove.dataset.id}`,
                            {
                                method:
                                    "DELETE"
                            }
                        );

                        await loadProjects();

                        toast(
                            "Projeto excluído."
                        );

                    } catch (error) {
                        toast(
                            error.message
                        );
                    }
                }
            }
        );


    el.refreshStatus
        ?.addEventListener(
            "click",
            loadStatus
        );


    el.modalClose
        ?.addEventListener(
            "click",
            closeModal
        );


    el.modalBackdrop
        ?.addEventListener(
            "click",
            event => {
                if (
                    event.target ===
                    el.modalBackdrop
                ) {
                    closeModal();
                }
            }
        );


    $$(".suggestion-card")
        .forEach(
            card => {
                card.addEventListener(
                    "click",
                    () => {
                        sendMessage(
                            card.dataset.prompt
                        );
                    }
                );
            }
        );


    el.messages
        ?.addEventListener(
            "scroll",
            () => {
                const distance =
                    el.messages.scrollHeight -
                    el.messages.scrollTop -
                    el.messages.clientHeight;

                el.jumpBottom
                    .classList
                    .toggle(
                        "hidden",
                        distance < 350
                    );
            }
        );


    el.jumpBottom
        ?.addEventListener(
            "click",
            () =>
                scrollBottom()
        );


    window.addEventListener(
        "online",
        loadStatus
    );


    window.addEventListener(
        "offline",
        loadStatus
    );


    document.addEventListener(
        "keydown",
        event => {
            if (
                event.key === "Escape"
            ) {
                closeModal();
                closeConversationMenu();
                closeMobileSidebar();
            }
        }
    );
}

/* =========================================================
   INICIALIZAÇÃO
========================================================= */

async function initializeApp() {
    state.device =
        collectDeviceInfo();

    await Promise.all([
        loadConversations(),
        loadMemories(),
        loadProjects(),
        loadStatus()
    ]);

    window.NexusReminders?.init();

    resetChat();

    showPage("chat");
}


async function boot() {
    setAuthMode("login");

    setupEvents();

    autoResizeInput();

    if (recoveryToken) {
        showAuth();
        return;
    }

    await checkAuth();
}


document.addEventListener(
    "DOMContentLoaded",
    boot
);


/* =========================================================
   NEXUS 3.0 — CORREÇÃO DO STREAMING
   Cole este bloco NO FINAL do static/app.js.
   Não apague o restante do arquivo.
========================================================= */

async function readStreamingResponse(response, onEvent) {
    if (!response.body) {
        throw new Error("O navegador não recebeu o stream.");
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8", { fatal: false });

    let buffer = "";
    let finished = false;
    let receivedText = false;
    let lastActivity = Date.now();

    const INACTIVITY_LIMIT = 90000;

    async function processEvent(event) {
        if (!event || typeof event !== "object") {
            return false;
        }

        if (event.type === "delta") {
            receivedText = true;
        }

        if (event.type === "memory_saved") {
            Promise.resolve()
                .then(() => onEvent(event))
                .catch(error => {
                    console.error(
                        "[NEXUS] Erro ao atualizar memória:",
                        error
                    );
                });

            return false;
        }

        await onEvent(event);

        if (event.type === "done") {
            finished = true;
            return true;
        }

        return false;
    }

    async function processBuffer(flush = false) {
        const lines = buffer.split("\n");

        buffer = flush ? "" : lines.pop() || "";

        for (const rawLine of lines) {
            let line = rawLine.trim();

            if (!line) {
                continue;
            }

            if (line.startsWith("data:")) {
                line = line.slice(5).trim();
            }

            if (!line || line === "[DONE]") {
                if (line === "[DONE]") {
                    finished = true;
                    return true;
                }

                continue;
            }

            let event;

            try {
                event = JSON.parse(line);
            } catch {
                continue;
            }

            const isFinished = await processEvent(event);

            if (isFinished) {
                return true;
            }
        }

        return false;
    }

    try {
        while (!finished) {
            const result = await Promise.race([
                reader.read(),
                new Promise(resolve => {
                    setTimeout(() => {
                        resolve({ timeout: true });
                    }, INACTIVITY_LIMIT);
                })
            ]);

            if (result.timeout) {
                const inactiveFor = Date.now() - lastActivity;

                if (inactiveFor >= INACTIVITY_LIMIT) {
                    console.warn(
                        "[NEXUS] Stream encerrado por inatividade."
                    );

                    if (receivedText) {
                        finished = true;
                        break;
                    }

                    throw new Error(
                        "A NEXUS demorou demais para responder."
                    );
                }

                continue;
            }

            if (result.done) {
                buffer += decoder.decode();

                if (buffer.trim()) {
                    buffer += "\n";
                    await processBuffer(true);
                }

                finished = true;
                break;
            }

            lastActivity = Date.now();

            buffer += decoder.decode(
                result.value,
                { stream: true }
            );

            const ended = await processBuffer();

            if (ended) {
                finished = true;
                break;
            }
        }
    } finally {
        try {
            const cancellation = reader.cancel();

            if (cancellation && typeof cancellation.catch === "function") {
                cancellation.catch(() => {});
            }
        } catch {
            // O encerramento não deve bloquear a interface.
        }
    }

    console.log("[NEXUS] Streaming finalizado.");
}

/* =========================================================
   NEXUS_GUEST_LOGIN_BINDING_V1
   Entrada temporária sem cadastro.
========================================================= */

(function nexusGuestLoginBinding() {
    function attachGuestLogin() {
        const button = document.getElementById("guest-login-button");

        if (!button || button.dataset.nexusGuestBound === "true") {
            return;
        }

        button.dataset.nexusGuestBound = "true";

        button.addEventListener("click", async function () {
            const originalText = button.textContent;

            button.disabled = true;
            button.textContent = "Entrando como visitante...";

            const errorBox = document.getElementById("auth-error");

            if (errorBox) {
                errorBox.textContent = "";
                errorBox.classList.add("hidden");
            }

            try {
                const response = await fetch("/api/auth/guest", {
                    method: "POST",
                    credentials: "same-origin",
                    headers: {
                        "Content-Type": "application/json",
                        "Accept": "application/json"
                    },
                    body: "{}"
                });

                const data = await response.json().catch(() => ({}));

                if (!response.ok || !data.ok) {
                    throw new Error(
                        data.error || "Não foi possível entrar como visitante."
                    );
                }

                // A página será recarregada para o sistema
                // reconhecer a nova sessão pelo endpoint /api/auth/me.
                window.location.reload();

            } catch (error) {
                console.error("[NEXUS AUTH] Erro no modo visitante:", error);

                const message = error.message ||
                    "Falha ao entrar como visitante.";

                if (errorBox) {
                    errorBox.textContent = message;
                    errorBox.classList.remove("hidden");
                } else {
                    window.alert(message);
                }

                button.disabled = false;
                button.textContent = originalText;
            }
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener(
            "DOMContentLoaded",
            attachGuestLogin,
            { once: true }
        );
    } else {
        attachGuestLogin();
    }
})();


window.NexusCopyCode = async function(button) {
    const code = button.parentElement.querySelector("code");
    if (!code) return;

    try {
        await navigator.clipboard.writeText(code.innerText);
        button.textContent = "Copiado!";
        setTimeout(() => button.textContent = "Copiar", 1600);
    } catch (error) {
        const range = document.createRange();
        range.selectNodeContents(code);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        button.textContent = "Selecione e copie";
    }
};
