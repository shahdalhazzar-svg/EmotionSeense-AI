import re, unicodedata
ARABIC_DIACRITICS = re.compile(r'[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]')
URL = re.compile(r'https?://\S+|www\.\S+', re.I)
MENTION = re.compile(r'(?<!\w)@[\w.]+')
def detect_language(text: str) -> str:
    ar = len(re.findall(r'[\u0600-\u06FF]', text)); en = len(re.findall(r'[A-Za-z]', text))
    if ar and en: return 'mixed'
    if ar: return 'ar'
    if en: return 'en'
    return 'unknown'
def preprocess_text(text: str) -> str:
    if not isinstance(text, str): raise TypeError('Text must be a string')
    text = unicodedata.normalize('NFKC', text)
    text = text.translate(str.maketrans({'أ':'ا','إ':'ا','آ':'ا','ٱ':'ا','ى':'ي'}))
    text = URL.sub(' ', text); text = MENTION.sub(' ', text)
    text = ARABIC_DIACRITICS.sub('', text)
    text = re.sub(r'ـ+', '', text)
    text = re.sub(r'([\u0600-\u06FF])\1{2,}', r'\1\1', text)
    text = re.sub(r'([A-Za-z])\1{3,}', r'\1\1', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text
