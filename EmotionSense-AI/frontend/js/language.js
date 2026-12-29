
/* Compatibility adapter: language/direction state is owned by js/utils/preferences.js. */
(function () {
    const prefs = window.EmotionSensePrefs;
    if (!prefs) return;
    window.EmotionSense = window.EmotionSense || {};
    window.EmotionSense.language = {
        apply: language => prefs.setLanguage(language),
        get: () => prefs.get().language
    };
})();
