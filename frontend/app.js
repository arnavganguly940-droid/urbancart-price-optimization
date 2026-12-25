const $ = (id) => document.getElementById(id);
const money = (n) => Math.round(n).toLocaleString("en-IN");
let selected = null;

async function get(url) {
  const res = await fetch(url);
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail);
  return data;
}

async function loadTable() {
  const cat = $("category").value;
  const skus = await get("/api/skus" + (cat ? "?category=" + encodeURIComponent(cat) : ""));
  $("rows").replaceChildren(...skus.map((s) => {
    const tr = document.createElement("tr");
    const cells = [s.name, s.elasticity.toFixed(2), money(s.price),
                   money(s.recommended_price), s.change_pct.toFixed(1) + "%"];
    cells.forEach((text) => (tr.insertCell().textContent = text));
    tr.tabIndex = 0;
    tr.onclick = () => select(s);
    tr.onkeydown = (e) => e.key === "Enter" && select(s);
    return tr;
  }));
}

function select(sku) {
  selected = sku;
  $("sim").hidden = false;
  $("sim-name").textContent = sku.name;
  $("slider").value = 0;
  simulate();
}

async function simulate() {
  const change = $("slider").value;
  const r = await get(`/api/simulate?sku_id=${selected.sku_id}&change_pct=${change}`);
  $("sim-result").textContent =
    `${change}% → price ₹${money(r.price)}, about ${money(r.weekly_qty)} units a week, ` +
    `weekly profit ₹${money(r.weekly_profit)} (now ₹${money(r.current_weekly_profit)})`;
}

async function start() {
  try {
    const { current, recommended } = await get("/api/summary");
    $("summary").textContent =
      `Over 13 weeks, gross margin goes from ${current.margin_pct.toFixed(1)}% to ` +
      `${recommended.margin_pct.toFixed(1)}% with units sold changing by ` +
      `${((recommended.volume / current.volume - 1) * 100).toFixed(1)}%.`;
    (await get("/api/categories")).forEach((c) => $("category").add(new Option(c)));
    await loadTable();
  } catch (err) {
    $("summary").textContent = err.message;
  }
}

$("category").onchange = loadTable;
$("slider").oninput = simulate;
start();
