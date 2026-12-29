
/* Compatibility adapter: theme state is owned by js/utils/preferences.js. */
(function () {
    const prefs = window.EmotionSensePrefs;
    if (!prefs) return;
    window.EmotionSense = window.EmotionSense || {};
    window.EmotionSense.theme = {
        apply: theme => prefs.setTheme(theme),
        get: () => prefs.get().theme
    };
})();
