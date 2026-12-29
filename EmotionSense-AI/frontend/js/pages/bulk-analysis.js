
document.addEventListener("DOMContentLoaded", () => {
    const fileInput = document.getElementById("fileInput");
    const uploadArea = document.getElementById("uploadArea");
    const browseButton = document.getElementById("browseFileButton");
    const selectedFile = document.getElementById("selectedFile");
    const fileName = document.getElementById("fileName");
    const fileSize = document.getElementById("fileSize");
    const removeFileButton = document.getElementById("removeFileButton");
    const uploadError = document.getElementById("uploadError");
    const previewCard = document.getElementById("previewCard");
    const previewCount = document.getElementById("previewCount");
    const previewTableBody = document.getElementById("previewTableBody");
    const resetButton = document.getElementById("resetBulkButton");
    const startButton = document.getElementById("startBulkAnalysisButton");
    const bulkStatus = document.getElementById("bulkStatus");

    const MAX_FILE_SIZE = 5 * 1024 * 1024;
    const MAX_PREVIEW_ROWS = 10;

    let currentFile = null;
    let currentTexts = [];
    let currentContent = "";
    let currentHeaders = [];
    let lastBatchResult = null;

    function escapeHtml(value) { return String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

    function csvCell(value) {
        const raw = String(value ?? '');
        // Neutralize spreadsheet formula injection from untrusted uploaded text.
        const safe = /^[=+\-@\t\r]/.test(raw) ? "'" + raw : raw;
        return '"' + safe.replace(/"/g, '""') + '"';
    }

    function getLanguage() {
        return document.documentElement.lang || "en";
    }

    function translate(arabic, english) {
        return getLanguage() === "ar" ? arabic : english;
    }

    function showError(message) {
        uploadError.textContent = message;
        uploadError.hidden = false;
    }

    function clearError() {
        uploadError.textContent = "";
        uploadError.hidden = true;
    }

    function formatFileSize(bytes) {
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1024 * 1024) {
            return (bytes / 1024).toFixed(1) + " KB";
        }
        return (bytes / (1024 * 1024)).toFixed(2) + " MB";
    }

    function resetPreview() {
        currentTexts = [];
        previewTableBody.replaceChildren();
        document.getElementById("batchResultsTable")?.remove();
        document.getElementById("exportBatchResults")?.remove();
        const picker=document.getElementById("csvColumnPicker"); if(picker)picker.hidden=true;
        previewCard.hidden = true;
        previewCount.textContent = "0";
        startButton.disabled = true;
    }

    function resetPage() {
        currentFile = null;
        currentContent = ""; currentHeaders = []; lastBatchResult = null;
        fileInput.value = "";

        selectedFile.hidden = true;
        uploadArea.hidden = false;

        fileName.textContent = "";
        fileSize.textContent = "";

        clearError();
        resetPreview();

        bulkStatus.textContent = "";
    }

    function parseCSVLine(line) {
        const values = [];
        let value = "";
        let insideQuotes = false;

        for (let i = 0; i < line.length; i++) {
            const char = line[i];

            if (char === '"') {
                if (insideQuotes && line[i + 1] === '"') {
                    value += '"';
                    i++;
                } else {
                    insideQuotes = !insideQuotes;
                }
            } else if (char === "," && !insideQuotes) {
                values.push(value.trim());
                value = "";
            } else {
                value += char;
            }
        }

        values.push(value.trim());
        return values;
    }

    function extractCSVTexts(content, selectedIndex = null) {
        const lines = content
            .replace(/^\uFEFF/, "")
            .split(/\r?\n/)
            .filter(line => line.trim() !== "");

        if (lines.length === 0) return [];

        const firstRow = parseCSVLine(lines[0]);

        const textColumnIndex = firstRow.findIndex(value =>
            ["text", "content", "sentence", "review", "comment", "النص", "المحتوى", "التعليق"]
                .includes(value.trim().toLowerCase())
        );

        const columnIndex = selectedIndex !== null ? selectedIndex : (textColumnIndex >= 0 ? textColumnIndex : 0);
        const startIndex = 1;

        return lines.slice(startIndex)
            .map(line => parseCSVLine(line)[columnIndex] || "")
            .map(value => value.trim())
            .filter(value => value !== "");
    }

    function extractTXTTexts(content) {
        return content
            .replace(/^\uFEFF/, "")
            .split(/\r?\n/)
            .map(line => line.trim())
            .filter(line => line !== "");
    }

    function displayPreview(texts) {
        previewTableBody.replaceChildren();

        texts.slice(0, MAX_PREVIEW_ROWS).forEach((text, index) => {
            const row = document.createElement("tr");
            const numberCell = document.createElement("td");
            const textCell = document.createElement("td");

            numberCell.textContent = index + 1;
            textCell.textContent = text;

            row.append(numberCell, textCell);
            previewTableBody.appendChild(row);
        });

        previewCount.textContent = texts.length;
        previewCard.hidden = false;
        startButton.disabled = texts.length === 0;
    }

    function processFile(file) {
        if (!file) return;

        resetPreview();
        clearError();
        bulkStatus.textContent = "";

        const extension = file.name.split(".").pop().toLowerCase();

        if (!["csv", "txt"].includes(extension)) {
            showError(translate(
                "صيغة الملف غير مدعومة. اختاري CSV أو TXT.",
                "Unsupported file format. Please select a CSV or TXT file."
            ));
            return;
        }

        if (file.size > MAX_FILE_SIZE) {
            showError(translate(
                "حجم الملف أكبر من الحد المسموح (5 ميجابايت).",
                "File size exceeds the 5 MB limit."
            ));
            return;
        }

        currentFile = file;

        const reader = new FileReader();

        reader.onload = event => {
            try {
                const content = event.target.result;
                currentContent = content;
                if(extension === "csv") {
                    currentHeaders = parseCSVLine(content.replace(/^\uFEFF/, "").split(/\r?\n/)[0] || "");
                    const select=document.getElementById("textColumnSelect");
                    const picker=document.getElementById("csvColumnPicker");
                    const preferred=currentHeaders.findIndex(v=>["text","content","sentence","review","comment","post","النص","المحتوى","التعليق"].includes(v.trim().toLowerCase()));
                    if(select){select.innerHTML=currentHeaders.map((h,i)=>`<option value="${i}" ${i===(preferred>=0?preferred:0)?"selected":""}>${escapeHtml(h || `Column ${i+1}`)}</option>`).join("");}
                    if(picker)picker.hidden=false;
                    currentTexts=extractCSVTexts(content,preferred>=0?preferred:0);
                } else {
                    currentHeaders=[];
                    currentTexts=extractTXTTexts(content);
                }
                if(currentTexts.length>500){currentFile=null;showError(translate("الحد الأقصى 500 نص في الدفعة الواحدة.","A batch can contain at most 500 text rows."));resetPreview();return;}

                if (currentTexts.length === 0) {
                    currentFile = null;

                    showError(translate(
                        "لم يتم العثور على نصوص صالحة داخل الملف.",
                        "No valid text entries were found in this file."
                    ));

                    resetPreview();
                    return;
                }

                fileName.textContent = file.name;
                fileSize.textContent = formatFileSize(file.size);

                uploadArea.hidden = true;
                selectedFile.hidden = false;

                displayPreview(currentTexts);

                bulkStatus.textContent = translate(
                    `تم العثور على ${currentTexts.length} نص.`,
                    `${currentTexts.length} text entries found.`
                );

            } catch (error) {
                currentFile = null;

                showError(translate(
                    "تعذر قراءة محتوى الملف.",
                    "Unable to read the file contents."
                ));

                resetPreview();
            }
        };

        reader.onerror = () => {
            currentFile = null;

            showError(translate(
                "حدث خطأ أثناء قراءة الملف.",
                "An error occurred while reading the file."
            ));

            resetPreview();
        };

        reader.readAsText(file, "UTF-8");
    }

    browseButton.addEventListener("click", () => {
        fileInput.click();
    });

    fileInput.addEventListener("change", () => {
        if (fileInput.files.length > 0) {
            processFile(fileInput.files[0]);
        }
    });

    removeFileButton.addEventListener("click", resetPage);
    resetButton.addEventListener("click", resetPage);

    uploadArea.addEventListener("dragover", event => {
        event.preventDefault();
        uploadArea.classList.add("drag-over");
    });

    uploadArea.addEventListener("dragleave", event => {
        event.preventDefault();
        uploadArea.classList.remove("drag-over");
    });

    uploadArea.addEventListener("drop", event => {
        event.preventDefault();
        uploadArea.classList.remove("drag-over");

        const file = event.dataTransfer.files[0];

        if (file) {
            processFile(file);
        }
    });

    startButton.addEventListener("click", () => {
        if (!currentFile || currentTexts.length === 0) return;

        startButton.disabled = true;
        document.getElementById('batchResultsTable')?.remove();
        document.getElementById('exportBatchResults')?.remove();
        startButton.querySelector(".button-text").textContent = translate("جارٍ التحليل...", "Analyzing...");
        bulkStatus.textContent = translate("جارٍ إرسال الملف للتحليل...", "Uploading file and analyzing texts...");
        const selectedHeader=currentFile.name.toLowerCase().endsWith('.csv')?currentHeaders[Number(document.getElementById("textColumnSelect")?.value||0)]:null;
        window.EmotionSenseAPI.upload(currentFile,selectedHeader)
          .then(result => {
            lastBatchResult=result;
            const modelUnavailable = result.succeeded === 0 && result.results.every(r => !r.success && /model is not ready|model unavailable|no fine-tuned|checkpoint/i.test(r.error || ''));
            const countText = translate(`اكتمل تحليل ${result.succeeded} من ${result.total} نص.`, `${result.succeeded} of ${result.total} texts analyzed.`);
            const unavailableText = window.translations?.[getLanguage()]?.batchModelUnavailable || translate('النموذج المحلي ذو الفئات الست غير جاهز. لم يتم تحليل أي نصوص.', 'The local six-class model is not ready. No texts were analyzed.');
            bulkStatus.textContent = modelUnavailable ? `${unavailableText} (${countText})` : countText;
            const resultRows = result.results.map((r,i) => `<tr><td>${i+1}</td><td>${escapeHtml(r.text)}</td><td>${r.success ? escapeHtml(r.emotion) : escapeHtml(r.error)}</td><td>${r.success ? (r.confidence*100).toFixed(1)+'%' : '—'}</td></tr>`).join('');
            let table=document.getElementById('batchResultsTable');
            if(!table){table=document.createElement('table');table.id='batchResultsTable';previewCard.appendChild(table);}
            table.innerHTML=`<thead><tr><th>#</th><th>Text</th><th>Result</th><th>Confidence</th></tr></thead><tbody>${resultRows}</tbody>`;
            let exportButton=document.getElementById('exportBatchResults');if(!exportButton){exportButton=document.createElement('button');exportButton.id='exportBatchResults';exportButton.type='button';exportButton.className='secondary-button';exportButton.textContent=translate('تصدير النتائج CSV','Export results CSV');previewCard.appendChild(exportButton);}
            exportButton.onclick=()=>{const header=['text','emotion','confidence','success','error'];const csv=[header.join(','),...result.results.map(r=>[r.text,r.emotion||'',r.confidence??'',r.success,r.error||''].map(csvCell).join(','))].join('\r\n');const blob=new Blob(['\ufeff'+csv],{type:'text/csv;charset=utf-8'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='emotionsense-batch-results.csv';a.click();URL.revokeObjectURL(url);};
          })
          .catch(error => { bulkStatus.textContent = error.message; })
          .finally(() => { startButton.disabled = false; startButton.querySelector(".button-text").textContent=translate("بدء التحليل","Start Analysis"); });
    });

    document.getElementById("textColumnSelect")?.addEventListener("change",()=>{
        if(!currentFile || !currentContent)return;
        currentTexts=extractCSVTexts(currentContent,Number(document.getElementById("textColumnSelect").value));
        if(currentTexts.length>500){showError(translate("الحد الأقصى 500 نص في الدفعة الواحدة.","A batch can contain at most 500 text rows."));startButton.disabled=true;return;}
        clearError();displayPreview(currentTexts);bulkStatus.textContent=translate(`تم تحديد ${currentTexts.length} نصًا.`,`Selected ${currentTexts.length} text entries.`);
    });

    resetPage();
});
