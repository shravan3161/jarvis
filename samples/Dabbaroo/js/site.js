"use strict";

/* ==== part shared ==== */
shared(() => {
const MOST = 20;
const emptyCart = () => ({ restaurant: "", items: {}, code: "" });
const viewCart = { label: "View cart", action: () => openPanel("cart") };

app.cart = store("cart", emptyCart());
app.address = store("address", { name: "", phone: "", line: "", area: "Indiranagar", note: "" });
app.user = store("user", { name: "" });
app.favourites = store("favourites", []);
app.orders = store("orders", []);

app.restaurant = id => DATA.restaurants.find(r => r.id === id);
app.dish = id => DATA.dishes.find(d => d.id === id);
app.menu = id => DATA.dishes.filter(d => d.restaurant === id);
app.cuisineNames = restaurant => restaurant.cuisines
  .map(id => DATA.cuisines.find(c => c.id === id)?.name)
  .filter(Boolean)
  .join(", ");

const quantity = id => app.cart.value.items[id] || 0;

app.setQty = (id, qty) => {
  const dish = app.dish(id);
  if (!dish) return;
  if (qty > MOST) toast(`One order holds up to ${MOST} of the same dish`);
  const amount = Math.max(0, Math.min(MOST, qty));
  app.cart.set(old => {
    const same = old.restaurant === dish.restaurant;
    if (!same && !amount) return old;
    const items = same ? { ...old.items } : {};
    if (amount) items[id] = amount;
    else delete items[id];
    return Object.keys(items).length
      ? { restaurant: dish.restaurant, items, code: old.code }
      : emptyCart();
  });
};

app.add = id => {
  const dish = app.dish(id);
  if (!dish) return;
  const before = app.cart.value;
  const other = before.restaurant && before.restaurant !== dish.restaurant;
  const full = quantity(id) >= MOST;
  app.setQty(id, quantity(id) + 1);
  if (full) return;
  if (other) {
    toast(`Started a new tiffin from ${app.restaurant(dish.restaurant).name}`, {
      label: "Undo",
      action: () => app.cart.set(before)
    });
  } else toast("Added to your tiffin", viewCart);
};

app.totals = () => {
  const { restaurant, items, code } = app.cart.value;
  const lines = Object.entries(items)
    .map(([id, qty]) => ({ dish: app.dish(id), qty }))
    .filter(line => line.dish)
    .map(line => ({ ...line, sum: line.dish.price * line.qty }));
  if (!lines.length) return { count: 0, subtotal: 0, discount: 0, fee: 0, tax: 0, total: 0, code: "", lines };
  const count = lines.reduce((sum, line) => sum + line.qty, 0);
  const subtotal = lines.reduce((sum, line) => sum + line.sum, 0);
  const offer = DATA.offers.find(o => o.code === code && subtotal >= o.min);
  let discount = 0;
  if (offer?.type === "percent") discount = Math.min(offer.max, Math.round(subtotal * offer.value / 100));
  if (offer?.type === "flat") discount = Math.min(offer.value, subtotal);
  const fee = offer?.type === "delivery" ? 0 : app.restaurant(restaurant)?.fee || 0;
  const tax = Math.round((subtotal - discount) * 0.05);
  return { count, subtotal, discount, fee, tax, total: subtotal - discount + fee + tax, code, lines };
};

app.applyCode = text => {
  const code = String(text || "").trim().toUpperCase();
  if (!code) {
    app.cart.set(old => ({ ...old, code: "" }));
    return { ok: true, message: "Code removed" };
  }
  const offer = DATA.offers.find(o => o.code === code);
  if (!offer) return { ok: false, message: `We don't know the code ${code}. Check the spelling and try again.` };
  const { subtotal } = app.totals();
  if (!subtotal) return { ok: false, message: "Add a dish first, then use your code." };
  if (subtotal < offer.min) return { ok: false, message: `Add dishes for ${money(offer.min - subtotal)} more to use ${code}.` };
  app.cart.set(old => ({ ...old, code }));
  return {
    ok: true,
    message: offer.type === "delivery"
      ? `${code} applied, delivery is free`
      : `${code} applied, you save ${money(app.totals().discount)}`
  };
};

app.placeOrder = ({ address, pay, slot }) => {
  const { lines, subtotal, discount, fee, tax, total } = app.totals();
  if (!lines.length) return;
  let id;
  do id = `D${1000 + Math.floor(Math.random() * 9000)}`;
  while (app.orders.value.some(o => o.id === id));
  const saved = { ...app.address.value, ...address };
  const order = {
    id,
    restaurant: app.cart.value.restaurant,
    lines: lines.map(({ dish, qty }) => ({ id: dish.id, name: dish.name, qty, price: dish.price })),
    subtotal, discount, fee, tax, total,
    address: saved, pay, slot,
    placed: Date.now(),
    cancelled: false
  };
  app.address.set(saved);
  app.orders.set(old => [order, ...old]);
  app.cart.set(emptyCart());
  return order;
};

app.reorder = id => {
  const order = app.orders.value.find(o => o.id === id);
  const lines = order?.lines.filter(line => app.dish(line.id)) || [];
  if (!lines.length) return;
  const before = app.cart.value;
  app.cart.set({
    restaurant: order.restaurant,
    items: Object.fromEntries(lines.map(line => [line.id, line.qty])),
    code: ""
  });
  openPanel("cart");
  if (before.restaurant) {
    toast("Your earlier tiffin was replaced", { label: "Undo", action: () => app.cart.set(before) });
  }
};

app.cancelOrder = id => app.orders.set(old => old.map(o => o.id === id ? { ...o, cancelled: true } : o));

app.orderState = order => {
  if (order.cancelled) return { step: 0, label: "Cancelled", minutesLeft: 0, done: false, cancelled: true };
  const seconds = Math.max(0, (Date.now() - order.placed) / 1000);
  const step = [15, 45, 90].filter(limit => seconds >= limit).length;
  const minutes = app.restaurant(order.restaurant)?.minutes || 30;
  return {
    step,
    label: ["Order received", "In the kitchen", "On the way", "Delivered"][step],
    minutesLeft: Math.max(0, Math.ceil(minutes * (1 - seconds / 90))),
    done: step === 3,
    cancelled: false
  };
};

const rating = value => html`<span class="app-rating"><span class="sr-only">Rated </span>${value.toFixed(1)}${icon("star")}</span>`;

app.vegMark = veg => html`<span class="app-veg ${veg ? "app-veg-yes" : ""}"><span class="sr-only">${veg ? "Veg" : "Non-veg"}</span></span>`;

const adderInside = id => {
  const qty = quantity(id);
  const name = app.dish(id)?.name || "dish";
  return qty
    ? html`<div class="stepper" role="group" aria-label="Quantity of ${name}"><button type="button" data-minus="${id}" aria-label="One ${name} less">${icon("minus")}</button><output>${qty}</output><button type="button" data-plus="${id}" aria-label="One ${name} more">${icon("plus")}</button></div>`
    : html`<button type="button" class="btn" data-add="${id}" aria-label="Add ${name}">Add ${icon("plus")}</button>`;
};

app.adder = id => html`<div class="app-adder" data-adder="${id}">${adderInside(id)}</div>`;

app.card = r => html`
  <article class="card link app-card" data-key="${r.id}">
    <div class="app-card-photo">
      <div class="photo" style="--ratio:4/3"><img src="images/${r.image}.jpg" alt="${app.cuisineNames(r)} food from ${r.name}" loading="lazy"></div>
      ${r.offer ? html`<span class="badge brand app-card-offer">${icon("ticket-percent")} ${r.offer}</span>` : ""}
      <button type="button" class="icon-btn app-card-fav" data-fav="${r.id}" aria-pressed="${app.favourites.value.includes(r.id) ? "true" : "false"}" aria-label="Save ${r.name}">${icon("heart")}</button>
    </div>
    <div class="app-card-body">
      <div class="app-card-top">
        <h3 class="app-card-name"><a href="${linkTo(`/restaurant/${r.id}`)}">${r.name}</a></h3>
        ${rating(r.rating)}
      </div>
      <p class="app-card-cuisines">${app.cuisineNames(r)}</p>
      <ul class="app-card-facts">
        <li>${icon("clock")}${r.minutes} min</li>
        <li>${money(r.forTwo)} for two</li>
        ${r.fee ? "" : html`<li class="app-card-green">${icon("bike")}Free delivery</li>`}
        ${r.veg ? html`<li class="app-card-green">${icon("leaf")}Pure veg</li>` : ""}
      </ul>
    </div>
  </article>`;

app.dishRow = (dish, showRestaurant) => {
  const r = showRestaurant && app.restaurant(dish.restaurant);
  return html`
    <article class="app-dish" data-key="${dish.id}">
      <div class="app-dish-info">
        <div class="app-dish-marks">
          ${app.vegMark(dish.veg)}
          ${dish.popular ? html`<span class="badge brand">Popular</span>` : ""}
          ${dish.spicy > 1 ? html`<span class="app-dish-spicy">${icon("flame")}${dish.spicy > 2 ? "Very spicy" : "Spicy"}</span>` : ""}
        </div>
        <h3 class="app-dish-name">${dish.name}</h3>
        <p class="app-dish-price">${money(dish.price)} ${rating(dish.rating)}</p>
        <p class="app-dish-text">${dish.text}</p>
        ${r ? html`<a class="app-dish-from" href="${linkTo(`/restaurant/${r.id}`)}">${r.name} <span>${r.minutes} min</span></a>` : ""}
      </div>
      <div class="app-dish-side">
        ${dish.image ? html`<div class="photo" style="--ratio:1/1"><img src="images/${dish.image}.jpg" alt="${dish.name}" loading="lazy"></div>` : ""}
        ${app.adder(dish.id)}
      </div>
    </article>`;
};

app.cart.on(() => $$("[data-adder]", document).forEach(box => fill(box, adderInside(box.dataset.adder))));

const change = (element, action) => {
  const box = element.closest("[data-adder]");
  action();
  if (box && !box.contains(document.activeElement)) $("[data-plus], [data-add]", box)?.focus({ preventScroll: true });
};

on(document, "click", "[data-add]", (event, el) => change(el, () => app.add(el.dataset.add)));
on(document, "click", "[data-plus]", (event, el) => change(el, () => app.setQty(el.dataset.plus, quantity(el.dataset.plus) + 1)));
on(document, "click", "[data-minus]", (event, el) => change(el, () => app.setQty(el.dataset.minus, quantity(el.dataset.minus) - 1)));

const showFavourites = () => $$("[data-fav]", document).forEach(el => {
  const pressed = String(app.favourites.value.includes(el.dataset.fav));
  if (el.getAttribute("aria-pressed") !== pressed) el.setAttribute("aria-pressed", pressed);
});

app.favourites.on(showFavourites);
new MutationObserver(showFavourites).observe(document.body, {
  childList: true, subtree: true, attributes: true, attributeFilter: ["data-fav"]
});

on(document, "click", "[data-fav]", (event, el) => {
  event.preventDefault();
  const id = el.dataset.fav;
  const name = app.restaurant(id)?.name;
  if (!name) return;
  const before = app.favourites.value;
  if (before.includes(id)) {
    app.favourites.set(before.filter(x => x !== id));
    toast(`${name} removed from your saved restaurants`, { label: "Undo", action: () => app.favourites.set(before) });
  } else {
    app.favourites.set([id, ...before]);
    toast(`${name} saved`, { label: "View saved", action: () => go("/orders") });
  }
});
});

