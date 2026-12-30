// The page works without this. It only opens the closed section a link points into,
// so that following a number lands on its list of records.
(function () {
  function reveal() {
    var id;
    try {
      id = decodeURIComponent(location.hash.slice(1));
    } catch (e) {
      return;
    }
    var target = id && document.getElementById(id);
    if (!target) return;
    for (var node = target; node; node = node.parentElement) {
      // Never a block of hidden text: only the reader opens those.
      if (node.tagName === "DETAILS" && !node.classList.contains("hidden-text")) node.open = true;
    }
    target.scrollIntoView();
  }
  window.addEventListener("hashchange", reveal);
  reveal();
})();
