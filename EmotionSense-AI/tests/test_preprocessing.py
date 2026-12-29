from ai_engine.preprocessing.text import preprocess_text,detect_language

def test_arabic_normalization_and_language():
 assert 'مرحبا' in preprocess_text('مَرْحَبــــا')
 assert detect_language('مرحبا بالعالم')=='ar'
def test_mixed_language_and_urls():
 assert detect_language('Hello مرحبا')=='mixed'
 assert 'https://' not in preprocess_text('Hello https://example.com')
def test_empty_type_validation():
 try: preprocess_text(None)
 except TypeError: pass
 else: assert False
from ai_engine.preprocessing.prepare_dataset import map_labels

def test_label_mapping_and_ambiguous_multilabel_drop():
 assert map_labels('joy, love')=='Joy'
 assert map_labels('anger; fear') is None
 assert map_labels('neutral')=='Neutral'
 assert map_labels('disgust') is None
