// Testes do dashboard em um navegador real. Rode com: node --test tests/*.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { after, before, describe, test } from "node:test";
import { launch, until } from "./browser.mjs";

// Os valores esperados são recalculados aqui a partir do JSON, sem usar o código da página.
const data = JSON.parse(readFileSync(new URL("../docs/data/churn.json", import.meta.url), "utf8"));
const { dims, values, rows } = data.cube;
const [N, CHURN, MRR, LOST] = data.total;
const COMBOS = dims.reduce((total, dim) => total * values[dim].length, 1);

function slice(filters = {}) {
  const wanted = Object.entries(filters).map(([dim, value]) => [dims.indexOf(dim), values[dim].indexOf(value)]);
  const total = [0, 0, 0, 0];
  for (const row of rows) {
    if (wanted.every(([i, v]) => row[i] === v)) total.forEach((_, k) => { total[k] += row[dims.length + k]; });
  }
  return total;
}
const num = (value, digits = 0) =>
  value.toLocaleString("pt-BR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const pct = (a, b, digits) => num((a / b) * 100, digits) + "%";

const text = (page, id) => page.evaluate(`document.getElementById("${id}").textContent`);
const findings = (page) => page.evaluate(`document.getElementById("findings").textContent`);
const theme = (page) => page.evaluate(`[document.documentElement.dataset.theme,
  document.getElementById("theme").textContent,
  Chart.getChart(document.querySelector("canvas")).data.datasets[0].backgroundColor[0]
    === getComputedStyle(document.documentElement).getPropertyValue("--bar").trim()]`);
const clickTheme = (page) => page.evaluate(`document.getElementById("theme").click()`);
const filter = (page, dim, value) => page.evaluate(`(() => {
  const select = document.getElementById("f-${dim}");
  select.value = "${values[dim].indexOf(value)}";
  select.dispatchEvent(new Event("change", { bubbles: true }));
})()`);

// Barras fora da escala, textos cortados e rolagem horizontal.
const layoutProblems = (page) => page.evaluate(`(() => {
  const found = [];
  if (document.documentElement.scrollWidth > innerWidth) found.push("rolagem horizontal");
  for (const { chart, title } of views) {
    chart.getDatasetMeta(0).data.forEach((bar, i) => {
      const rate = chart.data.datasets[0].data[i];
      if (rate === null) return;
      if (Math.abs(bar.x - chart.scales.x.getPixelForValue(rate)) > 1) found.push("barra fora da escala: " + title);
      if (bar.x + 54 > chart.width + 1) found.push("rótulo cortado: " + title);
    });
  }
  for (const node of document.querySelectorAll(".value, .reading p, .finding p")) {
    if (node.scrollWidth > node.clientWidth) found.push("texto cortado: " + node.textContent);
  }
  return found;
})()`);

describe("dashboard", { concurrency: 4, timeout: 120000 }, () => {
  let browser;
  before(async () => { browser = await launch(); });
  after(() => browser?.close());

  // Abre a página, roda o teste e exige que nada tenha ido para o console.
  const check = (name, options, run) => test(name, async () => {
    const page = await browser.open(options);
    try {
      await run(page);
      if (!options.block) assert.deepEqual(page.problems, []);
    } finally {
      await page.close();
    }
  });

  for (const width of [320, 360, 375, 768, 1280]) {
    for (const dark of [false, true]) {
      check(`layout em ${width} px, tema ${dark ? "escuro" : "claro"}, com e sem filtros`, { width, dark }, async (page) => {
        assert.equal((await theme(page))[0], dark ? "dark" : "light");
        assert.deepEqual(await layoutProblems(page), []);
        await filter(page, "Contract", "Month-to-month");
        await filter(page, "SeniorCitizen", "Yes");
        assert.deepEqual(await layoutProblems(page), []);
      });
    }
  }

  check("toda a base: indicadores, leitura e achados", {}, async (page) => {
    assert.equal(await text(page, "k-n"), num(N));
    assert.equal(await text(page, "k-rate"), pct(CHURN, N, 2));
    assert.equal(await text(page, "k-mrr"), `US$\u00a0${num(MRR / 1e6, 2)}\u00a0mi`);
    assert.equal(await text(page, "k-risk"), `US$\u00a0${num(LOST / 1e6, 2)}\u00a0mi`);
    assert.equal(await text(page, "r-status"), "Toda a base: esta é a referência");
    const content = await findings(page);
    for (const [dim, value] of [["TenureBand", "0-6"], ["TenureBand", "49-72"], ["Contract", "Month-to-month"],
      ["Contract", "One year"], ["Contract", "Two year"]]) {
      const [n, churn] = slice({ [dim]: value });
      assert.ok(content.includes(pct(churn, n, 1)), `${dim} ${value}`);
    }
    assert.ok(content.includes(pct(LOST, MRR, 1)));
  });

  check("filtros combinados atualizam indicadores e leitura, não os achados", {}, async (page) => {
    const before = await findings(page);
    const filters = { Contract: "Month-to-month", InternetService: "Fiber optic", SeniorCitizen: "Yes" };
    for (const [dim, value] of Object.entries(filters)) await filter(page, dim, value);
    const [n, churn, , lost] = slice(filters);
    assert.equal(await text(page, "k-n"), num(n));
    assert.equal(await text(page, "k-rate"), pct(churn, n, 2));
    assert.equal(await text(page, "r-status"), "Risco acima da média geral");
    assert.ok((await text(page, "r-rate")).includes(`${num((churn / n - CHURN / N) * 100, 1)} p.p. acima`));
    const share = await text(page, "r-share");
    assert.ok(share.includes(pct(lost, LOST, 1)) && share.includes(pct(n, N, 1)), share);
    assert.equal(await findings(page), before);

    await page.evaluate(`document.getElementById("clear").click()`);
    assert.equal(await text(page, "k-n"), num(N));
  });

  check(`as ${num(COMBOS)} combinações de filtros`, {}, async (page) => {
    // Lê o que a página mostra em cada combinação e compara com o cálculo daqui.
    const seen = await page.evaluate(`(() => {
      const seen = [];
      const walk = (i) => {
        if (i < dims.length) {
          data.cube.values[dims[i]].forEach((_, v) => { state[dims[i]] = v; walk(i + 1); });
          delete state[dims[i]];
          return;
        }
        renderKpis();
        renderReading();
        if (seen.length % 40 === 0) renderCharts();
        if (/NaN|undefined|Infinity/.test(document.getElementById("app").textContent)) {
          throw new Error("texto inválido em " + JSON.stringify(state));
        }
        seen.push(["k-n", "k-rate", "r-status"].map((id) => document.getElementById(id).textContent));
      };
      walk(0);
      return seen;
    })()`);
    assert.equal(seen.length, COMBOS);

    const cells = new Map(rows.map((row) => [row.slice(0, dims.length).join(), row.slice(dims.length)]));
    let combos = [[]];
    for (const dim of dims) combos = combos.flatMap((c) => values[dim].map((_, i) => [...c, i]));
    combos.forEach((combo, i) => {
      const [n, churn] = cells.get(combo.join()) ?? [0, 0];
      const diff = Math.round((churn / n - CHURN / N) * 1000) / 10;
      const status = !n ? "Nenhum cliente neste recorte"
        : n < 100 ? "Poucos clientes para avaliar o risco"
        : diff > 1 ? "Risco acima da média geral"
        : diff < -1 ? "Risco abaixo da média geral"
        : "Risco na média geral";
      assert.deepEqual(seen[i], [num(n), n ? pct(churn, n, 2) : "–", status], combo.join());
    });
  });

  check("clicar em uma barra filtra e clicar de novo desfaz", {}, async (page) => {
    const [x, y] = await page.evaluate(`(() => {
      const { canvas, chart } = views.find((v) => v.dim === "PaymentMethod");
      canvas.scrollIntoView({ block: "center" });
      const box = canvas.getBoundingClientRect();
      const bar = chart.getDatasetMeta(0).data[0];
      return [box.left + bar.x - 20, box.top + bar.y];
    })()`);
    const filtered = `Object.keys(state).join() === "PaymentMethod"`;
    await page.click(x, y);
    await until(() => page.evaluate(filtered), "filtrar pelo clique", 3000);
    assert.notEqual(await text(page, "k-n"), num(N));
    await page.click(x, y);
    await until(() => page.evaluate("!Object.keys(state).length"), "desfazer o filtro", 3000);
    assert.equal(await text(page, "k-n"), num(N));
  });

  check("tema segue o sistema até a pessoa escolher, e a escolha persiste", {}, async (page) => {
    const isDark = `document.documentElement.dataset.theme === "dark"`;
    assert.deepEqual(await theme(page), ["light", "Modo escuro", true]);
    await page.setSystemTheme("dark");
    await until(() => page.evaluate(isDark), "seguir o sistema", 3000);
    assert.deepEqual(await theme(page), ["dark", "Modo claro", true]);
    await clickTheme(page);
    await page.goto();
    assert.deepEqual(await theme(page), ["light", "Modo escuro", true]);
  });

  check("tema funciona com o armazenamento bloqueado", {}, async (page) => {
    await page.evaluate(`Storage.prototype.setItem = () => { throw new Error("bloqueado"); }`);
    await clickTheme(page);
    assert.deepEqual(await theme(page), ["dark", "Modo claro", true]);
  });

  check("sem o Chart.js, indicadores e tabelas continuam", { block: ["*cdn.jsdelivr.net*"] }, async (page) => {
    assert.match(await text(page, "error"), /biblioteca de gráficos/);
    assert.equal(await text(page, "k-n"), num(N));
    assert.equal(await page.evaluate(`document.querySelectorAll("tbody tr").length`), 15);
  });

  check("sem os dados, a página explica o erro", { block: ["*churn.json*"] }, async (page) => {
    assert.match(await text(page, "error"), /Não foi possível carregar os dados/);
  });
});
