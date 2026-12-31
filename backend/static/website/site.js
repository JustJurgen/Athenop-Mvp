/* AthenOp public website: mobile navigation only. No tracking, no external requests. */
(function () {
  var toggle = document.querySelector(".menu-toggle");
  if (!toggle) return;
  toggle.addEventListener("click", function () {
    var nav = document.getElementById("mainnav");
    var open = nav.classList.toggle("open");
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
  });
})();
