document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("bill-upload-form");
  const input = document.getElementById("bill_pdf");
  const dropzone = document.getElementById("upload-dropzone");
  const status = document.getElementById("upload-status");
  const submit = document.getElementById("upload-submit");
  const maxBytes = 10 * 1024 * 1024;
  const allowedExtensions = [".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"];
  if (!form || !input || !dropzone || !status || !submit) return;

  const showFile = () => {
    const file = input.files[0];
    document.getElementById("file-clear").hidden = !file;
    dropzone.classList.toggle("file-ready", Boolean(file && file.size <= maxBytes && allowedExtensions.some(ext=>file.name.toLowerCase().endsWith(ext))));
    if (!file) {
      status.textContent = "No file selected";
      status.classList.remove("text-danger");
      return true;
    }
    const extension = file.name.toLowerCase().slice(file.name.lastIndexOf("."));
    if (!allowedExtensions.includes(extension)) {
      status.textContent = "Choose a PDF, PNG, JPEG, TIFF, or WebP bill.";
      status.classList.add("text-danger");
      return false;
    }
    if (file.size > maxBytes) {
      status.textContent = "This file is larger than the 10 MB limit.";
      status.classList.add("text-danger");
      return false;
    }
    status.textContent = `${file.name} · ${(file.size / (1024 * 1024)).toFixed(2)} MB`;
    status.classList.remove("text-danger");
    return true;
  };

  document.getElementById("file-clear").onclick = () => {
    input.value = "";
    showFile();
    input.focus();
  };
  input.addEventListener("change", showFile);
  ["dragenter", "dragover"].forEach((eventName) => {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.add("is-dragging");
    });
  });
  ["dragleave", "drop"].forEach((eventName) => {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.remove("is-dragging");
    });
  });
  dropzone.addEventListener("drop", (event) => {
    if (event.dataTransfer.files.length) {
      input.files = event.dataTransfer.files;
      showFile();
    }
  });
  form.addEventListener("submit", (event) => {
    if (!showFile()) {
      event.preventDefault();
      return;
    }
    submit.disabled = true;
    submit.textContent = "Processing bill…";
  });
});
