/* Topic catalogue: client-side name filter and column sorting. */
(function () {
  "use strict";

  var table = document.getElementById("topic-table");
  var body = document.getElementById("topic-table-body");
  if (!table || !body) {
    return;
  }

  var rows = Array.prototype.slice.call(body.querySelectorAll("tr"));
  var filterInput = document.getElementById("topic-filter");
  var countNote = document.getElementById("topic-count");
  var emptyBlock = document.getElementById("topic-empty");
  var emptyTerm = document.getElementById("topic-empty-term");
  var clearFromEmpty = document.getElementById("topic-filter-clear-empty");
  var sortButtons = Array.prototype.slice.call(table.querySelectorAll(".sort-button"));
  var total = rows.length;
  var state = { key: "name", kind: "text", direction: "asc" };

  function valueOf(row, key) {
    if (key === "name") {
      return row.dataset.name.toLowerCase();
    }
    return Number(row.dataset[key] || 0);
  }

  function compareRows(a, b) {
    var left = valueOf(a, state.key);
    var right = valueOf(b, state.key);
    var result;
    if (state.kind === "text") {
      result = left.localeCompare(right);
    } else {
      result = left - right;
    }
    if (result === 0) {
      result = a.dataset.name.localeCompare(b.dataset.name);
    }
    return state.direction === "asc" ? result : -result;
  }

  function updateSortIndicators() {
    sortButtons.forEach(function (button) {
      var header = button.closest("th");
      if (!header) {
        return;
      }
      if (button.dataset.sortKey === state.key) {
        header.setAttribute("aria-sort", state.direction === "asc" ? "ascending" : "descending");
      } else {
        header.setAttribute("aria-sort", "none");
      }
    });
  }

  function describe(visible, term) {
    if (!countNote) {
      return;
    }
    if (!term) {
      countNote.textContent = "Showing all " + total + " topics. Click a column header to sort.";
      return;
    }
    countNote.textContent =
      "Showing " + visible + " of " + total + " topics matching “" + term + "”.";
  }

  function render() {
    var term = (filterInput && filterInput.value ? filterInput.value : "").trim();
    var lowered = term.toLowerCase();
    var visible = 0;

    rows.forEach(function (row) {
      var matches = !lowered || row.dataset.name.toLowerCase().indexOf(lowered) !== -1;
      row.hidden = !matches;
      if (matches) {
        visible += 1;
      }
    });

    rows
      .slice()
      .sort(compareRows)
      .forEach(function (row) {
        body.appendChild(row);
      });

    describe(visible, term);
    if (emptyBlock) {
      var showEmpty = lowered && visible === 0;
      emptyBlock.hidden = !showEmpty;
      if (showEmpty && emptyTerm) {
        emptyTerm.textContent = term;
      }
    }
    updateSortIndicators();
  }

  if (filterInput) {
    filterInput.addEventListener("input", render);
  }

  if (clearFromEmpty) {
    clearFromEmpty.addEventListener("click", function () {
      if (filterInput) {
        filterInput.value = "";
        filterInput.focus();
      }
      render();
    });
  }

  sortButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      var key = button.dataset.sortKey;
      var kind = button.dataset.sortKind || "text";
      if (state.key === key) {
        state.direction = state.direction === "asc" ? "desc" : "asc";
      } else {
        state.key = key;
        state.kind = kind;
        state.direction = kind === "text" ? "asc" : "desc";
      }
      render();
    });
  });

  updateSortIndicators();
})();