/* ==== part header ==== */
part("header", (root) => {
const cart = $(".header-cart", root);
const count = $(".header-count", root);
let before = null;

app.cart.on(() => {
  const n = app.totals().count;
  count.hidden = !n;
  fill(count, html`${n}`);
  cart.setAttribute("aria-label", n ? `Cart, ${n} ${n === 1 ? "item" : "items"}` : "Cart, empty");
  if (before !== null && n > before && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
    count.animate([{ transform: "scale(1)" }, { transform: "scale(1.4)" }, { transform: "scale(1)" }], { duration: 280, easing: "ease-out" });
  }
  before = n;
});

app.user.on(() => {
  const first = (app.user.value.name || "").trim().split(/\s+/)[0];
  $$(".header-name", root).forEach(el => fill(el, html`${first || "Sign in"}`));
  $$('[data-open="account"]', root).forEach(el => {
    if (first) el.setAttribute("aria-label", `${first}, your account`);
    else el.removeAttribute("aria-label");
  });
});

app.address.on(() => fill($(".header-area", root), html`${app.address.value.area || "Add address"}`));

["home", "restaurants", "dishes", "restaurant", "checkout", "track", "orders"].forEach(page =>
  onPage(page, () => $$("[data-for]", root).forEach(link => {
    if (link.dataset.for.split(" ").includes(page)) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }))
);

on(root, "click", ".header-tiers a, .header-sign", () => closePanel("menu"));
});

/* ==== part cart ==== */
part("cart", (root) => {
const part = name => $(".cart-" + name, root);
const form = part("form");
const foot = $(".panel-foot", root);
let note = null;

const showMessage = () => {
  const code = app.cart.value.code;
  const offer = code && DATA.offers.find(o => o.code === code);
  const missing = offer ? offer.min - app.totals().subtotal : 0;
  const shown = missing > 0
    ? { ok: false, message: `Add dishes for ${money(missing)} more to use ${code}.` }
    : note || (offer ? { ok: true, message: offer.text } : { message: "" });
  const line = part("message");
  line.textContent = shown.message;
  line.classList.toggle("is-good", shown.ok === true);
  line.classList.toggle("is-bad", shown.ok === false);
};

const draw = () => {
  const t = app.totals();
  const full = t.count > 0;
  const restaurant = app.restaurant(app.cart.value.restaurant);
  const code = app.cart.value.code;

  part("empty").hidden = full;
  part("full").hidden = foot.hidden = !full;
  part("count").textContent = full ? `${t.count} ${t.count === 1 ? "item" : "items"}` : "";
  if (!full) {
    fill(part("tiers"), html``);
    form.reset();
    return;
  }

  fill(part("lid"), restaurant ? html`<a class="cart-from" href="${linkTo("/restaurant/" + restaurant.id)}">
    <span><b>${restaurant.name}</b><small>${restaurant.minutes} min · ${restaurant.area}</small></span>${icon("chevron-right")}</a>` : html``);

  fill(part("tiers"), html`${t.lines.map(({ dish, qty, sum }) => html`<li class="cart-tier" data-key="${dish.id}">
    ${app.vegMark(dish.veg)}
    <span class="cart-name">${dish.name}</span>
    <span class="cart-sum">${money(sum)}</span>
    <span class="cart-each">${money(dish.price)} each</span>
    <div class="stepper">
      <button type="button" data-minus="${dish.id}" aria-label="${qty === 1 ? "Remove" : "One less"} ${dish.name}">${icon(qty === 1 ? "trash-2" : "minus")}</button>
      <output>${qty}</output>
      <button type="button" data-plus="${dish.id}" aria-label="One more ${dish.name}">${icon("plus")}</button>
    </div>
  </li>`)}`);

  form.hidden = !!code;
  part("applied").hidden = !code;
  fill(part("applied"), code ? html`<span class="cart-ticket">${icon("tag")}${code}</span>
    <button class="btn quiet small" type="button" data-cart-remove aria-label="Remove offer code ${code}">Remove</button>` : html``);
  showMessage();

  fill($(".cart-bill dl", root), html`
    <div><dt>Item total</dt><dd>${money(t.subtotal)}</dd></div>
    <div><dt>Discount</dt><dd class="${t.discount ? "cart-less" : ""}">${t.discount ? "−" : ""}${money(t.discount)}</dd></div>
    <div><dt>Delivery fee</dt><dd class="${t.fee ? "" : "cart-less"}">${t.fee ? money(t.fee) : "Free"}</dd></div>
    <div><dt>Taxes</dt><dd>${money(t.tax)}</dd></div>
    <div class="cart-pay"><dt>To pay</dt><dd>${money(t.total)}</dd></div>`);

  fill(part("go"), html`<span>Go to checkout</span><span>${money(t.total)}${icon("arrow-right")}</span>`);
};

const apply = code => {
  const result = app.applyCode(code);
  note = result;
  if (result.ok) form.reset();
  draw();
  if (result.ok) $("[data-cart-remove]", root)?.focus();
};

const leave = path => {
  closePanel("cart");
  go(path);
};

fill(part("codes"), html`${DATA.offers.map(o => html`<button class="btn soft small" type="button" data-cart-code="${o.code}" aria-label="Apply ${o.code}: ${o.title}">${o.code}</button>`)}`);

onSubmit(form, values => apply(values.code.trim()));
on(root, "click", "[data-cart-code]", (event, button) => apply(button.dataset.cartCode));
on(root, "click", "[data-cart-remove]", () => {
  app.applyCode("");
  note = null;
  draw();
  $("#cart-code", root).focus();
});
on(root, "click", ".cart-from", () => closePanel("cart"));
on(root, "click", ".cart-browse", () => leave("/restaurants"));
on(root, "click", ".cart-go", () => leave("/checkout"));

app.cart.on(() => {
  note = null;
  draw();
});
});

