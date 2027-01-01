/* AthenOp public website: header menus only. No tracking, no external requests. */
(function () {
  var controls = Array.prototype.slice.call(document.querySelectorAll("details[data-header-control]"));
  if (!controls.length) return;

  // Only one header menu open at a time; close on outside click and on Escape.
  controls.forEach(function (details) {
    details.addEventListener("toggle", function () {
      if (!details.open) return;
      controls.forEach(function (other) {
        if (other !== details) other.open = false;
      });
    });
  });
  document.addEventListener("click", function (event) {
    controls.forEach(function (details) {
      if (!details.open) return;
      // outside the menu, or on the dimmed backdrop of the phone menu (its pseudo-element: the target is the details itself)
      if (!details.contains(event.target) || event.target === details) details.open = false;
    });
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") controls.forEach(function (details) { details.open = false; });
  });

  // A team photo that cannot be loaded is removed, so the initials underneath show instead of a broken image.
  Array.prototype.forEach.call(document.querySelectorAll(".avatar img"), function (img) {
    img.addEventListener("error", function () { img.remove(); });
  });
})();
