/* Lag sparkline: hover, focus and tap read out a point's sample. */
(function () {
  "use strict";

  var chart = document.getElementById("lag-trend");
  if (!chart) {
    return;
  }

  var tooltip = document.getElementById("trend-tooltip");
  var points = Array.prototype.slice.call(chart.querySelectorAll(".sparkline__point"));
  var numberFormat = new Intl.NumberFormat("en-US");
  var prompt = "Hover or focus a point to read its sample.";

  function activate(point) {
    points.forEach(function (candidate) {
      candidate.classList.remove("is-active");
    });
    point.classList.add("is-active");
    if (tooltip) {
      tooltip.textContent =
        point.getAttribute("data-label") +
        " · total lag " +
        numberFormat.format(Number(point.getAttribute("data-lag")));
    }
  }

  points.forEach(function (point) {
    point.addEventListener("mouseenter", function () {
      activate(point);
    });
    point.addEventListener("focus", function () {
      activate(point);
    });
    point.addEventListener("click", function () {
      activate(point);
    });
  });

  chart.addEventListener("mouseleave", function () {
    points.forEach(function (candidate) {
      candidate.classList.remove("is-active");
    });
    if (tooltip) {
      tooltip.textContent = prompt;
    }
  });
})();