/* ==== part dialogs ==== */
part("dialogs", (root) => {
const placeForm = $(".dialogs-place", root);
const signForm = $(".dialogs-signin", root);
const userView = $(".dialogs-user", root);

const fillPlace = () => {
  const { area, line } = app.address.value;
  const select = placeForm.elements.area;
  select.value = area;
  if (select.selectedIndex < 0) select.selectedIndex = 0;
  placeForm.elements.line.value = line || "";
};

app.address.on(address => {
  fillPlace();
  fill($(".dialogs-where", root), html`Delivering to ${[address.line, address.area].filter(Boolean).join(", ")}`);
});
$("#place", root).addEventListener("close", fillPlace);

onSubmit(placeForm, values => {
  app.address.set(old => ({ ...old, area: values.area, line: values.line.trim() }));
  closePanel("place");
  toast(`Address saved. Delivering to ${values.area}`);
});

app.user.on(({ name }) => {
  signForm.hidden = !!name;
  userView.hidden = !name;
  signForm.elements.name.value = name || "";
  fill($("#dialogs-account-title", root), html`${name ? "Your account" : "Sign in"}`);
  fill($(".dialogs-hello", root), html`Hello, ${name}`);
});
$("#account", root).addEventListener("close", () => {
  signForm.elements.name.value = app.user.value.name || "";
});

app.orders.on(orders => {
  const n = orders.length;
  fill($(".dialogs-count", root), html`${n ? `${formatNumber(n)} ${n === 1 ? "order" : "orders"}` : "None yet"}`);
});

onSubmit(signForm, values => {
  const name = values.name.trim();
  app.user.set({ name });
  closePanel("account");
  toast(`Hello, ${name}`);
});

on(root, "click", ".dialogs-link", () => closePanel("account"));
on(root, "click", ".dialogs-out", () => {
  const before = app.user.value;
  app.user.set({ name: "" });
  signForm.elements.name.focus();
  toast("You are signed out", { label: "Undo", action: () => app.user.set(before) });
});
});

/* ==== part hero ==== */
part("hero", (root) => {
const form = $(".hero-search", root);
const input = $(".hero-input", root);
const list = $(".hero-list", root);
let found = [];
let active = -1;

const search = (items, more) => {
  const q = input.value.trim();
  return items
    .filter(item => matches(q, item.name, more(item)))
    .sort((a, b) => Number(matches(q, b.name)) - Number(matches(q, a.name)));
};

const marked = name => {
  const q = input.value.trim();
  const at = name.toLowerCase().indexOf(q.toLowerCase());
  return at < 0 ? name : html`<span>${name.slice(0, at)}<mark>${name.slice(at, at + q.length)}</mark>${name.slice(at + q.length)}</span>`;
};

const option = (item, i) => html`
  <a class="hero-option" id="hero-option-${i}" data-key="${item.key}" role="option" tabindex="-1" aria-selected="${i === active ? "true" : "false"}" href="${linkTo(item.path)}">
    <span class="hero-thumb">${item.image ? html`<img src="images/${item.image}.jpg" alt="">` : icon(item.dish ? "utensils" : "store")}</span>
    <span class="hero-words">
      <span class="hero-name">${item.dish ? app.vegMark(item.dish.veg) : ""}${marked(item.name)}</span>
      <span class="hero-sub">${item.sub}</span>
    </span>
    <span class="hero-fact">${item.fact}</span>
  </a>`;

const close = () => {
  active = -1;
  list.hidden = true;
  input.setAttribute("aria-expanded", "false");
  input.removeAttribute("aria-activedescendant");
};

const draw = () => {
  fill(list, found.length
    ? html`<div id="hero-options" role="listbox" aria-label="Suggestions">${found.map(option)}</div>`
    : html`<p class="hero-none" role="status">No kitchen or dish matches “${input.value.trim()}”. Try biryani, dosa or pizza.</p>`);
  list.hidden = false;
  input.setAttribute("aria-expanded", String(found.length > 0));
  if (active < 0) input.removeAttribute("aria-activedescendant");
  else input.setAttribute("aria-activedescendant", `hero-option-${active}`);
};

const suggest = () => {
  active = -1;
  if (!input.value.trim()) return close();
  const dishes = search(DATA.dishes, dish => dish.text);
  const places = search(DATA.restaurants, place => app.cuisineNames(place))
    .slice(0, Math.max(2, 6 - dishes.length));
  found = [
    ...places.map(place => ({
      key: place.id,
      name: place.name,
      image: place.image,
      path: `/restaurant/${place.id}`,
      sub: app.cuisineNames(place),
      fact: `${place.minutes} min`
    })),
    ...dishes.map(dish => ({
      key: dish.id,
      dish,
      name: dish.name,
      image: dish.image,
      path: `/restaurant/${dish.restaurant}`,
      sub: `Dish at ${app.restaurant(dish.restaurant)?.name ?? ""}`,
      fact: money(dish.price)
    }))
  ].slice(0, 6);
  draw();
};

on(root, "input", ".hero-input", suggest);
on(root, "click", ".hero-input", () => { if (list.hidden) suggest(); });
on(root, "click", ".hero-option", close);
list.addEventListener("mousedown", event => event.preventDefault());
form.addEventListener("focusout", event => {
  if (!form.contains(event.relatedTarget)) close();
});

input.addEventListener("keydown", event => {
  if (event.isComposing) return;
  if (event.key === "Escape" && !list.hidden) {
    event.preventDefault();
    close();
  } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    if (!input.value.trim()) return;
    event.preventDefault();
    if (list.hidden) suggest();
    if (!found.length) return;
    const last = found.length - 1;
    active = event.key === "ArrowDown"
      ? (active >= last ? 0 : active + 1)
      : (active <= 0 ? last : active - 1);
    draw();
    $(`#hero-option-${active}`, list)?.scrollIntoView({ block: "nearest" });
  } else if (event.key === "Enter" && !list.hidden && found[active]) {
    event.preventDefault();
    const { path } = found[active];
    close();
    go(path);
  }
});

onSubmit(form, values => {
  close();
  input.blur();
  go("/dishes", { q: (values.q || "").trim() });
});

onPage("home", () => {
  const hour = new Date().getHours();
  const meal = hour < 11 ? "breakfast" : hour < 16 ? "lunch" : "dinner";
  fill($(".hero-title", root), html`What's for ${meal}?`);
  close();
});
});

