// Collapsible gallery sections.
// Each expansion shows its first few memories and hides the rest behind a
// "Show all N memories" button. Set up at load time, so new memories need no
// extra markup, and without JavaScript every memory simply shows.
//
// The hiding itself is in style.css, under html.js (set by script.js before
// the first paint), so hidden cards never request their lazy thumbnails:
// .js .block .memories:not(.is-expanded) > .memory:nth-child(n+5). This script adds
// the button and toggles .is-expanded. If it never runs, script.js expands
// every grid (it looks for the "gallery-ready" class this sets).
//
// Other scripts open or close a section by sending it an event instead of
// touching the class, so the button's label and aria-expanded stay right:
// "gallery:expand" (lightbox.js, eras.js) and "gallery:collapse" (eras.js).
(function () {
  "use strict";

  const VISIBLE = 4; // two rows on desktop; style.css hides from nth-child(n+5), change both together
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  document.querySelectorAll(".block").forEach(function (section) {
    const grid = section.querySelector(".memories");
    if (!grid) return;
    const count = grid.querySelectorAll(".memory").length;
    if (count <= VISIBLE) return;

    grid.id = grid.id || section.id + "-memories";

    const button = document.createElement("button");
    button.type = "button";
    button.className = "memories-toggle";
    button.setAttribute("aria-controls", grid.id);
    grid.insertAdjacentElement("afterend", button);

    function setExpanded(expanded) {
      grid.classList.toggle("is-expanded", expanded);
      button.setAttribute("aria-expanded", String(expanded));
      button.textContent = expanded ? "Show fewer" : "Show all " + count + " memories";
    }
    setExpanded(false);

    button.addEventListener("click", function () {
      const expanding = !grid.classList.contains("is-expanded");
      setExpanded(expanding);
      if (!expanding) {
        // The section just got much shorter; bring its heading back into view.
        section.scrollIntoView({ block: "start", behavior: reduceMotion.matches ? "instant" : "smooth" });
      }
    });

    // The viewer asks for this when a shared link points at a hidden memory,
    // and the era filter (eras.js) when the visitor picks a single era.
    section.addEventListener("gallery:expand", function () {
      setExpanded(true);
    });

    // The era filter asks for this when the visitor goes back to "All eras".
    // No scrolling here: the filter looks after the page's position. If the
    // focus is on a card that's about to be hidden, the button takes it.
    section.addEventListener("gallery:collapse", function () {
      const card = document.activeElement ? document.activeElement.closest(".memory") : null;
      const hidesFocus = card !== null && card.parentNode === grid &&
        Array.prototype.indexOf.call(grid.children, card) >= VISIBLE;
      setExpanded(false);
      if (hidesFocus) button.focus({ preventScroll: true });
    });
  });

  document.documentElement.classList.add("gallery-ready");
})();
