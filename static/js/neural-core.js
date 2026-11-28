
/* =========================================================
   NEXUS 3.0 - NEURAL CORE CONTROLLER
========================================================= */

(() => {
    const app = document.getElementById("main-app");
    const splash = document.getElementById("nexus-splash");

    let stateTimer = null;
    let stateVersion = 0;

    function setNeuralState(state) {
        const valid = ["idle", "thinking", "completed", "error"];

        if (!valid.includes(state)) {
            state = "idle";
        }

        stateVersion++;
        const current = stateVersion;

        if (stateTimer !== null) {
            clearTimeout(stateTimer);
            stateTimer = null;
        }

        if (app) {
            app.dataset.neuralState = state;
        }

        if (state === "idle" || state === "thinking") {
            return;
        }

        const delay = state === "error" ? 4000 : 2600;

        stateTimer = setTimeout(() => {
            if (current === stateVersion && app) {
                app.dataset.neuralState = "idle";
                stateTimer = null;
            }
        }, delay);
    }

    window.NexusNeural = Object.freeze({
        setState: setNeuralState
    });

    setNeuralState("idle");

    // Retira a tela inicial quando a autenticação ou aplicação aparece.
    if (splash) {
        const auth = document.getElementById("auth-screen");

        function hideSplash() {
            splash.classList.add("is-hidden");
            setTimeout(() => splash.remove(), 900);
        }

        let hidden = false;

        function checkScreen() {
            if (hidden) return;

            const authReady = auth && !auth.classList.contains("hidden");
            const appReady = app && !app.classList.contains("hidden");

            if (authReady || appReady) {
                hidden = true;
                hideSplash();
                observer.disconnect();
            }
        }

        const observer = new MutationObserver(checkScreen);

        [auth, app].forEach(element => {
            if (element) {
                observer.observe(element, {
                    attributes: true,
                    attributeFilter: ["class"]
                });
            }
        });

        checkScreen();

        // Proteção contra tela de loading presa.
        setTimeout(() => {
            if (!hidden) {
                hidden = true;
                hideSplash();
                observer.disconnect();
            }
        }, 20000);
    }
})();