/* ==== part cravings ==== */
part("cravings", (root) => {
fill($(".cravings-rail", root), html`${DATA.cuisines.map(c => html`
  <a class="cravings-tier" data-key="${c.id}" href="${linkTo("/restaurants", { cuisine: c.id })}">
    <span class="cravings-shape"><img src="images/${c.image}.jpg" alt="" width="150" height="212" loading="lazy"></span>
    <span class="cravings-name">${c.name}</span>
  </a>`)}`);
});

/* ==== part offers ==== */
part("offers", (root) => {
const panel = $(".offers-panel", root);

app.cart.on(cart => fill(panel, html`${DATA.offers.map(offer => {
  const used = cart.code === offer.code;
  return html`<li class="offers-tier" data-key="${offer.code}">
    <h3 class="offers-name">${offer.title}</h3>
    <p class="offers-text">${offer.text}</p>
    <div class="offers-action">
      <span class="offers-code"><span class="sr-only">Code </span>${offer.code}</span>
      <button type="button" class="${used ? "btn offers-use is-used" : "btn offers-use"}" data-code="${offer.code}" aria-label="${used ? `${offer.code} is in use, view cart` : `Use code ${offer.code}`}">${used ? html`${icon("check")} In use` : "Use code"}</button>
    </div>
  </li>`;
})}`));

on(root, "click", ".offers-use", (event, button) => {
  const code = button.dataset.code;
  if (app.cart.value.code === code) return openPanel("cart");
  if (app.totals().count) {
    const { message } = app.applyCode(code);
    return toast(message, { label: "View cart", action: () => openPanel("cart") });
  }
  navigator.clipboard?.writeText(code).catch(() => {});
  toast(`Add dishes first, then enter ${code} in your cart`, { label: "Find dishes", action: () => go("/dishes") });
});
});

/* ==== part popular ==== */
part("popular", (root) => {
const best = [...DATA.restaurants]
  .sort((a, b) => b.rating - a.rating || b.ratings - a.ratings)
  .slice(0, 8);

fill($(".popular-grid", root), html`${best.map((r, i) => html`
  <li class="popular-item ${i ? "" : "popular-lead"}" data-key="${r.id}">${app.card(r)}</li>`)}`);
});

/* ==== part quick ==== */
part("quick", (root) => {
const fastest = [...DATA.restaurants].sort((a, b) => a.minutes - b.minutes || b.rating - a.rating).slice(0, 6);
fill($(".quick-list", root), html`${fastest.map(r => html`<li data-key="${r.id}">
  <a class="quick-row" href="${linkTo("/restaurant/" + r.id)}">
    <span class="quick-time"><b>${r.minutes}</b><span>min</span></span>
    <div>
      <h3 class="quick-name">${r.name}</h3>
      <p class="quick-food">${app.cuisineNames(r)}</p>
    </div>
    <span class="quick-go" aria-hidden="true">${icon("chevron-right")}</span>
  </a>
</li>`)}`);
});

/* ==== part results ==== */
part("results", (root) => {
const search = $("[name=q]", root);
const selects = $$("select", root);
const panel = $(".results-filters", root);
const toggle = $(".results-toggle", root);
const none = { q: "", cuisine: "", rating: "", cost: "", time: "", veg: "", offer: "" };
let state = { ...none, sort: "" };

const change = values => {
  if (location.hash.startsWith("#/restaurants")) setQuery({ q: search.value.trim(), ...values });
};
const openFilters = open => {
  panel.classList.toggle("is-open", open);
  toggle.setAttribute("aria-expanded", open);
};
const optionText = name => {
  const select = $(`[name=${name}]`, root);
  return select.options[select.selectedIndex].text;
};
const sorters = {
  rating: (a, b) => b.rating - a.rating,
  time: (a, b) => a.minutes - b.minutes,
  cost: (a, b) => a.forTwo - b.forTwo
};
const labels = {
  q: () => `“${state.q}”`,
  cuisine: () => DATA.cuisines.find(c => c.id === state.cuisine).name,
  rating: () => `Rated ${optionText("rating")}`,
  cost: () => `${optionText("cost")} for two`,
  time: () => optionText("time"),
  veg: () => "Pure veg",
  offer: () => "Has offers"
};

const passes = r =>
  (!state.q || matches(state.q, r.name, app.cuisineNames(r), r.area, app.menu(r.id).map(d => d.name))) &&
  (!state.cuisine || r.cuisines.includes(state.cuisine)) &&
  (!state.rating || r.rating >= +state.rating) &&
  (!state.cost || r.forTwo <= +state.cost) &&
  (!state.time || r.minutes <= +state.time) &&
  (!state.veg || r.veg) &&
  (!state.offer || r.offer);

onPage("restaurants", ({ query }) => {
  const q = (query.q || "").trim();
  if (search.value.trim() !== q) search.value = q;
  state = {
    q,
    cuisine: DATA.cuisines.some(c => c.id === query.cuisine) ? query.cuisine : "",
    veg: query.veg === "1" ? "1" : "",
    offer: query.offer === "1" ? "1" : ""
  };
  selects.forEach(select => {
    const wanted = query[select.name] || "";
    const option = [...select.options].find(o => o.value === wanted || (wanted && o.value && +o.value === +wanted));
    select.value = state[select.name] = option ? option.value : "";
  });

  fill($(".results-cuisines", root), html`${DATA.cuisines.map(c => html`
    <button type="button" class="chip" data-key="${c.id}" data-cuisine="${c.id}" aria-pressed="${String(c.id === state.cuisine)}">${c.name}</button>`)}`);
  $$("[data-flag]", root).forEach(b => b.setAttribute("aria-pressed", String(!!state[b.dataset.flag])));

  const found = DATA.restaurants.filter(passes);
  if (state.sort) found.sort(sorters[state.sort]);
  const active = Object.keys(none).filter(key => state[key]);
  const inPanel = active.filter(key => key !== "q").length;
  const count = `${found.length} ${found.length === 1 ? "restaurant" : "restaurants"}`;

  fill($(".results-count", root), html`${count}`);
  fill(toggle, html`${icon("sliders-horizontal")} Filters${inPanel ? ` (${inPanel})` : ""}`);
  fill($(".results-done", root), html`${found.length ? `Show ${count}` : "Close filters"}`);
  fill($(".results-list", root), html`
    ${active.length ? html`<div class="results-tags" data-key="tags">
      ${active.map(key => html`<button type="button" class="chip" data-key="${key}" data-remove="${key}" aria-label="Remove filter ${labels[key]()}">${labels[key]()} ${icon("x")}</button>`)}
      <button type="button" class="btn quiet small" data-key="clear" data-clear>Clear all</button>
    </div>` : ""}
    ${found.length ? html`<div class="grid" data-key="grid" style="--min:250px;--gap:var(--s5)">
      ${found.map(r => html`<div class="results-cell" data-key="${r.id}">${app.card(r)}</div>`)}
    </div>` : html`<div class="empty" data-key="empty">
      ${icon("cooking-pot")}
      <h3>Nothing matches these filters</h3>
      <p>Try a longer delivery time or another cuisine, or start again with all ${DATA.restaurants.length} restaurants.</p>
      <button type="button" class="btn" data-clear>Clear all</button>
    </div>`}`);
});

on(root, "input", "[name=q]", debounce(() => change({}), 200));
onSubmit($("form", root), () => { change({}); search.blur(); });
on(root, "change", "select", (event, select) => change({ [select.name]: select.value }));
on(root, "click", "[data-cuisine]", (event, b) => change({ cuisine: b.dataset.cuisine === state.cuisine ? "" : b.dataset.cuisine }));
on(root, "click", "[data-flag]", (event, b) => change({ [b.dataset.flag]: state[b.dataset.flag] ? "" : "1" }));
on(root, "click", "[data-remove]", (event, b) => {
  if (b.dataset.remove === "q") search.value = "";
  change({ [b.dataset.remove]: "" });
});
on(root, "click", "[data-clear]", () => {
  search.value = "";
  change(none);
});
on(root, "click", ".results-toggle", () => openFilters(!panel.classList.contains("is-open")));
on(root, "click", ".results-done", () => {
  openFilters(false);
  toggle.focus({ preventScroll: true });
  const top = $(".results-bar", root).getBoundingClientRect().top + window.scrollY - 88;
  window.scrollTo({ top });
});
});

