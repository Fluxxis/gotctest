(function () {
  const tg = window.Telegram && window.Telegram.WebApp;
  if (!tg) {
    document.body.innerHTML =
      '<p style="padding:16px">Этот интерфейс работает только внутри Telegram Web App.</p>';
    return;
  }
  tg.ready();
  tg.expand();

  const initData = tg.initData || "";
  let me = null;

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      method: opts.method || "GET",
      headers: {
        "Content-Type": "application/json",
        "X-Init-Data": initData,
      },
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    if (!res.ok) {
      const msg = await res.text();
      throw new Error(`${res.status}: ${msg}`);
    }
    return res.json();
  }

  function toast(message) {
    let el = document.querySelector(".toast");
    if (!el) {
      el = document.createElement("div");
      el.className = "toast";
      document.body.appendChild(el);
    }
    el.textContent = message;
    el.classList.add("show");
    setTimeout(() => el.classList.remove("show"), 1800);
  }

  // ------ tabs ------
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      const view = btn.dataset.view;
      document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t === btn));
      document.querySelectorAll(".view").forEach((v) => {
        v.classList.toggle("active", v.id === `view-${view}`);
      });
      if (view === "deals") loadDeals();
    });
  });

  // ------ init ------
  (async () => {
    try {
      me = await api("/api/me");
      document.getElementById("user-badge").textContent =
        me.full_name || me.username || `id:${me.id}`;
      document.getElementById("info-commission").textContent = `${me.commission_percent}%`;
      document.getElementById("info-wallet").textContent = me.guarantor_wallet;
      updateCommissionPreview();
      loadDeals();
    } catch (e) {
      document.getElementById("user-badge").textContent = "Ошибка авторизации";
      document.getElementById("deals-list").textContent = String(e.message);
    }
  })();

  // ------ deals list ------
  async function loadDeals() {
    const list = document.getElementById("deals-list");
    list.textContent = "Загрузка…";
    try {
      const deals = await api("/api/deals");
      if (!deals.length) {
        list.innerHTML = '<div class="muted">Сделок пока нет. Перейдите во вкладку «Новая сделка».</div>';
        return;
      }
      list.innerHTML = "";
      deals.forEach((d) => list.appendChild(renderDeal(d)));
    } catch (e) {
      list.textContent = `Ошибка: ${e.message}`;
    }
  }

  function renderDeal(d) {
    const el = document.createElement("div");
    el.className = "deal";
    const role = d.role === "seller" ? "продавец" : d.role === "buyer" ? "покупатель" : "—";
    el.innerHTML = `
      <div class="deal-header">
        <div class="deal-title">#${d.id} · ${escapeHtml(d.title)}</div>
        <span class="badge">${escapeHtml(d.status)}</span>
      </div>
      <div class="deal-meta">${d.amount} ${escapeHtml(d.currency)} · ${role}</div>
      <div class="deal-meta">${escapeHtml(truncate(d.description, 140))}</div>
    `;
    return el;
  }

  // ------ create deal ------
  const form = document.getElementById("create-form");
  form.addEventListener("input", updateCommissionPreview);

  function updateCommissionPreview() {
    if (!me) return;
    const amount = parseFloat(form.amount.value || "0");
    const currency = (form.currency.value || "USDT").trim().toUpperCase();
    const preview = document.getElementById("commission-preview");
    if (!amount || amount <= 0) {
      preview.textContent = "";
      return;
    }
    const commission = Math.round(amount * me.commission_percent) / 100;
    const total = Math.round((amount + commission) * 100) / 100;
    preview.textContent =
      `Комиссия ${me.commission_percent}%: ${commission} ${currency}. Покупатель заплатит: ${total} ${currency}.`;
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = form.querySelector("button");
    btn.disabled = true;
    try {
      const payload = {
        title: form.title.value.trim(),
        description: form.description.value.trim(),
        amount: parseFloat(form.amount.value),
        currency: (form.currency.value || "USDT").trim().toUpperCase(),
      };
      const deal = await api("/api/deals", { method: "POST", body: payload });
      toast(`Сделка #${deal.id} создана`);
      form.reset();
      form.currency.value = "USDT";
      updateCommissionPreview();
      document.querySelector('.tab[data-view="deals"]').click();
    } catch (err) {
      toast(`Ошибка: ${err.message}`);
    } finally {
      btn.disabled = false;
    }
  });

  // ------ helpers ------
  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[c]);
  }
  function truncate(s, n) {
    return s.length > n ? s.slice(0, n - 1) + "…" : s;
  }
})();
