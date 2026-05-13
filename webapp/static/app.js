(function () {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp;
  if (!tg) {
    document.body.innerHTML = '<p style="padding:20px;color:#fff;">Откройте через Telegram.</p>';
    return;
  }
  tg.ready();
  tg.expand();
  // Force dark header
  if (tg.setHeaderColor) tg.setHeaderColor("#0a0a0f");
  if (tg.setBackgroundColor) tg.setBackgroundColor("#0a0a0f");

  const initData = tg.initData || "";
  let me = null;

  // ====== API helper ======
  async function api(path, opts = {}) {
    const res = await fetch(path, {
      method: opts.method || "GET",
      headers: { "Content-Type": "application/json", "X-Init-Data": initData },
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  }

  // ====== Toast ======
  function toast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.add("show");
    setTimeout(() => el.classList.remove("show"), 2000);
  }

  // ====== Online counter jitter ======
  const onlineEl = document.getElementById("online-count");
  let onlineBase = 328;
  function jitterOnline() {
    const delta = Math.floor(Math.random() * 13) - 6; // -6..+6
    onlineBase = Math.max(310, Math.min(350, onlineBase + delta));
    onlineEl.textContent = onlineBase;
  }
  setInterval(jitterOnline, 2200);

  // ====== Navigation ======
  const navItems = document.querySelectorAll(".nav-item");
  const views = document.querySelectorAll(".view");

  navItems.forEach((item) => {
    item.addEventListener("click", () => {
      const target = item.dataset.view;
      navItems.forEach((n) => n.classList.toggle("active", n === item));
      views.forEach((v) => v.classList.toggle("active", v.id === "view-" + target));
      if (target === "home") loadDeals();
      if (target === "req") loadRequisites();
    });
  });

  // ====== Init ======
  (async () => {
    try {
      me = await api("/api/me");
      document.getElementById("p-id").textContent = me.id;
      document.getElementById("p-name").textContent = me.full_name || "—";
      document.getElementById("p-username").textContent = me.username ? "@" + me.username : "—";
      document.getElementById("p-commission").textContent = me.commission_percent + "%";
      document.getElementById("p-wallet").textContent = me.guarantor_wallet;
      loadDeals();
    } catch (e) {
      toast("Ошибка: " + e.message);
    }
  })();

  // ====== Deals ======
  async function loadDeals() {
    const list = document.getElementById("deals-list");
    list.innerHTML = '<div class="empty">Загрузка...</div>';
    try {
      const deals = await api("/api/deals");
      if (!deals.length) {
        list.innerHTML = '<div class="empty">Нет сделок. Создайте первую!</div>';
        return;
      }
      list.innerHTML = "";
      deals.forEach((d) => {
        const el = document.createElement("div");
        el.className = "card";
        const role = d.role === "seller" ? "продавец" : d.role === "buyer" ? "покупатель" : "";
        el.innerHTML =
          '<div class="deal-row">' +
            '<span class="deal-title">#' + d.id + " · " + esc(d.title) + "</span>" +
            '<span class="badge">' + esc(d.status) + "</span>" +
          "</div>" +
          '<div class="deal-meta">' + d.amount + " " + esc(d.currency) + " · " + role + "</div>" +
          '<div class="deal-meta">' + esc(trunc(d.description, 100)) + "</div>";
        list.appendChild(el);
      });
    } catch (e) {
      list.innerHTML = '<div class="empty">Ошибка: ' + esc(e.message) + "</div>";
    }
  }

  // ====== Create Deal ======
  const createForm = document.getElementById("create-form");
  createForm.addEventListener("input", updatePreview);

  function updatePreview() {
    if (!me) return;
    const amount = parseFloat(createForm.amount.value || "0");
    const cur = (createForm.currency.value || "USDT").trim().toUpperCase();
    const el = document.getElementById("commission-preview");
    if (!amount || amount <= 0) { el.textContent = ""; return; }
    const comm = Math.round(amount * me.commission_percent) / 100;
    const total = Math.round((amount + comm) * 100) / 100;
    el.textContent = "Комиссия " + me.commission_percent + "%: " + comm + " " + cur + ". Покупатель оплатит: " + total + " " + cur;
  }

  createForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = createForm.querySelector("button");
    btn.disabled = true;
    try {
      const deal = await api("/api/deals", {
        method: "POST",
        body: {
          title: createForm.title.value.trim(),
          description: createForm.description.value.trim(),
          amount: parseFloat(createForm.amount.value),
          currency: (createForm.currency.value || "USDT").trim().toUpperCase(),
        },
      });
      toast("Сделка #" + deal.id + " создана!");
      createForm.reset();
      createForm.currency.value = "USDT";
      updatePreview();
      // switch to home
      document.querySelector('.nav-item[data-view="home"]').click();
    } catch (err) {
      toast("Ошибка: " + err.message);
    } finally {
      btn.disabled = false;
    }
  });

  // ====== Requisites ======
  async function loadRequisites() {
    const list = document.getElementById("req-list");
    list.innerHTML = '<div class="empty">Загрузка...</div>';
    try {
      const reqs = await api("/api/requisites");
      if (!reqs.length) {
        list.innerHTML = '<div class="empty">Нет сохранённых реквизитов</div>';
        return;
      }
      list.innerHTML = "";
      reqs.forEach((r) => {
        const el = document.createElement("div");
        el.className = "card";
        el.innerHTML =
          '<span class="req-type ' + esc(r.type) + '">' + typeLabel(r.type) + "</span>" +
          "<b>" + esc(r.label) + "</b>" +
          '<div class="req-value" style="margin-top:4px;">' + esc(r.value) + "</div>" +
          '<div class="req-actions"><button class="btn btn-danger btn-sm" data-del="' + r.id + '">Удалить</button></div>';
        list.appendChild(el);
      });
      list.querySelectorAll("[data-del]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await api("/api/requisites/" + btn.dataset.del, { method: "DELETE" });
            toast("Удалено");
            loadRequisites();
          } catch (err) {
            toast("Ошибка: " + err.message);
          }
        });
      });
    } catch (e) {
      list.innerHTML = '<div class="empty">Ошибка</div>';
    }
  }

  function typeLabel(t) {
    if (t === "crypto") return "CRYPTO";
    if (t === "phone") return "PHONE";
    if (t === "card") return "CARD";
    return t.toUpperCase();
  }

  const reqForm = document.getElementById("req-form");
  reqForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = reqForm.querySelector("button");
    btn.disabled = true;
    try {
      await api("/api/requisites", {
        method: "POST",
        body: {
          type: reqForm.type.value,
          label: reqForm.label.value.trim(),
          value: reqForm.value.value.trim(),
        },
      });
      toast("Реквизит добавлен");
      reqForm.reset();
      loadRequisites();
    } catch (err) {
      toast("Ошибка: " + err.message);
    } finally {
      btn.disabled = false;
    }
  });

  // ====== Helpers ======
  function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
  }
  function trunc(s, n) {
    return s.length > n ? s.slice(0, n - 1) + "\u2026" : s;
  }
})();