/* ==== part dishes ==== */
part("dishes", (root) => {
const STEP = 24;
const form = $(".dishes-search", root);
const input = $("input", form);
const results = $(".dishes-results", root);
let limit = STEP;
let lastKey = "";
let found = [];
let words = "";

const byRating = (a, b) => b.rating - a.rating;
const minutes = dish => app.restaurant(dish.restaurant).minutes;
const orders = {
  "": (a, b) => Number(!!b.popular) - Number(!!a.popular) || byRating(a, b),
  price: (a, b) => a.price - b.price || byRating(a, b),
  rating: byRating,
  time: (a, b) => minutes(a) - minutes(b) || byRating(a, b)
};

const drawList = () => fill(results, found.length ? html`
  <ul class="dishes-list">${found.slice(0, limit).map(dish => html`
    <li class="dishes-tier" data-key="${dish.id}" tabindex="-1">${app.dishRow(dish, true)}</li>`)}</ul>
  ${found.length > limit ? html`<div class="dishes-more"><button type="button" class="btn line big dishes-next">Show more dishes</button></div>` : ""}` : html`
  <div class="empty">
    ${icon("search-x")}
    <h3>No dish matches</h3>
    <p>${words ? `Nothing fits “${words}” with these filters. Check the spelling or try a shorter word.` : "No kitchen has a dish for all of these filters. Drop one or start over."}</p>
    <button type="button" class="btn dishes-clear">Clear all</button>
  </div>`);

onPage("dishes", ({ query }) => {
  const q = (query.q || "").trim();
  const cuisine = query.cuisine || "";
  const diet = query.diet || "";
  const picked = {};
  words = q;
  if (document.activeElement !== input) input.value = q;

  $$("select", root).forEach(select => {
    select.value = query[select.name] || "";
    if (select.selectedIndex < 0) select.value = "";
    picked[select.name] = select.value;
    select.parentElement.classList.toggle("is-set", !!select.value);
  });
  $$("[data-diet]", root).forEach(chip => chip.setAttribute("aria-pressed", String(chip.dataset.diet === diet)));
  fill($(".dishes-cuisines", root), html`
    <button type="button" class="chip" data-cuisine="" aria-pressed="${String(!cuisine)}">All cuisines</button>
    ${DATA.cuisines.map(c => html`<button type="button" class="chip" data-cuisine="${c.id}" aria-pressed="${String(c.id === cuisine)}"><img src="images/${c.image}.jpg" alt="" loading="lazy">${c.name}</button>`)}`);

  const names = Object.fromEntries(DATA.cuisines.map(c => [c.id, c.name]));
  const { price, rating, time, sort } = picked;
  found = DATA.dishes.filter(dish => {
    const place = app.restaurant(dish.restaurant);
    return place
      && (!cuisine || dish.cuisine === cuisine)
      && (diet !== "veg" || dish.veg)
      && (diet !== "nonveg" || !dish.veg)
      && (!price || dish.price <= Number(price))
      && (!rating || dish.rating >= Number(rating))
      && (!time || place.minutes <= Number(time))
      && (!q || matches(q, dish.name, dish.text, place.name, names[dish.cuisine] || ""));
  }).sort(orders[sort]);

  const key = JSON.stringify([q, cuisine, diet, price, rating, time, sort]);
  if (key !== lastKey) limit = STEP;
  lastKey = key;

  const places = new Set(found.map(dish => dish.restaurant)).size;
  fill($(".dishes-count", root), html`
    <h2>${formatNumber(found.length)} ${found.length === 1 ? "dish" : "dishes"}</h2>
    ${places ? html`<p>from ${places} ${places === 1 ? "restaurant" : "restaurants"}</p>` : ""}`);
  fill($(".dishes-reset", root), found.length && [q, cuisine, diet, price, rating, time].some(Boolean)
    ? html`<button type="button" class="btn quiet dishes-clear">${icon("x")} Clear all</button>` : html``);
  drawList();
});

const search = () => {
  if (root.getClientRects().length) setQuery({ q: input.value.trim() });
};
on(root, "input", ".dishes-search input", debounce(search, 200));
onSubmit(form, () => {
  search();
  input.blur();
});
on(root, "click", ".dishes-wipe", () => {
  input.value = "";
  input.focus();
  search();
});
on(root, "change", ".dishes-pick select", (event, select) => setQuery({ [select.name]: select.value }));
on(root, "click", "[data-cuisine]", (event, chip) =>
  setQuery({ cuisine: chip.getAttribute("aria-pressed") === "true" ? "" : chip.dataset.cuisine }));
on(root, "click", "[data-diet]", (event, chip) =>
  setQuery({ diet: chip.getAttribute("aria-pressed") === "true" ? "" : chip.dataset.diet }));
on(root, "click", ".dishes-clear", () => {
  input.value = "";
  setQuery({ q: "", cuisine: "", diet: "", price: "", rating: "", time: "" });
});
on(root, "click", ".dishes-next", () => {
  const first = limit;
  limit += STEP;
  drawList();
  $$(".dishes-tier", results)[first]?.focus({ preventScroll: true });
});
});

