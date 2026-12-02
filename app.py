import os, re, difflib
from flask import Flask, send_file, request, jsonify
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 12 * 1024 * 1024
ALLOWED = {'txt','docx','pdf'}

def extract_text(path, ext):
    if ext == 'txt':
        for enc in ('utf-8-sig','cp1251','latin-1'):
            try:
                return open(path, encoding=enc).read()
            except UnicodeDecodeError:
                pass
    if ext == 'docx':
        from docx import Document
        d = Document(path)
        return '\n'.join(p.text for p in d.paragraphs)
    if ext == 'pdf':
        import pypdf
        reader = pypdf.PdfReader(path)
        return '\n'.join(page.extract_text() or '' for page in reader.pages)
    raise ValueError('Поддерживаются только TXT, DOCX и PDF.')

def normalize(s):
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', s.lower())).strip()

@app.get('/')
def index():
    return send_file('index.html')

@app.post('/api/check')
def check():
    f = request.files.get('document')
    source = request.form.get('source_text','').strip()
    if not f or not f.filename:
        return jsonify(error='Сначала выберите документ.'), 400
    ext = f.filename.rsplit('.',1)[-1].lower() if '.' in f.filename else ''
    if ext not in ALLOWED:
        return jsonify(error='Загрузите файл TXT, DOCX или PDF.'), 400
    import tempfile
    path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix='.'+ext) as tmp:
            path = tmp.name
            f.save(path)
        text = extract_text(path, ext)
        if len(normalize(text)) < 30:
            return jsonify(error='Не удалось извлечь достаточно текста. Для сканированного PDF нужен OCR.'), 400
        words = re.findall(r'\w+', text.lower(), flags=re.UNICODE)
        if source:
            a, b = normalize(text), normalize(source)
            ratio = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0
            similar = round(ratio*100, 1)
            originality = round(100-similar, 1)
            method = 'Сравнение с текстом, который вы вставили вручную'
        else:
            # This is a local text repetition estimate, not an internet-wide plagiarism search.
            tokens = re.findall(r'\w+', normalize(text), flags=re.UNICODE)
            chunks = [' '.join(tokens[i:i+8]) for i in range(max(0,len(tokens)-7))]
            repeated = len(chunks) - len(set(chunks))
            similar = round(100*repeated/max(1,len(chunks)),1)
            originality = round(100-similar,1)
            method = 'Оценка повторов внутри документа; внешние источники не проверялись'
        return jsonify(filename=secure_filename(f.filename), characters=len(text), words=len(words), originality=originality, similarity=similar, method=method, note='Это предварительная проверка. Сервис не подключён к базе Антиплагиат.ВУЗ и не ищет совпадения в интернете.')
    except Exception as e:
        return jsonify(error='Не удалось прочитать файл. Проверьте формат и попробуйте ещё раз.'), 400
    finally:
        if path and os.path.exists(path): os.remove(path)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT','10000')))
