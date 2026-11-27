/* Message browser: appends older pages fetched with a keyset cursor. */
(function () {
  "use strict";

  var container = document.getElementById("load-more");
  var list = document.getElementById("message-list");
  if (!container || !list) {
    return;
  }

  var button = document.getElementById("load-more-button");
  var note = document.getElementById("load-more-note");
  var errorBox = document.getElementById("load-more-error");
  var progress = document.getElementById("message-progress");
  var topic = container.dataset.topic;
  var partition = container.dataset.partition;
  var total = Number(container.dataset.total || 0);
  var before = container.dataset.before;
  var shown = list.querySelectorAll(".message").length;
  var numberFormat = new Intl.NumberFormat("en-US");
  var loading = false;

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined && text !== null) {
      node.textContent = text;
    }
    return node;
  }

  function definition(label, value) {
    var row = element("div", "kv__row");
    row.appendChild(element("dt", null, label));
    var detail = element("dd", null, value);
    row.appendChild(detail);
    return row;
  }

  function buildMessage(message) {
    var item = element("li");
    var details = element("details", "message");
    details.setAttribute("data-message-id", String(message.id));

    var summary = element("summary", "message__summary");
    var meta = element("span", "message__meta");
    meta.appendChild(element("span", "message__offset", "offset " + numberFormat.format(message.offset)));
    meta.appendChild(element("span", "message__partition", "p" + message.partition));
    summary.appendChild(meta);
    summary.appendChild(element("span", "message__key", message.key || "—"));
    summary.appendChild(element("span", "message__preview", message.value_preview));
    var time = element("span", "message__time", message.timestamp_clock);
    time.setAttribute("title", message.timestamp_human);
    summary.appendChild(time);
    details.appendChild(summary);

    var body = element("div", "message__body");
    var kv = element("dl", "kv");
    kv.appendChild(definition("Key", message.key || "—"));
    kv.appendChild(definition("Partition", String(message.partition)));
    kv.appendChild(definition("Offset", numberFormat.format(message.offset)));
    kv.appendChild(definition("Timestamp", message.timestamp_human));
    body.appendChild(kv);

    var codeBlock = element("div", "code-block");
    codeBlock.appendChild(element("p", "code-block__label", "Value"));
    var pre = element("pre");
    pre.appendChild(element("code", null, message.value_pretty));
    codeBlock.appendChild(pre);
    body.appendChild(codeBlock);

    details.appendChild(body);
    item.appendChild(details);
    return item;
  }

  function setError(message) {
    if (!errorBox) {
      return;
    }
    errorBox.textContent = message || "";
    errorBox.hidden = !message;
  }

  function setLoading(value) {
    loading = value;
    if (!button) {
      return;
    }
    button.disabled = value;
    button.textContent = value ? "Loading…" : "Load more messages";
  }

  function applyHasMore(hasMore) {
    if (button) {
      button.hidden = !hasMore;
    }
    if (note) {
      note.hidden = hasMore;
    }
  }

  // The markup ships the no-JS "load more" link; once this script runs the
  // button takes over and appends pages instead of reloading the document.
  applyHasMore(container.dataset.hasMore === "true");

  if (button) {
    button.addEventListener("click", function () {
      if (loading || !before) {
        return;
      }
      setError("");
      setLoading(true);

      var params = new URLSearchParams();
      if (partition !== "") {
        params.set("partition", partition);
      }
      params.set("before", before);

      fetch("/api/topics/" + encodeURIComponent(topic) + "/messages?" + params.toString(), {
        headers: { Accept: "application/json" },
        credentials: "same-origin"
      })
        .then(function (response) {
          return response
            .json()
            .catch(function () {
              return {};
            })
            .then(function (data) {
              return { ok: response.ok, data: data };
            });
        })
        .then(function (result) {
          if (!result.ok) {
            setError(result.data.message || "Could not load more messages.");
            setLoading(false);
            return;
          }
          var messages = result.data.messages || [];
          messages.forEach(function (message) {
            list.appendChild(buildMessage(message));
          });
          shown += messages.length;
          before = result.data.next_before ? String(result.data.next_before) : "";
          if (progress) {
            progress.textContent =
              "Showing the newest " +
              shown +
              " of " +
              numberFormat.format(total) +
              " messages. Select a row to see the full key and value.";
          }
          applyHasMore(Boolean(result.data.has_more) && messages.length > 0);
          setLoading(false);
        })
        .catch(function () {
          setError("Could not reach the server. Try again.");
          setLoading(false);
        });
    });
  }
})();