/* ==== part place ==== */
part("place", (root) => {
const none = $(".place-none", root), main = $(".place-main", root), bar = $(".place-bar", root);
const input = $("input", root), only = $(".place-only", root), nav = $(".place-nav", root), list = $(".place-list", root);
let current, active = -1;

const feeText = r => r.fee ? money(r.fee) : "Free";
const plural = (n, word, many) => `${formatNumber(n)} ${n === 1 ? word : many}`;

const drawHead = r => {
  const offer = DATA.offers.find(o => o.code === r.offer);
  fill($(".place-head", root), html`
    <div class="place-photo">
      <img src="images/${r.image}.jpg" alt="A dish in the style of ${r.name}">
      ${offer ? html`<span class="badge brand">${offer.code}</span>` : ""}
      <button class="icon-btn place-heart" type="button" data-fav="${r.id}" aria-pressed="${String(app.favourites.value.includes(r.id))}" aria-label="Save ${r.name}">${icon("heart")}</button>
    </div>
    <div class="place-info">
      <h1 class="place-name">${r.name}</h1>
      <p class="place-sub">
        <span>${app.cuisineNames(r)}</span>
        <span>${icon("map-pin")} ${r.area}</span>
        ${r.veg ? html`<span class="place-veg">${icon("leaf")} Pure veg</span>` : ""}
      </p>
      <dl class="place-facts">
        <div><dt>${formatNumber(r.ratings)} ratings</dt><dd><span class="place-rate">${r.rating.toFixed(1)} ${icon("star")}</span></dd></div>
        <div><dt>Delivery time</dt><dd>${r.minutes} min</dd></div>
        <div><dt>Distance</dt><dd>${r.distance} km</dd></div>
        <div><dt>For two</dt><dd>${money(r.forTwo)}</dd></div>
        <div><dt>Delivery fee</dt><dd>${feeText(r)}</dd></div>
      </dl>
      ${offer ? html`<p class="place-offer">${icon("ticket-percent")}<span><b>${offer.title}</b> with code ${offer.code}. ${offer.text}</span></p>` : ""}
    </div>`);
};

const drawRest = r => {
  fill($(".place-reviews", root), html`
    <div class="place-average">
      <h2>Average rating</h2>
      <strong>${r.rating.toFixed(1)}</strong>
      <span class="stars" style="--stars:${r.rating}"></span>
      <p>From ${formatNumber(r.ratings)} ratings</p>
    </div>
    <ul class="place-stack">${r.reviews.map(v => html`<li>
      <div class="place-by"><h3>${v.name}</h3><span class="stars" style="--stars:${v.stars}" role="img" aria-label="${v.stars} out of 5 stars"></span><time datetime="${isoDate(v.date)}">${formatDate(v.date)}</time></div>
      <p>${v.text}</p></li>`)}</ul>`);
  const facts = [
    ["clock", "Open", r.hours],
    ["map-pin", "Kitchen", `${r.area}, ${r.distance} km away`],
    ["bike", "Delivery fee", r.fee ? money(r.fee) : "Free delivery"],
    ["utensils", "Food", `${app.cuisineNames(r)}${r.veg ? ", only vegetarian" : ""}`]
  ];
  fill($(".place-about", root), html`
    <div><h2>About ${r.name}</h2><p>${r.about}</p></div>
    <dl>${facts.map(([i, name, text]) => html`<div>${icon(i)}<dt>${name}</dt><dd>${text}</dd></div>`)}</dl>`);
};

const spy = () => {
  if (!nav.offsetParent) return;
  let now = 0;
  $$(".place-group", list).forEach((group, i) => { if (group.getBoundingClientRect().top < 190) now = i; });
  const buttons = $$("button", nav);
  buttons.forEach((b, i) => i === now ? b.setAttribute("aria-current", "true") : b.removeAttribute("aria-current"));
  if (now !== active && buttons[now]) {
    active = now;
    nav.scrollTo({ left: buttons[now].offsetLeft - 24 });
  }
};

const drawMenu = (r, q, veg) => {
  const dishes = app.menu(r.id).filter(d => (!veg || d.veg) && (!q || matches(q, d.name, d.text, d.section)));
  const groups = [...new Set(dishes.map(d => d.section))].map(name => ({ name, dishes: dishes.filter(d => d.section === name) }));
  const popular = dishes.filter(d => d.popular);
  if (!q && popular.length) groups.unshift({ name: "Popular", dishes: popular });
  $(".place-found", root).textContent = dishes.length && (q || veg)
    ? `${plural(dishes.length, "dish", "dishes")}${q ? ` for “${q}”` : ""}${veg ? ", only veg" : ""}` : "";
  nav.hidden = !dishes.length;
  $(".place-layout", root).classList.toggle("is-empty", !dishes.length);
  fill(nav, html`${groups.map((g, i) => html`<button type="button" data-go="${i}">${g.name} <small>${g.dishes.length}</small></button>`)}`);
  fill(list, dishes.length
    ? html`${groups.map(g => html`<section class="place-group" data-key="${g.name}"><h2>${g.name}</h2><div class="place-dishes">${g.dishes.map(d => app.dishRow(d, false))}</div></section>`)}`
    : html`<div class="empty">${icon("search-x")}<h2 class="place-title">Nothing on this menu fits</h2><p>${q ? `${r.name} has no ${veg ? "veg " : ""}dish for “${q}”. Try a shorter word.` : `${r.name} has no veg dishes right now.`}</p><button class="btn line place-clear" type="button">Show the whole menu</button></div>`);
  active = -1;
  spy();
};

const drawBar = () => {
  const { count, total } = app.totals();
  bar.hidden = !current || !count || app.cart.value.restaurant !== current;
  if (!bar.hidden) $("p", bar).textContent = `${plural(count, "item", "items")} · ${money(total)}`;
};

onPage("restaurant", ({ params, query }) => {
  const r = app.restaurant(params.id);
  none.hidden = !!r;
  main.hidden = !r;
  if (!r) {
    current = "";
    drawBar();
    return setTitle("Restaurant not found");
  }
  setTitle(r.name);
  if (current !== r.id) {
    if (current !== undefined) $('[data-tab="menu"]', root).click();
    current = r.id;
    input.value = query.q || "";
    drawHead(r);
    drawRest(r);
  }
  const q = (query.q || "").trim();
  if (document.activeElement !== input) input.value = q;
  only.hidden = r.veg;
  only.setAttribute("aria-pressed", String(!!query.veg));
  drawMenu(r, q, !!query.veg);
  drawBar();
});

app.cart.on(drawBar);

input.addEventListener("input", debounce(() => {
  if (root.offsetParent) setQuery({ q: input.value.trim() });
}, 150));
only.addEventListener("click", () => setQuery({ veg: only.getAttribute("aria-pressed") === "true" ? "" : "1" }));
on(root, "click", ".place-clear", () => {
  input.value = "";
  setQuery({ q: "", veg: "" });
  input.focus();
});
on(root, "click", "[data-go]", (event, button) => {
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  $$(".place-group", list)[button.dataset.go]?.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
});
addEventListener("scroll", spy, { passive: true });
});

