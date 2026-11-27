/* New-topic form: mirrors the server rules before the request is sent. */
(function () {
  "use strict";

  var form = document.getElementById("new-topic-form");
  if (!form) {
    return;
  }

  var nameInput = document.getElementById("name");
  var partitionsInput = document.getElementById("partitions");
  var replicationInput = document.getElementById("replication_factor");
  var nameError = document.getElementById("name-error");
  var partitionsError = document.getElementById("partitions-error");
  var replicationError = document.getElementById("replication-error");
  var formError = document.getElementById("form-error");
  var submitButton = document.getElementById("new-topic-submit");
  var namePattern = /^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/;
  var pending = false;

  function setFieldError(input, node, message) {
    if (!node || !input) {
      return;
    }
    if (message) {
      node.textContent = message;
      node.hidden = false;
      input.setAttribute("aria-invalid", "true");
    } else {
      node.textContent = "";
      node.hidden = true;
      input.removeAttribute("aria-invalid");
    }
    var wrapper = input.closest(".field");
    if (wrapper) {
      wrapper.classList.toggle("field--invalid", Boolean(message));
    }
  }

  function clearFormError() {
    if (!formError) {
      return;
    }
    formError.textContent = "";
    formError.hidden = true;
  }

  function parseIntOrNull(value) {
    if (value === null || String(value).trim() === "") {
      return null;
    }
    var parsed = Number(value);
    if (!isFinite(parsed) || Math.floor(parsed) !== parsed) {
      return null;
    }
    return parsed;
  }

  form.addEventListener("submit", function (event) {
    if (pending) {
      event.preventDefault();
      return;
    }
    clearFormError();
    var invalid = [];
    var name = nameInput ? nameInput.value.trim() : "";
    var partitions = parseIntOrNull(partitionsInput ? partitionsInput.value : "");
    var replication = parseIntOrNull(replicationInput ? replicationInput.value : "");

    if (!name) {
      setFieldError(nameInput, nameError, "Topic name is required.");
      invalid.push(nameInput);
    } else if (!namePattern.test(name)) {
      setFieldError(
        nameInput,
        nameError,
        "Use letters, digits, dots, dashes or underscores (max 80 characters)."
      );
      invalid.push(nameInput);
    } else {
      setFieldError(nameInput, nameError, "");
    }

    if (partitions === null || partitions < 1 || partitions > 50) {
      setFieldError(partitionsInput, partitionsError, "Partitions must be between 1 and 50.");
      invalid.push(partitionsInput);
    } else {
      setFieldError(partitionsInput, partitionsError, "");
    }

    if (replication === null || replication < 1 || replication > 3) {
      setFieldError(
        replicationInput,
        replicationError,
        "Replication factor must be between 1 and 3."
      );
      invalid.push(replicationInput);
    } else {
      setFieldError(replicationInput, replicationError, "");
    }

    if (invalid.length) {
      event.preventDefault();
      invalid[0].focus();
      if (formError) {
        formError.textContent = "Fix the highlighted fields and try again.";
        formError.hidden = false;
      }
      return;
    }

    pending = true;
    if (submitButton) {
      submitButton.disabled = true;
      submitButton.textContent = "Creating topic…";
    }
  });
})();
