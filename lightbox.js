// Click-to-enlarge viewer for the gallery.
// Builds itself at load time and works on every ".memory img". The cards show
// a small thumbnail (src); the viewer opens the full-size original named in
// data-full (or the src itself if there's no data-full). Each thumbnail sits
// in a link to its original (a.memory__link), so without JavaScript a click
// still opens the original; this script turns that link into the viewer's
// button. Browsing stays inside the clicked image's expansion section and
// stops at either end.
(function () {
  "use strict";

  const galleryImages = document.querySelectorAll(".memory img");
  if (!galleryImages.length || typeof HTMLDialogElement !== "function") return;

  function icon(path) {
    return '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="' + path + '"/></svg>';
  }

  // Build the viewer once.
  const dialog = document.createElement("dialog");
  dialog.className = "lightbox";
  dialog.setAttribute("aria-label", "Image viewer");
  dialog.innerHTML =
    '<button type="button" class="lightbox__btn lightbox__close" aria-label="Close image viewer">' + icon("M6 6l12 12M18 6 6 18") + "</button>" +
    // Zoom is a toggle: its name stays "Zoom" and aria-pressed carries the
    // state. The plus's upright stroke is a path of its own, which style.css
    // hides while zoomed, leaving a minus.
    '<button type="button" class="lightbox__btn lightbox__zoom" aria-label="Zoom" aria-pressed="false" aria-disabled="true">' +
    '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
    '<path d="M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.2 15.2 20 20M7.5 10.5h6"/>' +
    '<path class="lightbox__zoom-plus" d="M10.5 7.5v6"/></svg></button>' +
    '<div class="lightbox__stage">' +
    '<div class="lightbox__spinner" aria-hidden="true"></div>' +
    '<img class="lightbox__img" alt="" draggable="false">' +
    '<p class="lightbox__error">This image could not be loaded.</p>' +
    "</div>" +
    '<div class="lightbox__bar">' +
    '<p class="lightbox__caption"></p>' +
    '<div class="lightbox__controls">' +
    '<button type="button" class="lightbox__btn lightbox__prev" aria-label="Previous image">' + icon("M15 5l-7 7 7 7") + "</button>" +
    '<span class="lightbox__counter"></span>' +
    '<button type="button" class="lightbox__copy">' +
    icon("M10 14a4 4 0 0 0 5.66 0l3-3a4 4 0 0 0-5.66-5.66l-1 1M14 10a4 4 0 0 0-5.66 0l-3 3a4 4 0 0 0 5.66 5.66l1-1") +
    '<span class="lightbox__copy-label">Copy link</span></button>' +
    '<button type="button" class="lightbox__btn lightbox__next" aria-label="Next image">' + icon("M9 5l7 7-7 7") + "</button>" +
    "</div>" +
    "</div>" +
    '<p class="lightbox__status" aria-live="polite"></p>';
  document.body.appendChild(dialog);

  const closeBtn = dialog.querySelector(".lightbox__close");
  const zoomBtn = dialog.querySelector(".lightbox__zoom");
  const stage = dialog.querySelector(".lightbox__stage");
  const img = dialog.querySelector(".lightbox__img");
  const bar = dialog.querySelector(".lightbox__bar");
  const controls = dialog.querySelector(".lightbox__controls");
  const caption = dialog.querySelector(".lightbox__caption");
  const counter = dialog.querySelector(".lightbox__counter");
  const prevBtn = dialog.querySelector(".lightbox__prev");
  const nextBtn = dialog.querySelector(".lightbox__next");
  const copyBtn = dialog.querySelector(".lightbox__copy");
  const copyLabel = dialog.querySelector(".lightbox__copy-label");
  const status = dialog.querySelector(".lightbox__status");

  let items = []; // gallery images in the open section
  let index = 0;
  let opener = null; // link (or image) that opened the viewer
  let savedScrollY = 0;
  let loadToken = 0; // ignores load events from images we've already moved past
  let zoomed = false;
  let copyTimer = 0;
  let leftByLink = false; // the address moved to something that isn't an image, which closed the viewer
  let returnHash = ""; // what the address held before the viewer opened, e.g. an era link ("wotlk")

  // The full-size original for a gallery image: data-full, else the src.
  function fullSrc(galleryImg) {
    return galleryImg.getAttribute("data-full") || galleryImg.getAttribute("src");
  }

  // Shareable links: each gallery image gets an id from its original's
  // filename (data-full, else src; never the thumbnail's), or from a data-slug
  // attribute, e.g. Ragnaros.PNG -> #ragnaros and
  // "Protector Kaolan-N.jpg" -> #protector-kaolan-n. Links match without
  // regard to case, so ids are checked for collisions the same way.
  // Copy link shares the page's public address (its canonical link, e.g.
  // https://www.theramoreguard.com/classic/) plus the image's #slug, so links
  // copied from a local preview still point at the live site.
  const canonical = document.querySelector('link[rel="canonical"]');
  const PAGE_URL = (canonical ? canonical.href : location.href).split("#")[0];
  const imageBySlug = new Map();
  const slugByImage = new Map();
  const takenIds = new Set();
  document.querySelectorAll("[id]").forEach(function (el) {
    takenIds.add(el.id.toLowerCase());
  });

  function slugFor(galleryImg) {
    if (galleryImg.dataset.slug) return galleryImg.dataset.slug.trim().toLowerCase();
    const file = decodeURIComponent(fullSrc(galleryImg).split("/").pop());
    return file.replace(/\.[^.]+$/, "").toLowerCase()
      .replace(/[\s_]+/g, "-")
      .replace(/[^a-z0-9-]/g, "")
      .replace(/-+/g, "-")
      .replace(/^-|-$/g, "");
  }

  galleryImages.forEach(function (galleryImg) {
    const slug = slugFor(galleryImg);
    if (!slug || takenIds.has(slug)) {
      console.error('Gallery link "#' + slug + '" for ' + fullSrc(galleryImg) +
        " is empty or already used by another id or image. Give the image a unique data-slug.");
      return;
    }
    takenIds.add(slug);
    imageBySlug.set(slug, galleryImg);
    slugByImage.set(galleryImg, slug);
    galleryImg.id = slug;
  });

  // Make every gallery image open the viewer by click, tap, Enter or Space.
  // The control is the image's link to its original (one focus stop per card);
  // an image without that link becomes the control itself.
  function triggerFor(galleryImg) {
    const link = galleryImg.parentElement;
    return link && link.matches("a.memory__link") ? link : galleryImg;
  }

  galleryImages.forEach(function (galleryImg) {
    const trigger = triggerFor(galleryImg);
    const isLink = trigger !== galleryImg;
    if (!isLink) trigger.tabIndex = 0;
    trigger.setAttribute("role", "button");
    trigger.setAttribute("aria-haspopup", "dialog");
    trigger.setAttribute("aria-label", "View larger: " + galleryImg.alt);
    trigger.addEventListener("click", function (e) {
      // Ctrl/Cmd/Shift/Alt-click on the link still opens the original the usual way.
      if (isLink && (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey)) return;
      e.preventDefault();
      open(galleryImg);
    });
    trigger.addEventListener("keydown", function (e) {
      if (e.key === "Enter") {
        e.preventDefault(); // the link's own Enter would click again on key repeat
        if (!e.repeat) open(galleryImg);
      } else if (e.key === " ") {
        e.preventDefault(); // stop the page scrolling; opens on keyup like a button
      }
    });
    trigger.addEventListener("keyup", function (e) {
      if (e.key === " ") open(galleryImg);
    });
  });

  // Point the viewer at a gallery image: the images it browses (the image's
  // section) and where closing returns to. Gives the image's place among them.
  function aim(galleryImg) {
    opener = triggerFor(galleryImg);
    const section = galleryImg.closest(".block") || document;
    items = Array.prototype.slice.call(section.querySelectorAll(".memory img"));
    savedScrollY = window.scrollY;
    return items.indexOf(galleryImg);
  }

  function open(galleryImg) {
    if (dialog.open) return;
    const i = aim(galleryImg);
    leftByLink = false;
    // An era link in the address (/classic/#wotlk) comes back on close; an
    // image link doesn't, since the viewer is what it stood for.
    returnHash = imageBySlug.has(hashSlug()) ? "" : location.hash.slice(1);
    document.documentElement.classList.add("lightbox-open");
    dialog.showModal();
    closeBtn.focus();
    show(i);
  }

  // Esc (native dialog cancel), the X button and backdrop clicks all end here.
  // So does an address that stops naming an image (openFromHash): then the
  // address and the scroll position are already where the visitor went, so
  // they're left alone.
  dialog.addEventListener("close", function () {
    // This runs a moment after the viewer closes. If a card was opened in
    // between, the viewer is in use again and must keep its image.
    if (dialog.open) return;
    loadToken++;
    setZoom(false);
    img.removeAttribute("src");
    document.documentElement.classList.remove("lightbox-open");
    if (!leftByLink) {
      setHash(returnHash);
      if (window.scrollY !== savedScrollY) window.scrollTo({ top: savedScrollY, behavior: "instant" });
    }
    if (opener) opener.focus({ preventScroll: true });
    // A link to another era has hidden that card (eras.js), so it can't take
    // focus: the era's heading takes it instead. So does the card's own era
    // when Back to "All eras" has folded it and the card is past the fold.
    if (leftByLink && document.activeElement !== opener) {
      focusLinkedSection(opener ? opener.closest(".block") : null);
    }
    opener = null;
  });

  // Focus the heading of the gallery section the address names (/classic/#tbc,
  // in any case, as eras.js reads it), or of the given section when it names
  // none, without scrolling. The heading only takes focus for this, so its
  // tabindex goes again once focus moves on.
  function focusLinkedSection(fallback) {
    const id = hashSlug();
    const section = Array.prototype.find.call(document.querySelectorAll(".block"), function (s) {
      return s.id.toLowerCase() === id;
    }) || fallback;
    const heading = section && section.querySelector("h2, h3");
    if (!heading) return;
    if (!heading.hasAttribute("tabindex")) {
      heading.tabIndex = -1;
      heading.addEventListener("blur", function () {
        heading.removeAttribute("tabindex");
      }, { once: true });
    }
    heading.focus({ preventScroll: true });
  }

  function show(i) {
    index = i;
    const galleryImg = items[index];
    const captionEl = galleryImg.closest(".memory").querySelector("p");
    const token = ++loadToken;

    setZoom(false);
    dialog.classList.remove("is-zoomable", "is-error");
    zoomBtn.setAttribute("aria-disabled", "true"); // until the picture has loaded
    dialog.classList.add("is-loading");
    img.alt = galleryImg.alt;
    caption.textContent = captionEl ? captionEl.textContent.trim() : "";
    counter.textContent = (index + 1) + " / " + items.length;
    status.textContent = "Image " + (index + 1) + " of " + items.length + ": " + galleryImg.alt;
    prevBtn.disabled = index === 0;
    nextBtn.disabled = index === items.length - 1;
    copyBtn.disabled = !slugByImage.has(galleryImg);
    resetCopyLabel();
    setHash(slugByImage.get(galleryImg) || "");
    keepFocusInside();

    img.onload = function () {
      if (token !== loadToken) return;
      dialog.classList.remove("is-loading");
      updateZoomable();
      preload(index - 1);
      preload(index + 1);
    };
    // A failed original: style.css swaps the picture for the message
    // (.lightbox__error). The status line announces it, so the message itself
    // isn't a live region. The neighbours may still load.
    img.onerror = function () {
      if (token !== loadToken) return;
      dialog.classList.remove("is-loading");
      dialog.classList.add("is-error");
      status.textContent = "Image " + (index + 1) + " could not be loaded.";
      updateZoomable();
      preload(index - 1);
      preload(index + 1);
    };
    img.src = fullSrc(galleryImg);
  }

  // Fetch the neighbours' originals while the viewer is open, so browsing is quick.
  function preload(i) {
    if (i < 0 || i >= items.length) return;
    const pre = new Image();
    pre.decoding = "async";
    pre.src = fullSrc(items[i]);
  }

  // The address bar follows the image on screen, and goes back to what it
  // held before (an era link, or nothing) when the viewer closes. replaceState
  // keeps browsing out of the back-button history and never scrolls the page.
  function setHash(slug) {
    history.replaceState(history.state, "", location.pathname + location.search + (slug ? "#" + slug : ""));
  }

  // The address's #link as a slug: decoded, in lowercase. A malformed link
  // names no image.
  function hashSlug() {
    try {
      return decodeURIComponent(location.hash.slice(1)).toLowerCase();
    } catch (e) {
      return "";
    }
  }

  // Open the image a shared link points at, expanding its section if needed.
  // Section links like #cataclysm don't match an image and scroll as usual.
  // An open viewer follows the address too (Back, Forward, or a link pasted
  // into the same tab): another image takes the place of the one on screen,
  // and an address that names no image closes the viewer.
  function openFromHash() {
    const target = imageBySlug.get(hashSlug());
    if (!target) {
      if (dialog.open) {
        leftByLink = true;
        dialog.close();
      }
      return;
    }
    if (dialog.open && target === items[index]) {
      keepFocusInside(); // following a link can take focus out of the viewer
      return;
    }
    const section = target.closest(".block");
    if (section) section.dispatchEvent(new CustomEvent("gallery:expand"));
    target.scrollIntoView({ block: "center", behavior: "instant" });
    if (dialog.open) {
      returnHash = ""; // the address was an image link, as in open()
      show(aim(target));
    } else {
      open(target);
    }
  }

  // Copy link: Clipboard API, then the older copy command, then a prompt.
  copyBtn.addEventListener("click", function () {
    const slug = slugByImage.get(items[index]);
    if (!slug) return;
    const url = PAGE_URL + "#" + slug;
    copyText(url).then(function () {
      copyLabel.textContent = "Link copied";
      status.textContent = "Link copied to clipboard.";
      clearTimeout(copyTimer);
      copyTimer = setTimeout(resetCopyLabel, 2000);
    }, function () {
      window.prompt("Copy this link:", url);
    });
  });

  function resetCopyLabel() {
    clearTimeout(copyTimer);
    copyLabel.textContent = "Copy link";
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).catch(function () {
        return legacyCopy(text);
      });
    }
    return legacyCopy(text);
  }

  function legacyCopy(text) {
    return new Promise(function (resolve, reject) {
      // Inside the dialog, because a modal dialog makes the rest of the page inert.
      const field = document.createElement("textarea");
      field.className = "lightbox__copy-field";
      field.value = text;
      field.setAttribute("readonly", "");
      dialog.appendChild(field);
      field.select();
      let copied = false;
      try {
        copied = document.execCommand("copy");
      } catch (e) {
        copied = false;
      }
      field.remove();
      copyBtn.focus();
      if (copied) resolve();
      else reject();
    });
  }

  function go(step) {
    const i = index + step;
    if (i >= 0 && i < items.length) show(i);
  }

  // If the focused button was just disabled (end of a section), move focus to
  // a button that still works instead of losing it.
  function keepFocusInside() {
    const active = document.activeElement;
    if (active && dialog.contains(active) && !active.disabled) return;
    if (!prevBtn.disabled) prevBtn.focus();
    else if (!nextBtn.disabled) nextBtn.focus();
    else closeBtn.focus();
  }

  prevBtn.addEventListener("click", function () {
    go(-1);
  });
  nextBtn.addEventListener("click", function () {
    go(1);
  });
  closeBtn.addEventListener("click", function () {
    dialog.close();
  });

  // Arrow keys browse, or pan the picture while it's zoomed (Shift for bigger
  // steps); +, = and - zoom in and out and Z toggles; Tab cycles through the
  // viewer's buttons only. Listening on the document keeps this working even
  // if focus has slipped out of the dialog (a page that loads with an image
  // link can lose it). A key with Alt, Ctrl or Cmd held is the browser's
  // (Alt+Left is Back, Ctrl with + or - is its own zoom), so it's left alone.
  const PAN_STEP = 80; // pixels per arrow press
  const PAN_KEYS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
  document.addEventListener("keydown", function (e) {
    if (!dialog.open) return;
    // A held Enter repeats. The press that opened the viewer would go on to
    // press Close, which has the focus by then, so repeats do nothing here.
    if (e.key === "Enter" && e.repeat) {
      e.preventDefault();
      return;
    }
    // Esc zooms out first (the "cancel" listener below) and closes on a second
    // press. A held Esc repeats, so repeats do nothing: one press, one step.
    if (e.key === "Escape" && e.repeat) {
      e.preventDefault();
      return;
    }
    const plain = !(e.altKey || e.ctrlKey || e.metaKey);
    const key = e.key.toLowerCase();
    if (plain && (key === "+" || key === "=" || key === "-" || key === "z")) {
      e.preventDefault();
      // A held key repeats too: without this a held Z would flicker.
      if (!e.repeat) userZoom(key === "z" ? !zoomed : key !== "-");
    } else if (plain && zoomed && PAN_KEYS[e.key]) {
      const step = e.shiftKey ? PAN_STEP * 5 : PAN_STEP;
      e.preventDefault();
      stage.scrollLeft += PAN_KEYS[e.key][0] * step;
      stage.scrollTop += PAN_KEYS[e.key][1] * step;
    } else if (e.key === "ArrowLeft" && plain) {
      e.preventDefault();
      go(-1);
    } else if (e.key === "ArrowRight" && plain) {
      e.preventDefault();
      go(1);
    } else if (e.key === "Tab") {
      // In the order they appear; the stage only while it's zoomed (setZoom).
      const focusable = [closeBtn, zoomBtn, stage, prevBtn, copyBtn, nextBtn].filter(function (b) {
        return b === stage ? zoomed : !b.disabled;
      });
      const pos = focusable.indexOf(document.activeElement);
      const next = e.shiftKey
        ? (pos <= 0 ? focusable.length - 1 : pos - 1)
        : (pos === -1 || pos === focusable.length - 1 ? 0 : pos + 1);
      e.preventDefault();
      focusable[next].focus();
    }
  });

  // Clicking empty space around the image closes the viewer. Both press and
  // release must land on empty space, so a drag that ends there doesn't close it.
  function isBackdrop(el) {
    return el === dialog || el === stage || el === bar || el === controls;
  }
  let pressedBackdrop = false;
  dialog.addEventListener("pointerdown", function (e) {
    pressedBackdrop = isBackdrop(e.target);
  });
  dialog.addEventListener("click", function (e) {
    if (pressedBackdrop && isBackdrop(e.target)) dialog.close();
  });

  // Zoom: toggle between fit-to-screen and 100% size, keeping the point that
  // was clicked under the pointer. Without a point (the Zoom button, the keys)
  // it zooms to the picture's centre.
  function setZoom(on, clientX, clientY) {
    if (on === zoomed) return;
    let fx = 0.5;
    let fy = 0.5;
    if (on && clientX !== undefined) {
      const r = img.getBoundingClientRect();
      fx = (clientX - r.left) / r.width;
      fy = (clientY - r.top) / r.height;
    }
    zoomed = on;
    dialog.classList.toggle("is-zoomed", on);
    zoomBtn.setAttribute("aria-pressed", on ? "true" : "false");
    // A zoomed picture scrolls inside the stage, and a region that scrolls has
    // to be reachable by keyboard: the stage is a named Tab stop while zoomed.
    if (on) {
      stage.tabIndex = 0;
      stage.setAttribute("role", "group");
      stage.setAttribute("aria-label", "Zoomed picture");
    } else {
      if (document.activeElement === stage) zoomBtn.focus();
      stage.removeAttribute("tabindex");
      stage.removeAttribute("role");
      stage.removeAttribute("aria-label");
    }
    if (on) {
      const s = stage.getBoundingClientRect();
      const px = clientX === undefined ? s.width / 2 : clientX - s.left;
      const py = clientY === undefined ? s.height / 2 : clientY - s.top;
      stage.scrollLeft = img.offsetLeft + fx * img.offsetWidth - px;
      stage.scrollTop = img.offsetTop + fy * img.offsetHeight - py;
    } else {
      stage.scrollLeft = 0;
      stage.scrollTop = 0;
      updateZoomable();
    }
  }

  // A zoom the visitor asked for (the picture, the Zoom button, a key), as
  // opposed to the reset when the picture changes or the viewer closes: it's
  // refused for a picture with nothing to zoom, and the status line says once
  // what happened.
  function userZoom(on, clientX, clientY) {
    if (on === zoomed || !dialog.classList.contains("is-zoomable")) return;
    setZoom(on, clientX, clientY);
    status.textContent = on ? "Zoomed in" : "Zoomed out";
  }

  // Only offer zoom when the original is bigger than it appears on screen (a
  // failed original has no size, so it never is). The Zoom button is marked
  // aria-disabled, not disabled, when there's nothing to zoom: that changes
  // from picture to picture, and a disabled button would drop the focus.
  function updateZoomable() {
    const bigger = img.naturalWidth > img.clientWidth + 1 || img.naturalHeight > img.clientHeight + 1;
    const zoomable = dialog.classList.toggle("is-zoomable", zoomed || bigger);
    zoomBtn.setAttribute("aria-disabled", zoomable ? "false" : "true");
  }
  zoomBtn.addEventListener("click", function () {
    userZoom(!zoomed);
  });
  // Esc, and a phone's Back gesture: zoom out first, close the next time.
  dialog.addEventListener("cancel", function (e) {
    if (!zoomed) return;
    e.preventDefault();
    userZoom(false);
  });
  window.addEventListener("resize", function () {
    if (dialog.open && !zoomed) updateZoomable();
  });

  // Mouse: click toggles zoom. Touch: double-tap toggles zoom. (The Zoom
  // button and the keys do the same for everyone else.)
  // Dragging pans a zoomed image with either. Touch panning is done here rather
  // than by native scrolling so a drag past the edge can't trigger the
  // browser's swipe-back navigation; a second finger hands over to pinch-zoom.
  let pointerType = "mouse";
  let drag = null;
  let dragged = false;
  let lastTap = { time: 0, x: 0, y: 0 };

  img.addEventListener("pointerdown", function (e) {
    pointerType = e.pointerType;
    dragged = false;
    if (drag) {
      endDrag(); // second finger: pinch, not pan
      return;
    }
    if (!zoomed || (e.pointerType === "mouse" && e.button !== 0)) return;
    e.preventDefault();
    drag = { x: e.clientX, y: e.clientY, left: stage.scrollLeft, top: stage.scrollTop };
    img.setPointerCapture(e.pointerId);
    dialog.classList.add("is-dragging");
  });
  img.addEventListener("pointermove", function (e) {
    if (!drag) return;
    const dx = e.clientX - drag.x;
    const dy = e.clientY - drag.y;
    if (Math.abs(dx) + Math.abs(dy) > 4) dragged = true;
    stage.scrollLeft = drag.left - dx;
    stage.scrollTop = drag.top - dy;
  });
  function endDrag() {
    drag = null;
    dialog.classList.remove("is-dragging");
  }
  img.addEventListener("pointercancel", endDrag);

  // Taps are read from pointerup: Chrome can swallow the click of a tap that
  // comes right after a drag, which would make double-tap unreliable.
  img.addEventListener("pointerup", function (e) {
    endDrag();
    if (e.pointerType !== "touch" || dragged || !dialog.classList.contains("is-zoomable")) return;
    const now = Date.now();
    const isDoubleTap = now - lastTap.time < 350 &&
      Math.abs(e.clientX - lastTap.x) < 40 && Math.abs(e.clientY - lastTap.y) < 40;
    lastTap = isDoubleTap ? { time: 0, x: 0, y: 0 } : { time: now, x: e.clientX, y: e.clientY };
    if (isDoubleTap) userZoom(!zoomed, e.clientX, e.clientY);
  });

  img.addEventListener("click", function (e) {
    if (pointerType === "touch") return; // handled on pointerup
    if (dragged) {
      dragged = false;
      return;
    }
    userZoom(!zoomed, e.clientX, e.clientY);
  });

  // Swipe left/right to browse. Ignored while zoomed, during a pinch, or when
  // the page itself is pinch-zoomed, so panning and pinch-to-zoom still work.
  // The CSS gives the browser only vertical panning and pinch-zoom here, so a
  // sideways swipe can't also trigger the browser's swipe-back navigation;
  // "is-pinched" hands sideways panning back while the page is pinch-zoomed.
  if (window.visualViewport) {
    window.visualViewport.addEventListener("resize", function () {
      dialog.classList.toggle("is-pinched", window.visualViewport.scale > 1.01);
    });
  }
  let swipe = null;
  stage.addEventListener("touchstart", function (e) {
    const pinchZoomed = window.visualViewport && window.visualViewport.scale > 1.01;
    swipe = e.touches.length === 1 && !zoomed && !pinchZoomed
      ? { x: e.touches[0].clientX, y: e.touches[0].clientY }
      : null;
  }, { passive: true });
  stage.addEventListener("touchmove", function (e) {
    if (e.touches.length > 1) swipe = null;
  }, { passive: true });
  stage.addEventListener("touchend", function (e) {
    if (!swipe) return;
    const t = e.changedTouches[0];
    const dx = t.clientX - swipe.x;
    const dy = t.clientY - swipe.y;
    swipe = null;
    if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5) go(dx < 0 ? 1 : -1);
  }, { passive: true });

  openFromHash();
  window.addEventListener("hashchange", openFromHash);
  // Arriving with an image link, the browser's own jump to that id can pull
  // focus out of the open viewer while the page finishes loading.
  window.addEventListener("load", function () {
    if (dialog.open && !dialog.contains(document.activeElement)) closeBtn.focus();
  });
})();
