/* ================================================================
   Document Translation Tool — Frontend Logic
   ================================================================ */

let selectedFile = null;
let currentTaskId = null;
let pollInterval = null;

// DOM elements
const uploadArea = document.getElementById("uploadArea");
const fileInput = document.getElementById("fileInput");
const fileInfo = document.getElementById("fileInfo");
const fileName = document.getElementById("fileName");
const fileSize = document.getElementById("fileSize");
const btnRemove = document.getElementById("btnRemove");
const btnTranslate = document.getElementById("btnTranslate");
const progressSection = document.getElementById("progressSection");
const progressBar = document.getElementById("progressBar");
const progressPercent = document.getElementById("progressPercent");
const progressStatus = document.getElementById("progressStatus");
const progressTitle = document.getElementById("progressTitle");
const resultSection = document.getElementById("resultSection");
const resultSuccess = document.getElementById("resultSuccess");
const resultError = document.getElementById("resultError");
const resultFilename = document.getElementById("resultFilename");
const btnDownload = document.getElementById("btnDownload");
const errorMessage = document.getElementById("errorMessage");
const btnRetry = document.getElementById("btnRetry");

// --- Event listeners ---

uploadArea.addEventListener("click", () => fileInput.click());

uploadArea.addEventListener("dragover", (e) => {
    e.preventDefault();
    uploadArea.classList.add("dragover");
});

uploadArea.addEventListener("dragleave", () => {
    uploadArea.classList.remove("dragover");
});

uploadArea.addEventListener("drop", (e) => {
    e.preventDefault();
    uploadArea.classList.remove("dragover");
    const files = e.dataTransfer.files;
    if (files.length > 0) handleFile(files[0]);
});

fileInput.addEventListener("change", () => {
    if (fileInput.files.length > 0) handleFile(fileInput.files[0]);
});

btnRemove.addEventListener("click", clearFile);

btnTranslate.addEventListener("click", startTranslation);

btnRetry.addEventListener("click", () => {
    clearFile();
    resetUI();
});

// --- File handling ---

function handleFile(file) {
    const ext = file.name.split(".").pop().toLowerCase();
    const allowed = ["pdf", "docx", "md", "txt"];

    if (!allowed.includes(ext)) {
        alert(`不支持的文件格式: .${ext}\n支持: ${allowed.join(", ")}`);
        return;
    }

    const maxSizeMB = 20;
    if (file.size > maxSizeMB * 1024 * 1024) {
        alert(`文件太大，最大支持 ${maxSizeMB}MB`);
        return;
    }

    selectedFile = file;
    fileName.textContent = file.name;
    fileSize.textContent = formatSize(file.size);
    fileInfo.classList.remove("hidden");
    uploadArea.style.display = "none";

    // Reset results
    resetUI();
}

function clearFile() {
    selectedFile = null;
    fileInput.value = "";
    fileInfo.classList.add("hidden");
    uploadArea.style.display = "";
    resetUI();
    stopPolling();
}

function formatSize(bytes) {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

function resetUI() {
    progressSection.classList.add("hidden");
    resultSection.classList.add("hidden");
    resultSuccess.classList.add("hidden");
    resultError.classList.add("hidden");
    progressBar.style.width = "0%";
    progressPercent.textContent = "0%";
    stopPolling();
}

// --- Translation flow ---

async function startTranslation() {
    if (!selectedFile) return;

    btnTranslate.disabled = true;
    btnTranslate.textContent = "上传中...";

    const formData = new FormData();
    formData.append("file", selectedFile);

    try {
        // Step 1: Upload and start translation
        const response = await fetch("/translate", {
            method: "POST",
            body: formData,
        });

        const data = await response.json();

        if (!response.ok) {
            showError(data.error || "上传失败");
            btnTranslate.disabled = false;
            btnTranslate.textContent = "开始翻译";
            return;
        }

        currentTaskId = data.task_id;
        btnTranslate.textContent = "翻译中...";

        // Show progress
        progressSection.classList.remove("hidden");
        resultSection.classList.add("hidden");

        // Step 2: Poll progress
        startPolling(currentTaskId);

    } catch (err) {
        showError("网络错误: " + err.message);
        btnTranslate.disabled = false;
        btnTranslate.textContent = "开始翻译";
    }
}

function startPolling(taskId) {
    stopPolling();

    pollInterval = setInterval(async () => {
        try {
            const response = await fetch(`/progress/${taskId}`);
            const data = await response.json();

            if (data.error) {
                stopPolling();
                showError(data.error);
                btnTranslate.disabled = false;
                btnTranslate.textContent = "开始翻译";
                return;
            }

            // Update progress
            const pct = data.progress || 0;
            progressBar.style.width = pct + "%";
            progressPercent.textContent = pct + "%";
            progressStatus.textContent = statusMessage(data.status);

            if (data.status === "completed") {
                stopPolling();
                showSuccess(data.output_name, taskId);
                btnTranslate.disabled = false;
                btnTranslate.textContent = "开始翻译";
                progressTitle.textContent = "翻译完成 ✓";
            } else if (data.status === "error") {
                stopPolling();
                showError(data.error || "翻译过程中出现错误");
                btnTranslate.disabled = false;
                btnTranslate.textContent = "开始翻译";
            }

        } catch (err) {
            stopPolling();
            showError("获取进度失败: " + err.message);
            btnTranslate.disabled = false;
            btnTranslate.textContent = "开始翻译";
        }
    }, 500);
}

function stopPolling() {
    if (pollInterval) {
        clearInterval(pollInterval);
        pollInterval = null;
    }
}

function statusMessage(status) {
    switch (status) {
        case "starting": return "正在准备...";
        case "initializing": return "初始化翻译引擎...";
        case "translating": return "正在翻译文档内容...";
        case "completed": return "翻译完成！";
        case "error": return "翻译出错";
        default: return status;
    }
}

function showSuccess(filename, taskId) {
    resultSection.classList.remove("hidden");
    resultSuccess.classList.remove("hidden");
    resultError.classList.add("hidden");
    resultFilename.textContent = filename;
    btnDownload.href = `/download/${taskId}`;
    btnDownload.textContent = "下载翻译文档";
}

function showError(msg) {
    resultSection.classList.remove("hidden");
    resultError.classList.remove("hidden");
    resultSuccess.classList.add("hidden");
    errorMessage.textContent = msg;
}