/* ==== part checkout ==== */
part("checkout", (root) => {
const form = $("#checkout-form", root);
const fields = form.elements;
const addressTier = $(".checkout-tier", form);
const choices = store("checkout", { slot: "As soon as possible", pay: "UPI on delivery" });
let last = {};

const checkTier = () => addressTier.classList.toggle("is-done",
  $$("input, select", addressTier).every(field => field.value.trim() && field.validity.valid || !field.required));

const showTimes = () => $$("[data-hours]", root).forEach(el => {
  const time = new Date(Date.now() + el.dataset.hours * 3600000);
  el.textContent = `Around ${time.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" })}`;
});

const drawBill = () => {
  const t = app.totals();
  const r = app.restaurant(app.cart.value.restaurant);
  const filled = Boolean(t.count && r);
  $("[data-empty]", root).hidden = filled;
  $("[data-layout]", root).hidden = !filled;
  $("[data-intro]", root).hidden = !filled;
  if (!filled) return;
  $("[data-intro]", root).textContent = `Three quick tiers, and ${r.name} can start cooking.`;
  $("[data-eta]", root).textContent = `About ${r.minutes} min`;
  $("[data-total]", root).textContent = money(t.total);
  fill($("[data-bill]", root), html`
    <div class="checkout-lid">
      <img src="images/${r.image}.jpg" alt="Food from ${r.name}" loading="lazy">
      <div>
        <h2><a href="${linkTo("/restaurant/" + r.id)}">${r.name}</a></h2>
        <p>${t.count} ${t.count === 1 ? "item" : "items"}, ${r.distance} km away</p>
      </div>
    </div>
    <ul class="checkout-lines" tabindex="0" aria-label="Dishes in your order">
      ${t.lines.map(({ dish, qty, sum }) => html`<li data-key="${dish.id}">
        ${app.vegMark(dish.veg)}
        <span>${dish.name} <span class="checkout-qty">× ${qty}</span></span>
        <b>${money(sum)}</b>
      </li>`)}
    </ul>
    <dl class="checkout-sums">
      <div><dt>Item total</dt><dd>${money(t.subtotal)}</dd></div>
      ${t.discount ? html`<div class="checkout-saved"><dt class="checkout-saved">Discount (${t.code})</dt><dd>−${money(t.discount)}</dd></div>` : ""}
      <div><dt>Delivery fee</dt><dd class="${t.fee ? "" : "checkout-saved"}">${t.fee ? money(t.fee) : "Free"}</dd></div>
      <div><dt>Taxes</dt><dd>${money(t.tax)}</dd></div>
      <div class="checkout-pay"><dt>To pay</dt><dd>${money(t.total)}</dd></div>
    </dl>
    <button class="btn line wide checkout-edit" type="button" data-open="cart">Edit cart</button>`);
};

app.address.on(address => {
  ["name", "phone", "line", "area", "note"].forEach(key => {
    if (address[key] !== last[key]) fields[key].value = address[key] || "";
  });
  last = { ...address };
  checkTier();
});

app.user.on(user => {
  if (!fields.name.value) fields.name.value = user.name || "";
  checkTier();
});

choices.on(value => {
  fields.slot.value = value.slot;
  fields.pay.value = value.pay;
});

app.cart.on(drawBill);

form.addEventListener("input", checkTier);
form.addEventListener("change", ({ target }) => {
  const { name } = target;
  if (name === "phone") target.value = target.value.replace(/\D/g, "").replace(/^(91|0)(?=\d{10}$)/, "");
  const target_store = name === "slot" || name === "pay" ? choices : app.address;
  target_store.set(old => ({ ...old, [name]: target.value }));
  checkTier();
});

onPage("checkout", () => {
  showTimes();
  drawBill();
});

onSubmit(form, ({ name, phone, line, area, note, pay, slot }) => {
  if (!app.totals().count) return;
  const order = app.placeOrder({
    address: { name: name.trim(), phone, line: line.trim(), area, note: (note || "").trim() },
    pay,
    slot
  });
  choices.set(old => ({ ...old, slot: "As soon as possible" }));
  go("/track/" + order.id);
});
});

/* ==== part track ==== */
part("track", (root) => {
const body = $(".track-body", root);
const live = $(".track-live", root);
const dialog = $("#track-cancel", root);
const ratings = store("ratings", {});
const steps = [
  ["Order received", "receipt", "The restaurant has your order"],
  ["In the kitchen", "chef-hat", "Your dishes are being cooked and packed"],
  ["On the way", "bike", "Ravi K. has picked up your tiffin"],
  ["Delivered", "house", "Handed over at your door"]
];
const thanks = ["", "Sorry it went wrong. Thank you for telling us.", "Sorry it wasn't better. Thank you for telling us.", "Thank you. Good to know it was all right.", "Thank you. Glad you liked it.", "Thank you. That's a clean tiffin!"];
let id = "", timer = 0, last = "";

const find = () => app.orders.value.find(order => order.id === id);

const etaText = (order, state) => {
  if (state.cancelled) return "This order won't be cooked, and there is nothing to pay.";
  if (state.done) return "Open it while it's hot. Enjoy your meal!";
  return state.minutesLeft > 0 ? html`Arriving in <b>${state.minutesLeft} min</b>` : html`Arriving <b>any moment</b>`;
};

const tiffin = state => html`
  <div class="track-stage" aria-hidden="true">
    <div class="track-tiffin ${state.cancelled ? "is-off" : state.done ? "is-closed" : ""}">
      <svg class="track-handle" viewBox="0 0 360 130"><path d="M9 130V84Q9 16 78 16H282Q351 16 351 84V130"/><path class="track-grip" d="M125 16H235"/></svg>
      <div class="track-stack">
        <div class="track-lid"></div>
        ${[3, 2, 1, 0].map(n => html`<div class="track-level ${!state.cancelled && n <= state.step ? "is-full" : ""} ${!state.cancelled && !state.done && n === state.step ? "is-moving" : ""}"><i data-icon="${steps[n][1]}"></i><span>${steps[n][0]}</span></div>`)}
      </div>
    </div>
  </div>`;

const rating = order => {
  const given = ratings.value[order.id] || 0;
  return html`
    <section class="track-tier" data-key="rate">
      <h2>Rate your meal</h2>
      <div class="track-stars" role="group" aria-label="Rate your meal">
        ${[1, 2, 3, 4, 5].map(n => html`<button type="button" data-star="${n}" aria-pressed="${n <= given ? "true" : "false"}" aria-label="${n === 1 ? "1 star" : `${n} stars`}"><i data-icon="star"></i></button>`)}
      </div>
      <p class="muted" role="status">${given ? thanks[given] : "How was it? One tap is enough."}</p>
    </section>`;
};

const info = (order, state) => html`
  <div class="track-side">
    <div class="track-info">
      ${state.done && !state.cancelled ? rating(order) : ""}
      ${state.cancelled ? "" : html`
        <section class="track-tier" data-key="steps">
          <h2>Progress</h2>
          <ol class="steps">
            ${steps.map(([name, , text], n) => {
              const now = n === state.step && !state.done;
              return html`<li class="${now ? "is-now" : n <= state.step ? "is-done" : ""}" aria-current="${now ? "step" : "false"}"><div><b>${name}</b>${n <= state.step ? html`<small>${text}</small>` : ""}</div></li>`;
            })}
          </ol>
        </section>`}
      ${!state.cancelled && state.step >= 2 ? html`
        <section class="track-tier track-rider" data-key="rider">
          <span class="track-face"><i data-icon="bike"></i></span>
          <div>
            <h2 style="margin:0">Ravi K.</h2>
            <p class="muted">${state.done ? "Brought your order to the door" : "Your rider, on the way with your tiffin"}</p>
          </div>
        </section>` : ""}
      <section class="track-tier" data-key="address">
        <h2>Delivery address</h2>
        <p><b>${order.address.name}</b></p>
        <p>${[order.address.line, order.address.area].filter(Boolean).join(", ")}</p>
        ${order.address.phone ? html`<p class="muted">${order.address.phone}</p>` : ""}
        ${order.address.note ? html`<p class="muted">Note for the rider: ${order.address.note}</p>` : ""}
        <p class="muted">Delivery time: ${order.slot}</p>
      </section>
      <section class="track-tier" data-key="order">
        <h2>Order ${order.id}</h2>
        <ul class="track-lines">
          ${order.lines.map(line => html`<li><span><b>${line.qty} ×</b> ${line.name}</span><span>${money(line.price * line.qty)}</span></li>`)}
        </ul>
        <dl class="track-bill">
          <div><dt>Item total</dt><dd>${money(order.subtotal)}</dd></div>
          ${order.discount ? html`<div><dt>Discount</dt><dd>−${money(order.discount)}</dd></div>` : ""}
          <div><dt>Delivery fee</dt><dd>${order.fee ? money(order.fee) : "Free"}</dd></div>
          <div><dt>Taxes</dt><dd>${money(order.tax)}</dd></div>
          <div class="track-total"><dt>Total</dt><dd>${money(order.total)}</dd></div>
          <div><dt>Payment</dt><dd>${state.cancelled ? "Nothing to pay" : order.pay}</dd></div>
        </dl>
      </section>
    </div>
    ${state.cancelled ? "" : html`<p class="notice track-hint">This is an example order, so it runs faster than real time: from kitchen to door in about 90 seconds.</p>`}
  </div>`;

const draw = () => {
  const order = find();
  body.classList.toggle("is-order", !!order);
  if (!order) {
    setTitle("Order not found");
    fill(body, html`
      <div class="empty">
        <i data-icon="cooking-pot"></i>
        <h1 class="track-lost">We can't find this order</h1>
        <p>Orders are kept in the browser they were placed in. Check the order number, or look through your list.</p>
        <a class="btn" href="${linkTo("/orders")}">See my orders</a>
      </div>`);
    return false;
  }
  const state = app.orderState(order);
  const place = app.restaurant(order.restaurant);
  const time = new Date(order.placed).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
  const over = state.done || state.cancelled;
  fill(body, html`
    <header class="track-head">
      <p class="track-from">Order ${order.id}${place ? html` from <a href="${linkTo(`/restaurant/${place.id}`)}">${place.name}</a>` : ""}, placed at ${time}</p>
      <h1 class="track-title" tabindex="-1">${state.label}</h1>
      <p class="track-eta">${etaText(order, state)}</p>
      ${over ? html`<div class="track-actions" data-key="again"><button class="btn big track-again" type="button"><i data-icon="rotate-ccw"></i> Order again</button></div>`
        : state.step === 0 ? html`<div class="track-actions" data-key="cancel"><button class="btn line" type="button" data-open="track-cancel">Cancel order</button></div>` : ""}
    </header>
    ${tiffin(state)}
    ${info(order, state)}`);
  const key = order.id + state.label;
  if (key !== last) {
    last = key;
    setTitle(state.label);
    live.textContent = `Order ${order.id}: ${state.label}`;
  }
  if (dialog.open && state.step > 0 && !state.cancelled) {
    closePanel("track-cancel");
    toast("The kitchen has started, so this order can't be cancelled any more");
  }
  return !over;
};

const tick = () => {
  if (!root.getClientRects().length || !draw()) clearInterval(timer);
};

onPage("track", ({ params }) => {
  clearInterval(timer);
  id = params.id;
  last = "";
  if (draw()) timer = setInterval(tick, 1000);
});

on(root, "click", ".track-yes", () => {
  const order = find();
  closePanel("track-cancel");
  if (!order || app.orderState(order).step > 0) return;
  app.cancelOrder(id);
  clearInterval(timer);
  draw();
  $(".track-title", root).focus();
  toast("Your order is cancelled");
});
on(root, "click", ".track-again", () => app.reorder(id));
on(root, "click", "[data-star]", (event, button) => {
  ratings.set(old => ({ ...old, [id]: Number(button.dataset.star) }));
  draw();
});
});

