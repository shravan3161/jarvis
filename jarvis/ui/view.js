// The calm view has the reactor, the conversation and what one looks at every day. The full view has every panel. Python
// keeps which one it is, and the style sheet calm.css does the rest.

function isCalm() {
  return root.dataset.view === "calm";
}

function chooseView(calm) {
  showView(calm);
  ask("desk", "calm", calm);
}

function showView(calm) {
  // A small list that is open belongs to a button that may be gone now.
  if (calm !== isCalm()) {
    if (pop) closePop();
    root.dataset.view = calm ? "calm" : "full";
    place3d();
    // The gauges, the news and the reactor work out their sizes as after a change of the window.
    dispatchEvent(new Event("resize"));
  }
  nameView();
}

function nameView() {
  const button = get("view");
  const words = isCalm() ? "Show all panels" : "Calm view";
  button.querySelector("span").textContent = words;
  button.setAttribute("aria-label", words);
  button.title = isCalm() ? "Show every panel: news, network, drives, links and more" : "Only the conversation and what matters every day";
}
