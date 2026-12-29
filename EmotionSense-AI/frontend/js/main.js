
document.addEventListener("DOMContentLoaded", () => {
    const loginForm = document.getElementById("loginForm");
    const emailInput = document.getElementById("email");
    const passwordInput = document.getElementById("password");
    const togglePasswordButton = document.getElementById("togglePassword");
    const passwordToggleText = document.getElementById("passwordToggleText");
    const messageElement = document.getElementById("loginMessage");
    const signInButton = document.getElementById("signInButton");
    const forgotPasswordButton = document.getElementById("forgotPasswordButton");

    const prefs = window.EmotionSensePrefs;

    function getTranslation(key) {
        return window.translations?.[prefs.get().language]?.[key] || key;
    }

    function showMessage(message, type = "error") {
        messageElement.textContent = message;
        messageElement.className = `form-message ${type}`;
        messageElement.hidden = false;
    }

    function showPendingNotice() {
        try {
            const notice = sessionStorage.getItem("emotionSenseAuthNotice");
            if (notice) {
                sessionStorage.removeItem("emotionSenseAuthNotice");
                showMessage(getTranslation(notice) || getTranslation("sessionExpired"), "info");
            }
        } catch (_) {}
    }

    function clearMessage() {
        messageElement.textContent = "";
        messageElement.hidden = true;
        messageElement.className = "form-message";
    }

    function updatePasswordToggleText() {
        const key = passwordInput.type === "password"
            ? "showPassword"
            : "hidePassword";

        passwordToggleText.textContent = getTranslation(key);

        togglePasswordButton.setAttribute(
            "aria-label",
            getTranslation(key)
        );
    }

    function isValidEmail(email) {
        return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
    }

    document.addEventListener(prefs?.CHANGE_EVENT || "emotionSense:prefs", () => {
        updatePasswordToggleText();
        clearMessage();
    });

    togglePasswordButton.addEventListener("click", () => {
        passwordInput.type =
            passwordInput.type === "password" ? "text" : "password";

        updatePasswordToggleText();
    });

    emailInput.addEventListener("input", clearMessage);
    passwordInput.addEventListener("input", clearMessage);

    loginForm.addEventListener("submit", event => {
        event.preventDefault();
        clearMessage();

        const email = emailInput.value.trim();
        const password = passwordInput.value;

        if (!email || !password) {
            showMessage(getTranslation("requiredFields"));
            return;
        }

        if (!isValidEmail(email)) {
            showMessage(getTranslation("invalidEmail"));
            emailInput.focus();
            return;
        }

        if (password.length < 8) {
            showMessage(getTranslation("shortPassword"));
            passwordInput.focus();
            return;
        }

        const submitButton = signInButton;
        submitButton.disabled = true;
        submitButton.setAttribute("aria-busy", "true");
        window.EmotionSenseAPI.login(email, password)
            .then((user) => {
                const role = user && user.role === "admin" ? "admin" : "analyst";
                // Dashboard is the shared workspace landing page for both roles.
                const destination = role === "admin" ? "pages/dashboard.html" : "pages/dashboard.html";
                location.replace(destination);
            })
            .catch(error => {
                const msg = error && error.status === 401
                    ? getTranslation("invalidCredentials")
                    : (error && error.message) || getTranslation("backendNotConnected");
                showMessage(msg);
            })
            .finally(() => { submitButton.disabled = false; submitButton.removeAttribute("aria-busy"); });
    });

    forgotPasswordButton.addEventListener("click", () => {
        showMessage(getTranslation("resetComingSoon"), "info");
    });

    prefs?.hydrate();
    updatePasswordToggleText();
    showPendingNotice();
});
