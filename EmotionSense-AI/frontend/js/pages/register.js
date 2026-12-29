
document.addEventListener("DOMContentLoaded", () => {

    const form = document.getElementById("registerForm");
    const fullName = document.getElementById("fullName");
    const email = document.getElementById("registerEmail");
    const password = document.getElementById("registerPassword");
    const confirmPassword = document.getElementById("confirmPassword");
    const acceptTerms = document.getElementById("acceptTerms");
    const message = document.getElementById("registerMessage");
    const submitButton = document.getElementById("registerSubmitButton");

    function t(key) {
        const language = document.documentElement.lang || "en";

        return window.translations?.[language]?.[key] || key;
    }

    function showMessage(text, type = "error") {
        message.textContent = text;
        message.className = `register-message ${type}`;
        message.hidden = false;
    }

    function clearMessage() {
        message.textContent = "";
        message.hidden = true;
        message.className = "register-message";
    }

    function validEmail(value) {
        return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
    }

    // Show / Hide password
    document.querySelectorAll("[data-password-target]").forEach(button => {

        button.addEventListener("click", () => {

            const target = document.getElementById(
                button.dataset.passwordTarget
            );

            const isHidden = target.type === "password";

            target.type = isHidden ? "text" : "password";

            const key = isHidden ? "hidePassword" : "showPassword";

            button.textContent = t(key);
        });

    });

    // Clear errors while editing
    form.querySelectorAll("input").forEach(input => {
        input.addEventListener("input", clearMessage);
        input.addEventListener("change", clearMessage);
    });

    // Form validation
    form.addEventListener("submit", event => {

        event.preventDefault();
        clearMessage();

        const nameValue = fullName.value.trim();
        const emailValue = email.value.trim();
        const passwordValue = password.value;
        const confirmValue = confirmPassword.value;

        if (!nameValue || !emailValue || !passwordValue || !confirmValue) {
            showMessage(t("requiredFields"));
            return;
        }

        if (nameValue.length < 2) {
            showMessage(t("invalidFullName"));
            fullName.focus();
            return;
        }

        if (!validEmail(emailValue)) {
            showMessage(t("invalidEmail"));
            email.focus();
            return;
        }

        if (passwordValue.length < 8) {
            showMessage(t("shortPassword"));
            password.focus();
            return;
        }

        if (passwordValue !== confirmValue) {
            showMessage(t("passwordMismatch"));
            confirmPassword.focus();
            return;
        }

        if (!acceptTerms.checked) {
            showMessage(t("termsRequired"));
            acceptTerms.focus();
            return;
        }

        submitButton.disabled = true;
        submitButton.setAttribute("aria-busy", "true");
        window.EmotionSenseAPI.register({name:nameValue,email:emailValue,password:passwordValue})
          .then(() => window.EmotionSenseAPI.login(emailValue, passwordValue))
          .then((user) => {
            showMessage(t("registrationSuccess") || "Account created. Redirecting to your dashboard...", "success");
            const destination = (user && user.role === "admin") ? "dashboard.html" : "dashboard.html";
            window.location.replace(destination);
          })
          .catch(error => {
            const msg = error && error.status === 409
              ? t("duplicateEmail")
              : (error && error.message) || t("registrationBackendNotConnected");
            showMessage(msg);
          })
          .finally(() => { submitButton.disabled = false; submitButton.removeAttribute("aria-busy"); });

    });

});
