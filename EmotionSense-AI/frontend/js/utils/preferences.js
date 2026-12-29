
/* Shared preference store: single source of truth for theme and language/direction.
 * Keys: emotionSenseTheme[_<userId>], emotionSenseLanguage[_<userId>] in localStorage.
 * The matching inline <head> bootstrap applies the same keys before first paint.
 */
(function () {
    const THEME_KEY = "emotionSenseTheme";
    const LANGUAGE_KEY = "emotionSenseLanguage";
    const CHANGE_EVENT = "emotionSense:prefs";

    const safeGet = (storage, key) => { try { return storage.getItem(key); } catch (_) { return null; } };
    const safeSet = (storage, key, value) => { try { storage.setItem(key, value); } catch (_) {} };
    const userScope = () => {
        try {
            const id = JSON.parse(sessionStorage.getItem("emotionSenseUser") || "null")?.id;
            return id !== undefined && id !== null && id !== "" ? `_${id}` : "";
        } catch (_) { return ""; }
    };
    const keyFor = (base, suffix) => base + (suffix === undefined ? userScope() : suffix);
    const normalizeTheme = value => value === "dark" ? "dark" : "light";
    const normalizeLanguage = value => value === "ar" ? "ar" : "en";

    function stored(suffix) {
        const theme = safeGet(localStorage, keyFor(THEME_KEY, suffix));
        const language = safeGet(localStorage, keyFor(LANGUAGE_KEY, suffix));
        return {
            theme: theme === null ? null : normalizeTheme(theme),
            language: language === null ? null : normalizeLanguage(language)
        };
    }

    function read(suffix) {
        const saved = stored(suffix);
        return { theme: saved.theme || "light", language: saved.language || "en" };
    }

    function active() {
        return {
            theme: document.documentElement.dataset.theme === "dark" ? "dark" : "light",
            language: document.documentElement.lang === "ar" ? "ar" : "en"
        };
    }

    function hydrateUI(language, theme) {
        const dictionary = window.translations?.[language];

        document.querySelectorAll("[data-i18n]").forEach(element => {
            const value = dictionary?.[element.dataset.i18n];
            if (value !== undefined) element.innerHTML = value;
        });
        document.querySelectorAll("[data-i18n-placeholder]").forEach(element => {
            const value = dictionary?.[element.dataset.i18nPlaceholder];
            if (value !== undefined) element.placeholder = value;
        });
        document.querySelectorAll("[data-i18n-aria]").forEach(element => {
            const value = dictionary?.[element.dataset.i18nAria];
            if (value !== undefined) element.setAttribute("aria-label", value);
        });
        document.querySelectorAll("[data-theme-toggle]").forEach(button => {
            button.textContent = theme === "dark" ? "☀" : "☾";
            button.setAttribute("aria-label", theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
        });
        document.querySelectorAll("[data-language-toggle]").forEach(button => {
            if (dictionary?.language) button.textContent = dictionary.language;
            button.setAttribute("aria-label", language === "ar" ? "Switch to English" : "التبديل إلى العربية");
        });
    }

    function apply(next = {}, options = {}) {
        const current = active();
        const theme = normalizeTheme(next.theme ?? current.theme);
        const language = normalizeLanguage(next.language ?? current.language);
        const root = document.documentElement;

        root.dataset.theme = theme;
        root.lang = language;
        root.dir = language === "ar" ? "rtl" : "ltr";

        if (options.persist !== false) {
            safeSet(localStorage, keyFor(THEME_KEY, options.suffix), theme);
            safeSet(localStorage, keyFor(LANGUAGE_KEY, options.suffix), language);
        }

        hydrateUI(language, theme);

        if (options.silent !== true && typeof CustomEvent === "function" && document.dispatchEvent) {
            document.dispatchEvent(new CustomEvent(CHANGE_EVENT, {
                detail: { theme, language, source: options.source || "local" }
            }));
        }
        return { theme, language };
    }

    const get = () => read();
    const hydrate = () => apply({}, { persist: false, silent: true, source: "hydrate" });
    const setTheme = theme => apply({ theme });
    const setLanguage = language => apply({ language });
    const toggleTheme = () => apply({ theme: active().theme === "dark" ? "light" : "dark" });
    const toggleLanguage = () => apply({ language: active().language === "ar" ? "en" : "ar" });
    const syncFromServer = prefs => {
        if (!prefs) return apply(read(), { source: "local" });
        return apply({ theme: prefs.theme, language: prefs.language }, { source: "server" });
    };
    // After logout / session clear, restore unscoped guest preferences so the previous
    // account's scoped language/theme never leaks onto the login page or next account.
    const forGuest = () => apply(read(""), { suffix: "", persist: false, source: "logout" });

    document.addEventListener("click", event => {
        const target = event.target;
        if (!target || typeof target.closest !== "function") return;
        if (target.closest("[data-theme-toggle]")) toggleTheme();
        else if (target.closest("[data-language-toggle]")) toggleLanguage();
    });

    window.addEventListener("storage", event => {
        if (!event || !event.key) return;
        const suffix = userScope();
        if (event.key === keyFor(THEME_KEY, suffix) || event.key === keyFor(LANGUAGE_KEY, suffix)) {
            apply(read(), { persist: false, source: "storage" });
        }
    });

    document.addEventListener("DOMContentLoaded", hydrate);

    window.EmotionSensePrefs = {
        CHANGE_EVENT, get, read, stored, active, apply, hydrate,
        setTheme, setLanguage, toggleTheme, toggleLanguage,
        syncFromServer, forGuest
    };

    // Backward-compatible bridge for existing theme.js / language.js consumers.
    window.EmotionSense = window.EmotionSense || {};
    window.EmotionSense.theme = { apply: setTheme, get: () => get().theme };
    window.EmotionSense.language = { apply: setLanguage, get: () => get().language };

    apply(read(), { persist: false, silent: true, source: "init" });
})();
