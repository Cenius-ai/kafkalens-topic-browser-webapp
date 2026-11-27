/* Shared shell behaviour: dialog plumbing and progressive-enhancement markers. */
(function () {
  "use strict";

  // Controls that only work with JavaScript stay hidden until this point, and
  // controls that exist purely as a no-JS fallback step out of the way.
  var jsOnly = document.querySelectorAll("[data-js-only]");
  Array.prototype.forEach.call(jsOnly, function (node) {
    node.hidden = false;
  });
  var noJs = document.querySelectorAll("[data-no-js]");
  Array.prototype.forEach.call(noJs, function (node) {
    node.hidden = true;
  });

  function openDialog(id) {
    var dialog = document.getElementById(id);
    if (!dialog || typeof dialog.showModal !== "function") {
      return;
    }
    dialog.showModal();
    var focusTarget = dialog.querySelector("button[type='button']");
    if (focusTarget) {
      focusTarget.focus();
    }
  }

  function closeDialog(dialog) {
    if (dialog && typeof dialog.close === "function") {
      dialog.close();
    }
  }

  document.addEventListener("click", function (event) {
    var opener = event.target.closest("[data-dialog-open]");
    if (opener) {
      event.preventDefault();
      openDialog(opener.getAttribute("data-dialog-open"));
      return;
    }
    var closer = event.target.closest("[data-dialog-close]");
    if (closer) {
      event.preventDefault();
      closeDialog(closer.closest("dialog"));
    }
  });

  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape") {
      return;
    }
    var open = document.querySelector("dialog[open]");
    if (open) {
      closeDialog(open);
    }
  });
})();
