/* Sign-in form: inline validation, pending state, single credential error. */
(function () {
  "use strict";

  var form = document.getElementById("login-form");
  if (!form) {
    return;
  }

  var emailInput = document.getElementById("email");
  var passwordInput = document.getElementById("password");
  var emailError = document.getElementById("email-error");
  var passwordError = document.getElementById("password-error");
  var formError = document.getElementById("login-error");
  var submitButton = document.getElementById("login-submit");
  var toggleButton = document.getElementById("password-toggle");
  var demoButton = document.getElementById("use-demo-account");
  var nextInput = form.querySelector("input[name='next']");
  var pending = false;
  var emailPattern = /^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$/;

  function setFieldError(input, node, message) {
    if (!node) {
      return;
    }
    if (message) {
      node.textContent = message;
      node.hidden = false;
      input.setAttribute("aria-invalid", "true");
      input.setAttribute("aria-describedby", node.id);
    } else {
      node.textContent = "";
      node.hidden = true;
      input.removeAttribute("aria-invalid");
    }
  }

  function setFormError(message) {
    if (!formError) {
      return;
    }
    formError.textContent = message || "";
    formError.hidden = !message;
  }

  function clearErrors() {
    setFieldError(emailInput, emailError, "");
    setFieldError(passwordInput, passwordError, "");
    setFormError("");
  }

  function validate() {
    var errors = [];
    var email = emailInput.value.trim();
    if (!email) {
      setFieldError(emailInput, emailError, "Email is required.");
      errors.push(emailInput);
    } else if (!emailPattern.test(email)) {
      setFieldError(emailInput, emailError, "Enter a valid email address.");
      errors.push(emailInput);
    }
    if (!passwordInput.value) {
      setFieldError(passwordInput, passwordError, "Password is required.");
      errors.push(passwordInput);
    }
    return errors;
  }

  function setPending(value) {
    pending = value;
    if (!submitButton) {
      return;
    }
    submitButton.disabled = value;
    submitButton.textContent = value ? "Signing in…" : "Sign in";
  }

  if (toggleButton) {
    toggleButton.addEventListener("click", function () {
      var showing = passwordInput.type === "text";
      passwordInput.type = showing ? "password" : "text";
      toggleButton.textContent = showing ? "Show" : "Hide";
      toggleButton.setAttribute("aria-pressed", showing ? "false" : "true");
      passwordInput.focus();
    });
  }

  if (demoButton) {
    demoButton.addEventListener("click", function () {
      emailInput.value = "cenius@cenius.ai";
      passwordInput.value = "cenius";
      clearErrors();
      if (typeof form.requestSubmit === "function") {
        form.requestSubmit();
      } else {
        form.submit();
      }
    });
  }

  if (emailInput) {
    emailInput.addEventListener("input", function () {
      setFieldError(emailInput, emailError, "");
    });
  }

  if (passwordInput) {
    passwordInput.addEventListener("input", function () {
      setFieldError(passwordInput, passwordError, "");
    });
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (pending) {
      return;
    }
    clearErrors();
    var invalid = validate();
    if (invalid.length) {
      invalid[0].focus();
      return;
    }

    setPending(true);
    var payload = {
      email: emailInput.value.trim(),
      password: passwordInput.value,
      next: nextInput ? nextInput.value : ""
    };

    fetch("/api/auth/login", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json"
      },
      credentials: "same-origin",
      body: JSON.stringify(payload)
    })
      .then(function (response) {
        return response
          .json()
          .catch(function () {
            return {};
          })
          .then(function (data) {
            return { ok: response.ok, status: response.status, data: data };
          });
      })
      .then(function (result) {
        if (result.ok) {
          window.location.assign(result.data.redirect || "/dashboard");
          return;
        }
        var fieldErrors = result.data.field_errors || {};
        if (fieldErrors.email) {
          setFieldError(emailInput, emailError, fieldErrors.email);
        }
        if (fieldErrors.password) {
          setFieldError(passwordInput, passwordError, fieldErrors.password);
        }
        setFormError(result.data.message || "Sign in failed. Try again.");
        passwordInput.value = "";
        emailInput.focus();
        setPending(false);
      })
      .catch(function () {
        setFormError("Could not reach the server. Check your connection and try again.");
        setPending(false);
      });
  });
})();