/* ==== part orders ==== */
part("orders", (root) => {
const midnight = time => new Date(time).setHours(0, 0, 0, 0);
const when = placed => {
  const days = Math.round((midnight(placed) - midnight(Date.now())) / 864e5);
  const day = days === 0 ? "Today" : days === -1 ? "Yesterday" : formatDate(days);
  return `${day}, ${new Date(placed).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" })}`;
};

const stateView = state => {
  if (state.cancelled) return html`<p class="orders-label is-off">${icon("circle-x")} ${state.label} <small>Nothing to pay</small></p>`;
  if (state.done) return html`<p class="orders-label is-done">${icon("circle-check")} ${state.label}</p>`;
  const left = Math.max(1, Math.ceil(state.minutesLeft));
  return html`<p class="orders-label is-live">${state.label} <small>about ${left} min left</small></p>
    <div class="orders-bar" aria-hidden="true">${[0, 1, 2, 3].map(n => html`<i class="${n <= state.step ? "is-full" : ""}"></i>`)}</div>`;
};

const orderView = order => {
  const place = app.restaurant(order.restaurant);
  if (!place) return "";
  const state = app.orderState(order);
  const over = state.done || state.cancelled;
  return html`<li class="orders-item ${over ? "" : "is-live"}" data-key="${order.id}">
    <article aria-label="Order ${order.id} from ${place.name}">
      <div class="orders-top">
        <div class="photo orders-photo" style="--ratio:1/1"><img src="images/${place.image}.jpg" alt="Food from ${place.name}" loading="lazy"></div>
        <div class="orders-main">
          <h2 class="orders-name"><a href="${linkTo("/restaurant/" + place.id)}">${place.name}</a></h2>
          <p class="orders-date">${when(order.placed)} · Order ${order.id}</p>
          <ul class="orders-dishes">${order.lines.map(line => html`<li><b>${line.qty} ×</b><span>${line.name}</span></li>`)}</ul>
        </div>
        <div class="orders-sum"><strong>${money(order.total)}</strong><span>${order.pay}</span></div>
      </div>
      <div class="orders-clasp" aria-hidden="true"></div>
      <div class="orders-foot">
        <div class="orders-state">${stateView(state)}</div>
        <div class="orders-actions">
          <a class="btn ${over ? "line" : ""}" href="${linkTo("/track/" + order.id)}">${over ? "View order" : "Track order"}</a>
          <button class="btn ${over ? "" : "line"}" type="button" data-orders-again="${order.id}">${icon("rotate-ccw")} Order again</button>
        </div>
      </div>
    </article>
  </li>`;
};

const draw = () => {
  const orders = app.orders.value;
  const live = orders.filter(order => {
    const state = app.orderState(order);
    return !state.done && !state.cancelled;
  }).length;
  $(".orders-count", root).textContent = orders.length
    ? `${orders.length} ${orders.length === 1 ? "order" : "orders"}${live ? `, ${live} on the go` : ""}`
    : "";
  fill($(".orders-body", root), orders.length
    ? html`<ol class="orders-list">${orders.map(orderView)}</ol>`
    : html`<div class="empty orders-none">
        ${icon("cooking-pot")}
        <h2>No orders yet</h2>
        <p>Once you order, your meals are kept here so you can follow them or have them again.</p>
        <a class="btn" href="${linkTo("/restaurants")}">Browse restaurants</a>
      </div>`);
  return live;
};

app.orders.on(draw);

app.favourites.on(ids => {
  const saved = ids.map(id => app.restaurant(id)).filter(Boolean);
  fill($(".orders-favourites", root), saved.length
    ? html`<div class="grid orders-cards" style="--min:260px">${saved.map(place => html`<div data-key="${place.id}">${app.card(place)}</div>`)}</div>`
    : html`<p class="orders-hint">${icon("heart")}<span>Tap the heart on a restaurant and it will be waiting for you here.</span></p>`);
});

on(root, "click", "[data-orders-again]", (event, button) => app.reorder(button.dataset.ordersAgain));

let timer;
const tick = () => {
  clearInterval(timer);
  if (!draw()) return;
  timer = setInterval(() => {
    if (route.path && !String(route.path).includes("orders") || !root.getClientRects().length || !draw()) clearInterval(timer);
  }, 1000);
};
onPage("orders", () => requestAnimationFrame(tick));
});

/* ==== part footer ==== */
part("footer", (root) => {
fill($("[data-cuisines]", root), html`${DATA.cuisines.map(c => html`<li><a href="${linkTo("/restaurants", { cuisine: c.id })}">${c.name}</a></li>`)}`);
});
